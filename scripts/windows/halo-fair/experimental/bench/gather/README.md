# Vulkan indexer tests on Radeon 8060S

These experiments measure GPU scoring of pooled keys and a complete synthetic gather-and-score graph. A pooled key can represent several context positions. Times are microseconds per invocation, including the graph submission overhead for the gather tests. They do not measure a server, a complete decoding step or tokens per second.

Run `python verify.py` with Python 3.10 or later. The checker prints the arithmetic mean of the recorded per-pass times for each arm and their relative change. A negative percentage means less time. Use `python verify.py --base PATH` to also check the baseline patches under `PATH`. This requires no GPU.

## Reproduce the build

Start with [the pinned upstream source](https://github.com/ggml-org/llama.cpp/tree/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c) in a fresh working tree with LF line endings. Apply the following files in order. This experiment includes its own short-query changes. Skip any earlier experimental indexer and fixture patches.

1. `01-base.patch`
2. `02-fair.patch`
3. `experimental/03-prefix.patch`
4. `experimental/04-vulkan.patch`
5. This folder’s `indexer.patch`
6. This folder’s `fixture.patch`

Use `git apply --check` before each `git apply`. The first four checksums are under `source.baseline_sha256` in `runs.json`. The last two and the CSV checksums are under `sha256`. Text digests normalize CRLF to LF. Binary checksums identify the tested files. Build the Vulkan backend and `test-backend-ops` in a fresh build tree because both the shader generator and the device layout changed.

## Run matched cases

Use a new process for each row of `runs.json` and apply its exact `env` dictionary. Both arms use the same executable and Vulkan library. Run `test-backend-ops MODE -b Vulkan0 -o OP`, substituting `test` or `perf` and the operation below. The `base` arm leaves tuning switches unset. The `short` arm enables the change being measured.

| Probe | Operation | Scope |
| --- | --- | --- |
| `gather` | `INDEXER_GATHER` | The complete graph gathers selected Q5_1 rows, reshapes the keys, fills head weights and scores queries. The candidate reads compressed rows directly. |
| `cross` | `LIGHTNING_INDEXER` | The scorer starts with already gathered F32 keys. The trial setting `GGML_VK_INDEXER_SMALL=all` measures short-query tiles across the crossover range. |
| `guard` | `LIGHTNING_INDEXER` | The setting `GGML_VK_INDEXER_SMALL=1` restricts the small tiles to 8,192–32,768 pooled keys. |

The available probes and their execution order are recorded in `runs.json`. For the gather fixture, the performance harness executes the entire graph once per timed iteration. Repeating just the final node would leave out the earlier operations and could prevent fusion. The scorer-only fixtures batch repeated operations. Compare times within a probe. Eight queries use the ordinary shader and give a control for run-to-run drift.

## Check correctness and telemetry

Each gather correctness pass compares 23 cases against the CPU. Tests cover nonaligned tails, scrambled indices, a strided cache view, fully masked queries, larger batches, shared fill values and externally observed intermediates. Mode 1 uses small binary fractions and requires exact results. Other cases retain the numerical tolerance check. `output_u64` is a repeatable fingerprint of the synthetic GPU scores. The checker compares fingerprints across arms. It cannot prove bit equality for arbitrary inputs.

Keep `adlx.csv` and `memory.csv` with the measurements. Timestamps cover the complete pass, including samples outside its start and end. The `overlap` field records whether the benchmark detected concurrent service requests or other run violations. ADLX reports the whole adapter. `other_gpu_entries` counts distinct background application names seen by the Windows collector. Their names are omitted and this count cannot measure their load. Blanks indicate missing counters. The verifier checks return codes, timestamp ordering, sample counts and coverage. Repeat with reversed order to assess drift before drawing conclusions about a speedup.

## Crossover measurements

The archive contains two original correctness runs and four timing passes per probe, in chronological order. Each timing sequence is baseline, candidate, candidate, baseline. The timing probes here are `gather` and `cross`. The `guard` option above is available for follow-up testing. These samples use the original Vulkan library. See [the row guard addendum](../gather-guard/README.md) for the subsequent layout checks.

At 262,144 pooled keys the complete gather-and-score graph averaged 1,750.65 to 267.97 microseconds for two queries and 1,757.15 to 415.27 for four. The eight-query comparison used the ordinary shader and took 1.2% longer in the candidate passes.

The table gives the change in scorer time when forcing `GGML_VK_INDEXER_SMALL=all` on already gathered F32 keys. Negative percentages mean faster execution. The eight-query column tracks drift on the fallback path.

| Pooled keys | 1 query | 2 queries | 3 queries | 4 queries | 8 queries |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 32,768 | -21.1% | -28.6% | -19.2% | -22.9% | +1.9% |
| 40,960 | -23.4% | -28.4% | -19.1% | -21.5% | -2.8% |
| 49,152 | -28.2% | -32.8% | -27.1% | -24.7% | +1.4% |
| 57,344 | -28.9% | -35.4% | -30.3% | -26.1% | +1.3% |
| 65,536 | -1.0% | -20.3% | -14.9% | -11.5% | +0.9% |
| 81,920 | +3.9% | +10.7% | -5.1% | -5.9% | -0.5% |
| 98,304 | +4.2% | +10.2% | -3.9% | -4.6% | -0.8% |

The first four tested sizes improved at every width from one to four. At 65,536 the one-query change was comparable to drift. The two largest sizes regressed at widths one and two. Treat `all` as an experimental setting. The test sampled seven discrete sizes with two passes per arm. It cannot locate a universal threshold between them.
