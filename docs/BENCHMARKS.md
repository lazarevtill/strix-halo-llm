# Benchmarking on this box — what, how, and how to read it

Two different questions, two different tools. Do not mix them up:

| question | tool | unit |
|---|---|---|
| **How fast is it?** | `scripts\windows\bench-big.ps1`, `scripts\windows\bench-spec.ps1` | tokens/sec (pp and tg, separately) |
| **How good is it?** | `evals\run-guarded.ps1` | pass rate on private suites |

Speed is cheap to measure and easy to trust. Quality is expensive to measure and *very* easy to get
wrong — five separate harness bugs produced five believable-but-false quality numbers on
2026-08-03/04. Everything below exists because of that.

---

## 1. Speed

### What is measured

**Two numbers, never one.** A single "tok/s" is not a result:

- **pp (prompt processing / prefill)** — how fast it ingests your context. Compute-bound. This is
  what you wait on when an agent sends a 30K-token conversation.
- **tg (token generation / decode)** — how fast it writes the answer. **Bandwidth-bound on *active*
  params**, which is why an A3B model at 35B total beats an A13B model at 120B total here.

A result is only meaningful with four attributes: **context depth, quant, backend, build**.

### Depth matters more than anything

`llama-bench` defaults to depth 0 — an empty KV cache. That number is a fiction for agentic work.
`scripts\windows\bench-big.ps1` uses `-d` to measure at real depths, because tg degrades as the cache fills.

```powershell
.\scripts\windows\bench-big.ps1                      # sweep the models it finds, at real depths
.\scripts\windows\bench-spec.ps1 -Model .\models\X.gguf -Spec draft-mtp    # A/B speculative decoding
```

### How to read it

- **Compare against the previous run for the same task**, not against a vendor's number.
- **If a run is worse, say so.** Numbers move between llama.cpp builds and driver versions — record
  both.
- `medMs`/`genTps` in the eval output compare *configurations* (ctx, spec-type, quant), not models.
  Do not quote them as a model property.

### Speed facts already established here (don't re-derive)

| finding | number |
|---|---|
| Vulkan vs Ollama-ROCm, same model | **71.7 vs 40.2 t/s → 1.79x** — use Vulkan |
| Ornith Q5_K_M vs bf16 | **58 vs 11.17 t/s** — bf16 is 5.6x SLOWER, and pp collapses too (698 → 241) |
| pp sweet spot on gfx1151 | `-b 2048 -ub 256` **on dense** — **not 1024**, which costs 29% (167 vs 129 t/s prefill). `-ub 128` measured 0.9% higher on one run, so 256 is the knee, not the maximum. **MoE inverts this: `qwen3next` wants `-ub 1024` (+34.8%)** — see §"the fastest row is not the recommended one" below |
| tg from 89 GB → 109 GB of weights | **flat** — spilling past the carve-out costs nothing on this UMA APU |
| `--cache-reuse` | **no-op** on these MoEs; prefix caching already works |
| speculative decoding | `draft-mtp` helps Qwen; `ngram-mod` measured **neutral** (14.34/14.07 vs 14.17 baseline) |
| draft depth is NOT monotonic | on a dense model, `--spec-draft-n-max 5` is **worse than no speculation** — see below |

### Speculative decoding on a DENSE model (Qwen3.8-27B, 2026-08-14, b10431)

MEASURED with `scripts\windows\bench-qwen38.ps1`, solo occupancy, greedy sampling pinned
(`--temp 0`) so every row generates identical text — speculative acceptance is
content-dependent, so a varying sampler would make the depth rows incomparable.

| config | tg t/s | vs base | accept | mean len |
|---|---:|---:|---:|---:|
| no speculation | 11.33 | 1.00x | — | — |
| `draft-mtp` n=1 | 17.18 | 1.52x | 0.805 | 1.81 |
| `draft-mtp` n=2 | 19.11 | 1.69x | 0.671 | 2.34 |
| **`draft-mtp` n=3** | **20.27** | **1.79x** | 0.603 | 2.78 |
| `draft-mtp` n=3, `-ctk/-ctv q8_0` | 20.23 | 1.79x | 0.593 | 2.78 |
| `draft-mtp` n=3, `-c 262144` | 19.67 | 1.74x | 0.603 | 2.78 |
| `draft-mtp,ngram-mod` n=3 | 17.97 | 1.59x | 0.451 | 3.16 |
| `draft-mtp` n=4 | 16.53 | 1.46x | 0.515 | 3.04 |
| `draft-mtp` n=5 | **7.73** | **0.68x** | 0.450 | 3.22 |

Four results worth not re-deriving:

- **Depth peaks at n=3 and then collapses.** Mean accepted length keeps rising (1.81 → 3.22)
  while acceptance falls (0.805 → 0.450); the product is what matters. Past the peak, every
  rejected draft token costs a full-weight-read verify pass that yields nothing. n=5 ends up
  32% BELOW the unaccelerated baseline. llama.cpp's default of 3 happens to be optimal here,
  so the trap only bites someone who "tunes" it upward.
- **Stacking speculators loses.** `draft-mtp,ngram-mod` is worse than `draft-mtp` alone.
- **KV quantisation is speed-neutral** (20.23 vs 20.27) while halving the cache. On this model
  that is 64 KiB/token → ~32 KiB, which is what makes 3 slots at full context affordable.
- **Full 262144 context costs ~3%.** Only 16 of 64 layers are full-attention (the rest are
  Gated DeltaNet and hold no KV), so long context is cheap here in a way it is not for a
  conventional dense model.

**Speculation and batching COMPETE, they do not compose.** Every draft token is verified in
the same forward pass, so MTP is already using the batch dimension:

| | MTP off | MTP on |
|---|---:|---:|
| 1 user | 11.33 | **20.27** (+79%) |
| 3 users, aggregate | **23.82** | 20.85 (-14%) |

A 79% gain on the common case beats a 14% loss on the rare one, so MTP stays on by default —
but do not assume a config tuned single-stream is optimal under load.

### Round 2 (2026-08-14, b10431): the flags that actually matter

MEASURED with `scripts\windows\bench-qwen38-opt.ps1`, solo occupancy, greedy.

**`-ub` is the prefill knob. `-b` is nearly irrelevant.** ~31k-token cold prompt, fresh server and
unique prompt per row so every prefill is genuinely cold:

| `-b` | `-ub` | prefill t/s |
|---:|---:|---:|
| 8192 | 2048 | 112.4 |
| 4096 | 2048 | 107.8 |
| 2048 | 1024 | 129.5 |
| 4096 | 1024 | 129.8 |
| 2048 | 512 (llama.cpp default) | 159.0 |
| 2048 | 512 *(control, separate run)* | 159.2 |
| 2048 | **256** ← shipped default | **167.4** |
| 2048 | 128 | **169.0** ← fastest measured |
| 1024 | 256 | 168.9 |

**The fastest row is not the recommended one, and that needs saying out loud.** `-ub 128` measured
0.9% above 256. Every point here is n=1, and the only repeatability evidence in this sweep is the
512 control at 0.1% spread — so a 0.9% gap is larger than the drift we can demonstrate, and calling
it "noise" would be an overclaim. What the data *does* support is that **the curve is flat below
256**: three configs at 256 or under span 167.4–169.0, while the single step from 512 to 256 is
worth 5%. `-ub 256` is shipped as the knee — the last point where a change still clearly buys
something. Anyone wanting the remaining 1.6 t/s should run 128 vs 256 with repeats on their own box;
this sweep does not settle it.

**`-ub 256` is +29% over the `-b 2048 -ub 1024` recorded in §1 of this document**,
which was measured on **MoE** models. Neither figure is wrong; the optimum is architecture-dependent,
so re-measure per model class rather than inheriting it.

**CONFIRMED 2026-09-16 — that warning was right, and here is the number.** Swept `-ub` on
**Qwen3-Coder-Next 80B/A3B (`qwen3next`, MoE), solo, b11003**, `-b 2048`, KV q8_0, 2 reps:

| `-ub` | pp4096 @ d0 | **pp4096 @ d32768** | tg128 | tg128 @ d32768 | peak GPU |
|---|---|---|---|---|---|
| 256 | 453.75 ± 1.02 | 297.75 ± 5.55 | 44.02 | 38.37 | 49.97 GiB |
| 512 | 566.39 ± 2.07 | 356.18 ± 3.55 | 44.00 | 37.86 | 50.15 GiB |
| **1024** | **652.80 ± 0.09** | **401.31 ± 2.82** | 44.23 | 38.12 | **50.51 GiB** |
| 2048 | 637.37 ± 1.23 | 339.19 ± 4.06 | 44.11 | 38.14 | 51.63 GiB |

So the MoE optimum is **1024, worth +34.8% at depth and +43.9% at depth 0**, for +0.5 GiB — the exact
inverse of the dense result three rounds above, which is why this document keeps both. Two further
readings: **`-ub 2048` regresses at depth** (339 vs 401), so the widely-circulated "MoE wants ub2048 on
Strix Halo" advice does not transfer; and **tg is flat to four values across an 8× `-ub` range**,
independently re-confirming that batch size does not move tg on this box. Short prompts (`pp512`) are
flat above 512 with ±7% spread and settle nothing. The global default stays 256; `coder` carries a
per-model override.

**Engine A/B at that same `-ub 1024`, b11003 → b11046 (2026-09-19, same model, solo, 2 reps):**

| test | b11003 | b11046 | Δ |
|---|---|---|---|
| pp512 | 583.10 ± 7.73 | **822.29 ± 10.54** | **+41.0%** |
| pp4096 | 648.92 ± 1.71 | **802.71 ± 0.36** | **+23.7%** |
| pp512 @ d32768 | 401.45 ± 25.63 | 464.00 ± 25.56 | +15.6% *(±6%, weak)* |
| pp4096 @ d32768 | 410.90 ± 2.97 | **453.81 ± 4.81** | **+10.4%** |
| tg128 | 43.63 ± 0.10 | 44.65 ± 0.35 | +2.3% *(noise)* |
| tg128 @ d32768 | 38.33 ± 0.09 | 38.10 ± 0.14 | −0.6% *(noise)* |
| peak GPU | 51.21 GiB | 51.21 GiB | — |

[#28501](https://github.com/ggml-org/llama.cpp/pull/28501) is the cause: `mul_mat_id` row-id hoisting
was silently disabled above 256 experts, and this model has **512**. The fix costs nothing in memory.
**It is model-specific — check `expert_count` first**; `ornith15` (256 experts) gains nothing from it.
Note tg is flat *again*: across two engine upgrades and an 8× `-ub` range, nothing has moved tg.

**Replicated on a second, unrelated MoE (2026-09-19): Ornith-1.5-35B-A3B, `qwen35moe`, 256 experts,
standard attention — solo, b11046, `-b 2048`, 2 reps.**

| `-ub` | pp4096 @ d0 | **pp4096 @ d32768** | tg128 | tg128 @ d32768 | peak GPU |
|---|---|---|---|---|---|
| 256 | 674.05 ± 5.74 | 391.34 ± 10.36 | 58.45 | 50.81 | 30.61 GiB |
| 512 | 854.77 ± 1.98 | 477.81 ± 6.98 | 58.83 | 51.02 | 30.86 |
| **1024** | **984.89 ± 0.08** | **543.80 ± 2.53** | 58.85 | 50.89 | **31.40** |
| 2048 | 942.86 ± 0.09 | 481.66 ± 0.54 | 58.74 | 50.32 | 32.84 |

**Same knee (+39.0% at 1024), same 2048 regression, tg flat again** — on an architecture that shares
almost nothing with `qwen3next` beyond being a MoE. That replication is what turns "sweep per model
class" into a usable prior: **on gfx1151, expect MoE to want 1024 and dense to want 256**, then verify.

**`draft-mtp` depth on the same model** (seed 42, llama-cli default sampler — *not* greedy, see the
correction below; n_predict 256, one discarded warm-up run,
one shared baseline): baseline **58 t/s** → n=1 **64.2 (1.11×)**, n=2 62.2 (1.07×), n=3 **64.1
(1.11×)**, n=4 **54.3 (0.94×)**. Two readings worth keeping: the **ceiling is only 1.11×**, nowhere
near qwen38's 1.79× — speculation is strongly model-dependent — and **n=4 is already below baseline**,
re-confirming non-monotonic depth on a second model. n=1 and n=3 tie within noise (0.16%, single
runs), so n=3 is shipped as llama.cpp's default rather than claiming a winner.

**Speculator A/B on ornith15 (2026-10-02, b11046, seed 42, default sampler, n_predict 256).** `ornith-ai`
published a first-party DFlash block-diffusion **draft model** for this exact base on 2026-09-28,
so `draft-dflash` became testable against the incumbent `draft-mtp`:

| config | t/s | ratio |
|---|---|---|
| no speculation | 57.9 | 1.00× |
| `draft-mtp n=3` (previous default) | 64.1 | 1.11× |
| `draft-dflash` + **BF16** draft (0.73 GB), n=3 | 66.1 | 1.15× |
| **`draft-dflash` + Q8_0 draft (0.39 GB), n=3** | **70.8** | **1.22×** |

Two findings worth keeping. **The smaller, lower-fidelity draft wins.** Speculative decoding pays the
draft's latency on every step, so a draft that is half the size and slightly less accurate still comes
out ahead — the same "optimum in the middle" shape as this repo's *below Q4, smaller is slower* result.
And the **depth curve is sharper than draft-mtp's**: n=1 0.87× / n=2 1.11× / n=3 **1.22×** / n=4 1.01×
/ n=5 0.85× / **n=7 0.63×**. Following a vendor card's "use 5–7 for latency" would have cost 37%.
**n=3 has now won for three different speculators on this box**, which starts to look like a property
of the hardware rather than of any model. The ceiling is **1.22×, not the ~1.8× DFlash advertises** —
that figure is SGLang/vLLM on datacenter GPUs and does not transfer to Vulkan on an APU.

> **Harness bug found doing this (number 15).** The first run of that sweep reported **0 t/s for the
> baseline and all four depths**, then printed a confident `best: draft-mtp n=3 at 0 t/s (0x)` and the
> non-monotonic warning. Cause: `llama-cli` **removed `-no-cnv`**, so every process died in <1 s and
> the t/s regex fell back to 0. A fully-formed, entirely fictitious result — the exact failure mode
> this document exists to catalogue. `bench-spec.ps1` now **aborts** when a run yields no timing line
> and prints llama-cli's first error, instead of dividing by it.

> **Label correction (2026-10-02): these spec A/B runs were NOT greedy.** Both paragraphs above said
> "greedy, seed 42", but `bench-spec.ps1` never passed `--temp`, so every run used **llama-cli's
> default sampler** at seed 42. The numbers stand as measured — they are just a sampled regime, which
> is closer to how the server actually runs (temp 0.6) than greedy would be. The script now prints the
> sampler it used and takes `-Temp 0` for a genuinely greedy run; don't mix the two regimes in one
> table, since draft acceptance differs between them.

**Engine A/B b11046 → b11330 on ornith15 (2026-10-02, `-ub 1024`, solo, 2 reps).** Taken for
**correctness first**: [#28956](https://github.com/ggml-org/llama.cpp/pull/28956) fixes *wrong
results* when a `mul_mat` reads a slice of a larger cache, so b11046 could silently emit incorrect
output on some shapes. The speed was a bonus:

| test | b11046 | b11330 | Δ |
|---|---|---|---|
| pp512 | 1030.44 ± 15.60 | **1162.28 ± 1.86** | **+12.8%** |
| pp4096 | 985.29 ± 0.77 | 1017.98 ± 0.72 | +3.3% |
| pp512 @ d32768 | 547.01 ± 19.48 | 600.61 ± 45.30 | +9.8% *(±8%, weak)* |
| pp4096 @ d32768 | 548.49 ± 4.95 | 563.21 ± 4.30 | +2.7% |
| tg128 | 58.88 ± 0.33 | 58.98 ± 0.44 | +0.2% *(noise)* |
| tg128 @ d32768 | 50.99 ± 0.05 | 50.70 ± 0.23 | −0.6% *(noise)* |
| peak GPU | 30.38 GiB | 30.38 GiB | — |

Determinism re-confirmed on b11330 at the serving `-ub 1024`: 12/12 byte-identical. The ubatch knee
was re-swept in case [#29182](https://github.com/ggml-org/llama.cpp/pull/29182) (MoE-aware
`mat_mul_id` tile selection) had moved it; it had not — `pp4096 @ d32768` 508.8 (512) / **561.7
(1024)** / 506.6 (2048). tg has now been flat across **four** engine builds.

### Multi-slot: speculation and batching compete (ornith15, b11330, `-ub 1024`, 2026-10-02)

Aggregate generation t/s with N clients firing at once, one slot per client:

| concurrent clients | `draft-dflash` ON | speculation OFF |
|---|---|---|
| 1 | **51.0** | 44.3 |
| 2 | **61.8** | 58.1 |
| 4 | 49.3 | **84.9** |
| 8 | — | **92.1** |

Speculation wins below ~3 concurrent requests and loses badly above (**−42% at 4 clients**): both
techniques spend the same per-step batch dimension, one on draft tokens, the other on other users.
This reproduces the qwen38 result on a different model *and* a different speculator. Scaling plateaus
after 8 slots (+7% from 4 → 8). **Pick the config from the traffic you actually have**: this box's apps
were observed via `/slots` holding several cached conversations with only ever **one**
`is_processing`, i.e. sequential — so the shipped config is 2 slots *with* speculation.

**Stability has a total-KV ceiling well under the memory budget, and speculation lowers it:**

| slots × per-slot ctx | total KV | spec | result |
|---|---|---|---|
| **2 × 262144** | 512 K | on | **stable** — 10/10, 51.3 @1 / 60.1 @2 clients, 40.8 GB ← shipped |
| 3 × 262144 | 768 K | on | unstable — 4/10 OK, 6 child restarts |
| 4 × 262144 | 1 M | on | unstable — child crashes repeatedly |
| 4 × 262144 | 1 M | off | stable — 10/10, 82.5 t/s @4, 40.6 GB |
| 8 × 65536 | 512 K | off | stable — 92.1 t/s @8, 34.9 GB |
| 8 × 262144 | 2 M | off | unstable — 2/10 OK, 5 child restarts |

Every failure sat at **45–52 GB committed of ~109**, so this is an allocation limit, not capacity.
**The failure mode is easy to misdiagnose:** the *child* model process crashes and the router parent
reloads it, so clients see intermittent `HTTP 500 "proxy error"` while `llama-server` still shows as
running. `metrics-exporter.ps1` now exports `llamacpp_child_restarts_total` for exactly this — alert on
`increase(llamacpp_child_restarts_total[1h]) > 0`.

### b11414, speculation at the serving temperature, and new models (2026-10-05)

**Engine b11330 → b11414** (ornith15, `-ub 1024`, solo, same session, 2 reps). Taken for correctness:
[#29942](https://github.com/ggml-org/llama.cpp/pull/29942) fixes a use-after-free in the chat tool-call
parser, and ornith15 serves tool calls. Speed is a wash:

| test | b11330 | b11414 | Δ |
|---|---|---|---|
| pp512 | 1008.15 ± 45.62 | 999.77 ± 14.55 | −0.8% *(noise)* |
| pp4096 | 1008.74 ± 2.16 | 1001.92 ± 5.23 | −0.7% |
| tg128 | 58.58 ± 0.36 | 57.34 ± 0.16 | −2.1% |
| pp4096 @ d32768 | 560.97 ± 4.60 | 563.23 ± 4.53 | +0.4% |
| tg128 @ d32768 | 50.10 ± 0.25 | 50.14 ± 0.09 | +0.1% |

Gates on b11414: determinism 12/12 with the dflash draft at `-ub 1024`; the shipped 2 × 262144 +
speculation config served **20/20 concurrent requests with 0 child restarts**.

**Speculation re-measured at temp 0.6** — the temperature the server actually samples at. Every
earlier A/B ran llama-cli's default sampler (see the label correction above). b11414, seed 42,
n_predict 256, single runs, baseline 57.4–57.9 t/s:

| config | t/s | ratio |
|---|---|---|
| `draft-dflash` + Q8_0 draft, n=3 | **68.3** | **1.19×** ← serving |
| `draft-mtp` n=3 | 61.3 | 1.06× |
| `draft-mtp --spec-draft-sampling probabilistic` n=3 / **n=2** / n=1 | 57.9 / **67.4** / 60.5 | 1.01× / **1.17×** / 1.05× |

Probabilistic draft sampling ([#27694](https://github.com/ggml-org/llama.cpp/pull/27694)) lifts MTP a
lot at its best depth but does not overtake DFlash. It also moved MTP's peak from n=3 to **n=2** —
the first speculator on this box whose peak was not n=3, so "sweep downward" still applies.

**What DFlash costs on prefill**, through the server (16,030-token prompt, cache-busted, 3 reps after a
discarded warm-up): **909 t/s without speculation → 819 t/s with DFlash (−10%)**. That is far from the
halving reported in [#29982](https://github.com/ggml-org/llama.cpp/issues/29982), and +19% tg is worth it.

**Qwen3.8-Flash-Next UD-IQ4_XS** (qwen4exp, 125B / ~6B active, 87 GB), b11414, 1 slot, ctx 65536:

| | result |
|---|---|
| `-lm none` | **fails** — free system RAM 26 GB → 1.1 GB in 24 s (guard kill): the 28.8 GB per-layer embedding table goes to host RAM |
| `-lm mmap` | fails the same way |
| **`-lm none --lazy-mode on`** | **loads**: 68.9 GB GPU committed, ~23.6 GB system RAM still free |
| determinism (12 runs, MTP draft) | 12/12 identical |
| tg, 4000-token generations | **20.6 t/s** plain; **26.9 t/s** with the ggml-org MTP draft n=3 (1.31×, 64% of drafts accepted) |
| pp @16K | 380 t/s plain, 352 t/s with MTP |

Two costs that rule it out as the default today: lazy reads **grow host RAM during long generations**
(free RAM fell 22 → 16.5 GB across one bench, and the box then hit critical memory pressure), and on
this setup it is one slot only ([#28280](https://github.com/ggml-org/llama.cpp/issues/28280)) and
text-only ([#29093](https://github.com/ggml-org/llama.cpp/issues/29093)). It is also a heavy thinker —
a 600-word essay request exhausted a 4000-token budget in reasoning. Its quality is unmeasured here.

**Holo4-35B-A3B** Q6_K (ornith15's arch, agentic finetune): determinism 12/12, correct tool call,
50.6 t/s while sharing the GPU with the live router.

**Ling-3.0-flash-VL** Q4_K_M (124B / ~5.5B active, 512 experts, `bailingmoe3` KDA hybrid, 73.3 GiB),
b11414, solo, 1 slot, ctx 65536:

| | result |
|---|---|
| load | 20 s, **76.5 GB** GPU committed, system RAM untouched (min 24.5 GB free) |
| determinism (12 runs, temp 0, `-ub 1024`) | 12/12 identical |
| tg, ~900-token answers | **32.4 t/s** |
| pp @16K | **172 t/s** — 5.3x slower than ornith15 (909) |
| vision / tool call / trick question | OK / OK / correct |

Of the three big candidates it is the most usable: vision works (Flash-Next's does not on Vulkan), host
RAM stays flat (Flash-Next's grows), and it thinks briefly. The slow prefill is the cost — a 32K-token
prompt takes over three minutes before the first word.

**Not reproduced: [#27604](https://github.com/ggml-org/llama.cpp/issues/27604)** — a server-wide hang
after a client aborts a stream while another request is mid-prefill, reported on this exact GPU.
Run with the issue's own script against Ornith, 2 slots + DFlash, b11330: **6/6 rounds OK**, both
directly and through a router. The prompt must be cache-busted per round; with a reused prompt the
"heavy" request is served from cache in seconds, the abort never overlaps a prefill, and the test
passes without testing anything.

`-b` genuinely does not matter: at matched `-ub` it moves nothing (129.5 vs 129.8 at 1024;
107.8 vs 112.4 at 2048; 167.4 / 168.9 / 169.0 across three configs at 256 or below).

The 512 control was run in a separate invocation specifically to check that the differences were the
flag and not thermal or driver drift: 159.02 vs 159.16, a 0.1% spread. The sweep is reproducible.

**Quant: speed runs BACKWARDS from size** (all sanity-gated 3/3):

| quant | GiB | tg t/s |
|---|---:|---:|
| **UD-Q4_K_XL** | 16.69 | **20.06** |
| IQ4_XS | 14.63 | 19.63 |
| UD-Q3_K_XL | 12.52 | 18.17 |

Dequantisation ALU cost outweighs the bandwidth saved: `Q4_K` unpacks cheaply, `IQ4_XS`/`Q3_K` do
not. Below ~Q4_K you spend compute to save bandwidth you were not short of. **Do not shrink the
quant for speed on this box.**

### Round 3 (2026-08-16, b10431): the other side of the curve — and a better default

Every quant above was at or below `UD-Q4_K_XL`, so "Q4_K_XL is optimal" only ever meant *it was the
largest one tried* — the same error the `-ub` sweep made calling 512 optimal before anyone tested
256. Measured upward, and against a **pure** K-quant, with `llama-bench` (no speculation, so `tg`
here is the unaccelerated figure — multiply by ~1.79 for served throughput):

| quant | GiB | pp4096 | pp16384 | tg128 |
|---|---:|---:|---:|---:|
| UD-Q4_K_XL *(mixed, previous default)* | 16.68 | 192.6 | 182.7 | 11.41 |
| **Q4_K_M** *(pure)* | **15.92** | **195.3** | **184.0** | **12.04** |
| Q5_K_M *(pure)* | 18.46 | 180.9 | 173.5 | 10.57 |

**`Q4_K_M` wins on every axis at once** — +0.7% prefill, **+5.5% generation**, and 0.76 GiB
*smaller*. Errors are ±0.01–0.7, so the generation gap is ~500× the run-to-run spread.

**Q5_K_M settles the open question: Q4 really is the peak, not just the edge of the tested range.**
Going up costs 5.7% of prefill and 12.2% of generation against Q4_K_M. Above Q4 bandwidth reclaims
the lead; below it dequantisation cost does. The curve has a top and we are standing on it.

**The hypothesis that motivated this was mostly wrong, which is the useful part.** A per-op profile
showed `UD-Q4_K_XL`'s `iq4_xs` tensors were the slowest matmul in the prefill — 878 ms of a 2990 ms
ubatch at half the GFLOPS of the `q5_K` tensors beside them — and projected up to **13%** of prefill
from removing them. Actual prefill gain: **0.7%**. The slow matmul was real and eliminating it
bought almost nothing, because prefill here is not bound by that term. What *did* move was
**generation**, which the hypothesis never mentioned.

> ⚠️ **Do not switch the default on this alone.** `UD-Q4_K_XL` is an Unsloth *Dynamic* quant, which
> spends extra bits on the tensors most sensitive to quantisation — that is the entire reason it
> exists, and it is why it carries the `iq4_xs` tensors that cost the speed. **The quality delta
> between it and plain `Q4_K_M` is unmeasured here.** 5.5% of generation is a poor trade for an
> unknown quality regression, and this repo has been burned by exactly that shape of assumption.
> Run both through the eval suites before changing what `run-solo.ps1` serves.

### Round 4 (2026-08-17): the curve, and what it says about the box

Extending upward to `Q6_K`, all five re-run in one session on one binary:

| quant | GiB | pp4096 | pp16384 | tg128 | **tg × GiB** |
|---|---:|---:|---:|---:|---:|
| **Q4_K_M** | 15.92 | **195.7** | **183.7** | **12.06** | 192.0 |
| UD-Q4_K_XL | 16.68 | 194.6 | 183.2 | 11.44 | 190.8 |
| Q5_K_M | 18.46 | 184.1 | 174.1 | 10.58 | 195.3 |
| Q6_K | 21.30 | 167.1 | 158.6 | 9.21 | 196.2 |

**Look at the last column.** `tg × size` is constant to **2.8%** across a 34% span of model size. At
Q4 and above, generation on this box is doing nothing but reading weights:

```
tg  ≈  194 GiB/s  /  model size in GiB
```

That is **~81% of the 238 GiB/s theoretical** for this part's LPDDR5X — a good efficiency figure,
and it means the quant question for a *dense* model has no interesting answer above Q4. You are
buying tokens per second at a fixed exchange rate of gigabytes. It predicts `Q8_0` (27.05 GiB) at
**7.2 t/s**; that run was interrupted and is the obvious way to falsify this.

**Prefill behaves completely differently, and the contrast is the point.** From `Q4_K_M` to `Q6_K`
the model grows 34% while prefill falls only 14% — nothing like the 1/size that generation follows.
**Prefill is compute-bound; generation is bandwidth-bound.** Which is why `-ub` (a compute-tiling
knob) moves prefill 29% and barely touches generation, while the quant moves generation and barely
touches prefill. Two different bottlenecks, two different levers, and neither one helps the other.

> **This law is per-model, NOT per-box. Do not apply it across architectures.** It says a *dense*
> 27B reads all its weights every token. `Ornith-1.0-35B` is 23.0 GiB and generates at **62.4 t/s** —
> 7× what this formula predicts — because it is MoE and only a fraction of its weights are active
> per token. The right general statement is `tg ≈ 194 / (GiB actually read per token)`, and for MoE
> that is much smaller than the file.

**Reproducibility:** rounds 3 and 4 agree within **0.36%** on every figure. So the `Q4_K_M` vs
`UD-Q4_K_XL` generation gap (5.4%) is roughly 15× the run-to-run spread, and the `Q6_K` gap is
enormous. `llama-bench` timing noise is not what is being reported here.

**Other flags** (baseline = UD-Q4_K_XL, `draft-mtp` n=3, f16 KV, 20.06 t/s):

| change | tg | verdict |
|---|---:|---|
| `-ctk/-ctv q8_0` | 20.23 | **free** — take it, halves KV |
| `-ctk/-ctv q4_0` | 18.99 | −5%, no reason to go below q8_0 |
| `-fa off` | 17.62 | −14%, keep flash attention on |

**`reasoning_effort`: the default is optimal and the intuition is inverted.**

| task | `low` | `medium` | **`xhigh`** (default) |
|---|---|---|---|
| easy | 19 tok / 2.9 s | 30 / 3.3 s | 27 / 4.0 s |
| mid | 249 / 11.7 s | 234 / 10.8 s | **158 / 8.9 s** |
| hard | 1132 / 46.7 s | 1370 / 55.8 s | **577 / 26.9 s** |

`xhigh` is **1.7x faster** than `low` on the hard task. The setting swaps instruction text, not a
token budget, and it governs ANSWER length more than thinking length — on the hard task `low` emitted
623 chars of thinking but 3045 of answer, `xhigh` 723 and only 1384. Setting `low` to save time makes
hard requests **74% slower**. n=1 per cell; quality unmeasured.

### Round 5 (2026-08-18, b10431): reference fidelity — which quant lands closest to the reference

Rounds 2–4 answered *which quant is fastest* (Q4_K_M) but left the question that actually decides the
default **unmeasured**: the round-3 note flagged that `UD-Q4_K_XL` (an Unsloth *Dynamic* quant, which
keeps quality-sensitive tensors at higher bits) might be worth its 5.5% generation penalty over plain
`Q4_K_M`, and that *"the quality difference between them is unmeasured here."* This round measures reference
fidelity as one part of that trade-off.

**Why not the eval suites.** The suites contain 7 code tasks and 29 tool cases, and bug 13
(temp-0.3 turn-1 loops) is still open. They do not establish a reliable task-quality difference
between these two quants here (see §2). This round instead measures reference fidelity.

**The instrument.** KL-divergence of each candidate's next-token distribution against the
**Q8_0** reference (27.05 GiB, ~99.3% fidelity), via `llama-perplexity --kl-divergence`. This
non-generative comparison does not use turn-1 generation and samples the same sequential token
positions for each quant. Those positions share context and are not independent observations.
It measures the distributional fidelity that UD-Dynamic aims to preserve, not task success.
Corpus: ~48k tokens of **public** repo code + docs + synthetic tool-call JSON (never the private eval
content — that is both a publishing hazard and contamination-adjacent). Identical corpus and flags
(`-ngl 99 -fa on`, f16 KV) for all three arms.

| vs Q8_0 reference | `Q4_K_M` | **`UD-Q4_K_XL`** | UD advantage |
|---|---:|---:|---:|
| **Mean KLD** | 0.016814 ± 0.000196 | **0.011165 ± 0.000149** | **−34%** |
| Median KLD | 0.008432 | **0.005780** | −31% |
| 99.0% KLD *(tail)* | 0.128438 | **0.079130** | −38% |
| 99.9% KLD *(tail)* | 0.392617 | **0.279021** | −29% |
| Maximum KLD | 1.663981 | **1.281838** | lower |
| Top-1 token agreement | 93.57% | **94.37%** | higher |
| PPL ratio to reference | 1.00623 | **1.00396** | closer |
| RMS Δp | 3.96% | **3.31%** | lower |

**`UD-Q4_K_XL` is closer to the reference on every reported metric** on this fixed corpus.
Mean KLD is 0.011165 vs 0.016814, a difference of 0.005649 and a **33.6% reduction relative to
`Q4_K_M`**, exceeding the pre-set ~2% relative-separation threshold as a point estimate. These
results are consistent with UD-Dynamic's intended effect, but do not isolate the effect of its
higher-bit tensors. The ± values are retained as reported; their uncertainty interpretation is
not established here. Token-level errors do not estimate run-to-run variation, and neither an
independent effective sample size nor between-run or between-corpus uncertainty is reported.

**Decision:** serve **`UD-Q4_K_XL`**. The reported 5.5% generation penalty vs `Q4_K_M` buys about
34% lower mean divergence from reference on this corpus, a trade worth making for the serving
default. `Q4_K_M` stays a benchmark artifact, not the serving default.

> **Scope, stated plainly.** This supports the local *quant* choice for Qwen3.8-27B, on this corpus and
> reference. It does not settle task success for either quant or the **cross-model** quality ranking
> (the withdrawn four-way tie in §2). KL is fidelity-to-`Q8_0`, not goodness-of-answers.

### Recommended serving config for Qwen3.8-27B (all MEASURED)

```
--model Qwen3.8-27B-UD-Q4_K_XL.gguf -ngl 99 -fa on
--spec-type draft-mtp --spec-draft-n-max 3     # 1.79x; 4 and 5 are WORSE than no speculation
-b 2048 -ub 256                                # DENSE: -ub is the knob; 1024 costs 29% of prefill
                                               # MoE inverts it -- qwen3next wants -ub 1024 (+34.8%)
-ctk q8_0 -ctv q8_0                            # free, halves KV to ~32 KiB/token
-c 262144                                      # full context costs only ~3%
```
Leave `reasoning_effort` alone. `UD-Q4_K_XL` is the pick on **both** axes: fastest-tier on speed
(within 5.5% of the fastest quant) and closest-to-`Q8_0` on reference fidelity (Round 5, KL-divergence).

```mermaid
xychart-beta
    title "Prefill throughput vs --ubatch-size (higher is better)"
    x-axis "--ubatch-size" [2048, 1024, 512, 256, 128]
    y-axis "tokens/sec" 0 --> 190
    bar [107.8, 129.5, 159.0, 167.4, 169.0]
```

```mermaid
xychart-beta
    title "Generation t/s vs speculative draft depth (--spec-draft-n-max)"
    x-axis "draft depth" ["off", 1, 2, 3, 4, 5]
    y-axis "tokens/sec" 0 --> 22
    bar [11.33, 17.18, 19.11, 20.27, 16.53, 7.73]
```

Read the second chart carefully: depth **3** is the peak, and depth **5 is worse than turning
speculation off entirely**. This is the single easiest setting to get wrong by assuming "more is
better".

**Prefill, not generation, is the real long-context cost.** MEASURED on a long prompt
(the sweep's own pp column is unusable — it reused one prompt, so after warmup the server
re-evaluated only 4 tokens at `f_sim_best = 1.000`).

**Read the two rows carefully — they answer different questions.** llama.cpp's progress lines
report the *cumulative average to reach depth N*, which is the number most people quote and the
wrong one for planning. The instantaneous rate is what the next 2k tokens will actually cost:

| depth reached | 4k | 8k | 16k | 32k | 44k |
|---|---:|---:|---:|---:|---:|
| cumulative avg t/s | 169 | 150 | 133 | 110 | 97 |
| **instantaneous t/s** | **144** | **132** | **112** | **81** | **64** |

A 44,000-token prompt takes **~7.5 min to ingest** (452.67 s, cumulative — that part is exact).
But prefill at the 44k mark is running at ~64 t/s, not 97, so budgeting a 100k prompt off the
cumulative figure will underestimate it badly. Generating at 262k is nearly free; *filling* that
context is not. Set expectations on prefill, not on tg.

⚠️ Caveat on these two numbers: single run, and the second prompt was prefilled into a slot that
already held ~19k tokens (`f_sim_best = 0.306, f_keep = 0.999`), so it was not a cold cache. A
separate cold run at the same depth gave 164.7 t/s cumulative vs 129.6 here — a 29% spread.
Treat the curve as indicative of the *shape*, not as a calibrated constant.

---

## 2. Quality

### What is measured

Two private suites in `evals\`, written for this fleet and published nowhere — so no model has
trained on them. That matters: decontaminated **SWE-rebench scores A3B-class models ~4x below**
their self-reported SWE-bench numbers.

The **cases themselves are withheld** (see `docs\PUBLISHING.md`), so here is exactly what they
consist of — the numbers should be interpretable without handing over the answers.

#### Tool-calling suite — 29 cases over 10 tools

The tool schemas ARE public: `evals\tools\tools.json` defines a fleet-operations API —
`list_hosts`, `get_host_metrics`, `restart_service`, `deploy_model`, `search_logs`,
`create_snapshot`, `set_power_profile`, `list_models`, `benchmark_model`, `cordon_host`. Every case
is a natural-language request against that API; scoring compares emitted `tool_calls` against an
expected list (names, multiplicity, order for chains, and every expected argument).

| category | n | expected calls | what it isolates |
|---|---|---|---|
| `select` | 5 | 1 | picks the right tool for an unambiguous request, and does not invent one |
| `args` | 8 | 1 | extracts required + optional arguments: hostnames, ports, ints, floats, booleans, ISO dates |
| `enum` | 3 | 1 | enum params match the schema exactly — a power profile must be `powersave`/`balanced`/`performance`, not "low power" |
| `multi` | 3 | 2 | two *independent* actions in one request, **including the same tool twice with different arguments** |
| `chain` | 2 | 2 | two *ordered, dependent* actions ("snapshot X, then restart it") — order is scored |
| `abstain` | 5 | **0** | chat, out-of-scope and impossible requests where the correct answer is **no tool call at all** |
| `hard` | 3 | 1 | relative dates ("since the start of last month"), implied fields, under-specified asks needing discovery first |

**`abstain` is weighted equally on purpose.** A model that fires a tool at "thanks, that's all"
thrashes in an agent loop, and it is the category most models fail.

#### Agentic coding suite — 4 tasks × 3 turns, 70 hidden tests

Each task is a small self-contained Python API with no famous name — deliberately *not* LRU-cache or
two-sum, which are memorised (the superseded `archive\coding-eval` used exactly such a classic).
Turn 1 specifies it, turn 2 adds features, turn 3 reports a failing case to fix. Each turn is scored
only against the tests for features requested **so far**.

| task | entry point | what it is | turn-1 | turn-2 | total |
|---|---|---|---|---|---|
| `token_budget` | `BudgetTracker` | meter an agent's token spend per step, with a held-back reserve and validation | 12¹ | 8 | **20** |
| `shard_planner` | `plan_placement` | place model shards across hosts under capacity constraints | 8 | 6 | **14** |
| `window_merge` | `merge_windows` | merge overlapping time windows with precedence rules | 14 | 4 | **18** |
| `quant_pick` | `pick_quant` | choose a quantisation rung that fits a memory budget from a ladder | 11 | 7 | **18** |

¹ 10 `def test_` but **12 tests** — two are parametrized. Exactly why denominators are *calibrated*
by running the reference solution rather than counted statically.

Tests run in a locked-down Docker sandbox: no network, 512 MB, 1 CPU, `--pids-limit 128`,
read-only mount. Model-written code is untrusted.

**Tool calling** (29 cases) — a real OpenAI `tools` array → `message.tool_calls`, in a multi-turn
agent loop with tool results fed back. Categories: `select`, `args`, `enum`, `multi`, `chain`,
`abstain`, `hard`. *Abstain is the one most models fail* — a model that calls a tool for "thanks,
that's all" will thrash in an agent loop, so it is weighted equally on purpose.

**Agentic coding** (4 tasks × 3 turns) — write code, get told what failed, revise. Scored against
hidden pytest suites in a locked-down Docker sandbox (no network, 512 MB, 1 CPU, read-only mount).
**Every turn is scored**, so a model that breaks working code on turn 3 is visible.

### One-time setup: the sandbox image

The coding eval runs model-written code in a disposable container, so the image must exist first.
Without it `smoke.py` fails immediately with `unable to find image` / `DOCKER_NOT_FOUND` — build it
before anything else on a fresh box or after a Docker reset:

```powershell
docker build -f evals\code\Dockerfile.sandbox -t llm-eval-sandbox evals\code
```

Registry and package index are build ARGs, **public by default so the image builds anywhere**.
Behind a private mirror — which also avoids docker.io/pypi.org rate limits when rebuilding on a new
box — pass them explicitly:

```powershell
docker build -f evals\code\Dockerfile.sandbox -t llm-eval-sandbox evals\code `
  --build-arg BASE_IMAGE=<registry>/proxy/python:3.12-slim `
  --build-arg PIP_INDEX_URL=https://<nexus-host>/repository/pypi-proxy/simple
```

### How to run

```powershell
# Everything, all models, smoke-gated and respawn-proof
.\evals\run-guarded.ps1 -Models ornith-q5,laguna,qwen122b

# One model, one suite
.\evals\run-guarded.ps1 -Models ornith-q5 -SkipCode
.\evals\run-guarded.ps1 -Models qwen122b -SkipTools -Tasks quant_pick   # finish an interrupted run

# Prove the harness itself works (~30s) -- run-guarded does this automatically and REFUSES to
# start a multi-hour sweep if it fails
python evals\code\smoke.py
```

Results append to `evals\results-tools.jsonl` and `evals\code\results-code.jsonl`, each row carrying
timestamp, script mtime, model, and server args.

### How to read it — the part that matters

**1. A percentage without a confidence interval is not a result.**
The suite prints Wilson 95% CIs. With n=29, `28/29` is `[82.8%, 99.4%]` and `27/29` is
`[78.0%, 98.1%]`. Those overlap almost entirely. McNemar exact on the paired cases gives **p = 1.0**.

**2. This suite cannot rank models that are close.** It can tell you a model is *bad*. It cannot
tell you which of three good models is best. The coding suite's effective **n is 4 tasks, not 70
tests** — tests cluster inside tasks, so "70/70" implies far more evidence than exists. A single
test flipped between two *identical* temperature-0 runs. That was read as the noise floor at the
time; it was more likely bug 10 (greedy decoding looping), which makes the warning stronger, not
weaker — the suite could not rank these models, and it could not even reliably repeat itself.

Separating a true 95%-vs-85% pair at 80% power needs **~100+ paired cases**. To rank frontier-tier
models this suite would need ~100 tool cases and ~10 coding tasks.

**3. Read the flags, not just the score.**

| flag | meaning | do NOT treat as |
|---|---|---|
| `ENVIRONMENT` | the box failed (500, dead server, Docker down) | model quality |
| `TRUNC` | turn hit `max_tokens` | a wrong answer |
| `FRAG` | partial edit — code missing its entry symbol | broken code |
| `PARTIAL RUN` | a task never completed | a valid score |

**4. Properties reported separately from the score** — they are real, but they are not "wrong":
`parallel-batching` (does it emit ≥2 tool calls in one response, or sequence them?), truncation
count, median turns used.

### ~~Measured results (2026-08-04)~~ — WITHDRAWN 2026-08-15

> ### 🚩 The coding column below is invalid. Do not quote this table.
>
> Both suites ran at **temperature 0**. Greedy decoding drove models into repetition loops that
> emitted no answer at all — **9 of 9** truncated turns were loops, not verbose answers. The
> truncation rule (§"Scoring", bug 8) then graded each turn on the last *complete* answer, so a turn
> that produced nothing silently inherited the previous turn's score.
>
> Re-scoring the same stored transcripts with the rescue disabled:
>
> | model | task | raw | as published |
> |---|---|---|---|
> | Qwen3.5-122B | `token_budget` | **0/20** | 70/70 |
> | Qwen3.5-122B | `window_merge` | **0/18** | 70/70 |
> | Laguna-S-2.1 | `window_merge` | **no code emitted** | 70/70 |
>
> Written up as bugs **10** and **11** in [`../evals/README.md`](../evals/README.md). Sampling is now
> `temp 0.3 / seed 42`, scores are reported **rescued and strict side by side**, and a hard tier was
> added. Current status: [`RESULTS.md`](RESULTS.md).

| | tool calling | 95% CI | ~~coding~~ | turn 1 | trunc | tg |
|---|---|---|---|---|---|---|
| **Ornith-1.0-35B Q5_K_M** | 28/29 = 96.6% | [82.8, 99.4] | ~~70/70~~ | 45/45 | 1 | **~58 t/s** |
| Qwen3.5-122B-A10B Q4_K_XL | 28/29 = 96.6% | [82.8, 99.4] | ~~70/70~~ | 45/45 | 3 | ~34 t/s |
| Laguna-S-2.1 Q4_K_M | 27/29 = 93.1% | [78.0, 98.1] | ~~70/70~~ | 45/45 | 1 | ~14 t/s |

**What survives:** the `tg` column (from `llama-bench`, never routed through the eval harness) and
the observation that a saturated suite cannot rank anything. **Choosing Ornith on cost still
holds** — a quarter the size, 4x the speed — but "same measured quality" does not, and the
truncation column turns out to have been measuring the sampler rather than verbosity.

**Qwen3.8-27B is deliberately ABSENT from this table.** Its speed is measured (20.27 t/s, see §1)
and it is staged and verified working, but **no quality suite has been run on it**. Adding a model
to a quality table on the strength of its vendor's benchmark card is exactly the error this
document exists to prevent — especially here, where Qwen's own card shows it losing Terminal Bench
2.1 (73.0 vs 78.2) and NL2Repo (42.3 vs 47.6) to Opus 4.6 while winning on QwenSWEBench, a
benchmark Qwen authored. Run `run-model-suite.ps1` against it before it earns a row.

---

## 3. Running a trustworthy benchmark — the checklist

Learned the hard way. Each item corresponds to a wrong number that was actually published.

1. **Smoke-test the harness first.** `run-guarded.ps1` gates on `smoke.py`, which proves the sandbox
   discriminates good code from bad, that prose is not mistaken for code, and that **every task
   prompt is satisfiable by a reference solution**. That last check is what exposed a turn-3 prompt
   that contradicted its own hidden tests — it asked for a spend to succeed while the test asserted
   it fails, so it rewarded *ignoring the user*. Any model engaging with it scored 0.

2. **Demand solo occupancy, and measure it with `Total Committed`.** Not `Dedicated Usage` — WDDM
   trims an idle model's dedicated bytes to ~0 while it still holds the reservation, so two resident
   servers under-reported by **42.5 GiB** and the box silently blew past its ~109 GiB ceiling.
   `run-model-suite.ps1` refuses to start if anything else holds GPU memory.

3. **A failed request is never a pass.** Abstain cases expect zero tool calls, and a 500 produces
   zero tool calls — a completely broken run once scored **5/29 = 17.2%** and looked real.

4. **Never let the denominator shrink.** A task that never ran contributed `0/0` and vanished
   (`"34/34 = 100%"` with half the tasks unrun). Skipped tests left the total. A turn whose code
   fails to import reports `0/1`, not `0/20` — shrinking the denominator *precisely when the model
   did worst* (`47/51 = 92.2%` where the truth was `47/70 = 67.1%`). Denominators are now
   **calibrated** by scoring the reference solution at each turn.

5. **Grade only what was asked for.** Hidden suites are sectioned by turn; scoring turn 1 against
   turn-2/3 tests measures the *test file's composition*, not the model. All three models returned
   byte-identical first-turn scores because they could not do otherwise. Correctly scoped: 45/45.

6. **A truncated turn is not an answer.** Scoring truncations as zeros manufactured a
   95.7 / 74.3 / 72.9 spread between models that are identical. Score the last complete artifact and
   report truncation rate separately.

7. **Keep the raw output.** Extraction returning `""` once wrote empty transcripts — destroying the
   evidence that revealed that very bug. Raw `content` + `reasoning_content` are always saved.

8. **Never let PowerShell write a file another tool must read.** `ConvertTo-Json` re-wraps arrays as
   `{"value":[...],"Count":n}`; `Set-Content -Encoding UTF8` and `Add-Content -Encoding UTF8` add a
   **BOM** that makes `json.load` fail. Both cost a run. Use `[IO.File]::WriteAllText` with
   `UTF8Encoding($false)`.

9. **Record provenance on every row.** Three harness vintages once landed in one results file and
   the numbers were unattributable afterwards. Timestamp, script mtime, model, server args.

See `evals\README.md` for the full bug list with the fake number each one produced.

### Benching a new model

Drop the gguf in a model dir (`D:\llamacpp-vulkan\models` or `C:\llm-router\models`) and it is
benchable immediately — no script edit. `bench-big.ps1` **auto-discovers** every gguf on the box
(architecture read from the file's own header), so a model kept out of the registry — including a
local/private one — is selectable by its slug:

```powershell
.\scripts\windows\bench-big.ps1 -List                       # curated registry + auto-discovered models
.\scripts\windows\bench-big.ps1 -Only <slug> -Quick         # speed sweep (depths 0/8192, 1 rep)
.\scripts\windows\bench-spec.ps1 -Model .\models\<file>.gguf -Spec draft-mtp   # A/B speculative decoding
```

Speculative decoding is per-model: use `draft-mtp` only when the gguf carries an MTP head (its header
lists `nextn_predict_layers` / `qwen35moe` etc.) — `run-router.ps1` and `run-solo.ps1` detect this and
set it automatically. Depth is not monotonic; sweep `--spec-draft-n-max` rather than copying `3`.

The bench **stops any llama-server for a clean baseline** (a dirty baseline manufactures a bogus OOM),
so it will evict a running router — bench when the box is otherwise idle. `-All` stays the curated set;
discovered models are opt-in via `-Only`. Quality (eval suites) is a separate, heavier path —
`run-full-bench.ps1` / `run-guarded.ps1` — and its scores are governed by the checklist above.
