---
layout: guide
order: 10
section: Measure
title: "Benchmark concurrent inference"
description: "Measure completed work, first-token delay and simultaneous decode with fixed inputs."
keywords: "benchmark calculator TPS tokens per second TTFT wall throughput pauses concurrency Windows coding quantization reference fidelity KLD perplexity uncertainty"
---

# Benchmark concurrent inference

Start with the user action you want to improve. A streaming request, a tool call and an entire coding session have different completion criteria. Keep the unit of work fixed across runs.

## Choose a check

| Check | What happens | What it can establish |
| --- | --- | --- |
| [Server check](INSTALL.md) | Inspects the engine and sends one small request | Device selection, route and response shape |
| [Concurrent probe](SCHEDULING.md) | Sends distinct prompts during active generation | Interference, actual overlap and response independence |
| Client workflow | Runs a file read, answer and follow-up through the gateway | Client routing, tool exchange and session continuity |
| [Code evaluation](https://github.com/lazarevtill/strix-halo-llm/blob/main/evals/README.md) | Runs reviewed cases in an isolated sandbox | Executable correctness for those cases |

The direct probe contacts a running service and can displace cached sessions. Arrange a quiet window. Use an isolated endpoint and fresh output directory for experiments that change server settings.

## Record the workload

1. Verify ownership by PID and creation time. Record the engine, driver, hardware, sampler, prompt depth and cache format privately.
2. Start [ADLX and Windows monitoring](GPU-MONITORING.md) before warm-up. Record other GPU workloads and host headroom.
3. Keep the cold run. Repeat with the same prefix, then append a turn. Record processed and cached tokens separately.
4. Compare one, two and four clients. Run simultaneous and staggered arrivals separately. Keep the prompts and output budgets fixed.
5. For a mixed workload, start a stream and introduce a larger prompt while generation is active. Measure the interruption and the new user's delay.
6. Record errors, cancellations and extra tool calls. Preserve partial runs. Diagnose interruptions before repeating expensive work.

## Read the timing fields

| Metric | Calculation or interpretation |
| --- | --- |
| Time to first token | First generated event minus submission time, including queueing and prefill |
| First visible text | First user-visible text minus submission time. A tool-only turn might have none. |
| Prefill rate | Newly evaluated input tokens divided by prompt evaluation time |
| Per-request decode rate | Output tokens over that request's generation interval |
| Common decode interval | Latest first token to earliest last token across the group. If empty, there is no simultaneous decode rate. |
| Wall throughput | Sum of completed output tokens divided by the interval from first submission to final completion |
| Longest stream pause | Maximum interval between consecutive generated events on an existing stream |
| Follow-up reuse | Sum of cached prompt tokens divided by the sum of follow-up prompt tokens when both counters exist |

Use actual token counts. A request can finish early, and a shorter answer can change the wall rate. Keep the slowest request visible. Exclude unrelated traffic from controlled comparisons and label it in the retained data.

## Calculate TPS

Use the [TPS calculator](https://strix.lazarev.cloud/#speed) with one run at the chosen slot count. Its starting numbers are an arithmetic example. The calculator runs in your browser and sends no requests to an inference server.

1. Set **Active slots** to the number of concurrent requests. Add up the actual output tokens from all requests. Exclude prompt tokens.
2. Enter **Decode (s)** once for the group. Measure from the first generated token in the group to the last completion. Adding individual durations would count overlapping time twice.
3. Enter **First token (s)** from the first submission to that first generated token. This includes queueing and prompt processing.

| Result | Calculation |
| --- | --- |
| Total TPS | All output tokens ÷ group decode seconds |
| TPS per slot | Total TPS ÷ active slots, an equal-share average |
| Wall TPS | All output tokens ÷ (first-token delay + group decode seconds) |
| Full reply time | Reply reserve per slot ÷ average TPS per slot, excluding the initial delay |

For example, 1,200 tokens over 15 seconds give 80 total TPS. Four equal shares give 20 TPS each. With a 1.5-second initial wait, wall throughput is 72.73 TPS.

Changing the slot count divides the same total rate across a different number of slots. Measure again at each concurrency level. For staggered arrivals, inspect the [common decode interval and longest pause](SCHEDULING.md#reproduce-the-pause) before drawing conclusions about individual users.

## Check correctness

Verify session markers, the requested tool and its arguments, the returned file and the follow-up. Run generated code only in a suitable sandbox. Keep strict scoring denominators, including failures and truncation. Classify an unavailable sandbox separately. See the [evaluation guide](https://github.com/lazarevtill/strix-halo-llm/blob/main/evals/README.md).

Keep raw outputs in private directories. In Windows PowerShell 5.1, verify JSON collection shape, BOMs and text encoding before parsing. See [experiment decisions](RESULTS.md) for interpretation.

## Compare quantization fidelity on a fixed corpus

Use this check to isolate changes in next-token predictions. Keep the underlying checkpoint, tokenizer, template, data order, context length, chunk boundaries and evaluated positions identical. Change only the weight representation. For a KV precision test, keep the weights fixed instead.

1. Choose a private, representative corpus before comparing candidates. Save its exact bytes and a record of the evaluated token positions privately.
2. Check `llama-perplexity --help` in the same engine build. Where supported, use `--kl-divergence-base` to save reference distributions. Confirm the expected file size and available disk space first.
3. Score each candidate against the same reference and corpus with the build's `--kl-divergence` mode. Record the number of scored positions and any skipped chunks. Reject comparisons with mismatched tokenization or position counts.
4. Compare perplexity on the same token stream and the divergence from the reference distribution. Lower Kullback–Leibler divergence (KLD) means closer agreement on those positions. Inspect outliers as well as the mean.

The [upstream perplexity guide](https://github.com/ggml-org/llama.cpp/blob/master/tools/perplexity/README.md) describes the two passes. Use a new local path for each reference. The second pass reads the saved reference. Confirm the file and both input paths before running.

```text
llama-perplexity -m REFERENCE_FILE -f CORPUS_FILE -c 2048 --kl-divergence-base NEW_REFERENCE_PATH
llama-perplexity -m CANDIDATE_FILE -f CORPUS_FILE -c 2048 --kl-divergence-base NEW_REFERENCE_PATH --kl-divergence
```

### Interpret the KLD comparison

The tool scores next-token distributions at fixed positions without generating answers. The **reference** supplies the target distribution. The **baseline** is the first candidate scored against it. Score the proposed replacement against that same reference.

| Question | What to report |
| --- | --- |
| Which candidate was closer? | Compare mean KLD on the same scored positions. Lower is closer. Inspect the upper tail for large disagreements. |
| How large was the change? | For baseline mean `B` and replacement mean `C`, the relative reduction is `100 × (B − C) / B` percent when `B > 0`. A negative result means divergence increased. If `B = 0`, report the absolute difference only. |
| Did it clear a decision threshold? | State the threshold chosen before the comparison. Crossing it is a point estimate for this corpus. Assess uncertainty separately. |
| How stable is the result? | Adjacent token positions share context. Treating each token as an independent sample can overstate precision. Preserve any printed `±` values and identify what they measure before interpreting them. |

To check repeatability, rerun the same inputs under the same conditions. To check generalization, compare both candidates on additional independent documents or corpora. Token counts alone establish neither. Keep corpus contents, reference files and individual measurements private.

Use [separate task and latency checks](RESULTS.md#separate-precision-from-task-quality) before adopting a change.

## Interpret the parallel benchmark

The [Windows parallel script](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/bench-parallel.ps1) can issue a burst against an existing server. Inspect its workload and start [both collectors](GPU-MONITORING.md) first. It uses an HTTP batch and reports aggregate and per-request figures. Its summary selects the best aggregate rate across repeats. That can hide pauses and failed requests. Retain every attempt.

For a real coding comparison, prepare distinct disposable projects. Ask for a file read, a bounded edit and a test. Stagger one large read during another session's output. Record time to the first useful change and time to passing tests. Keep task failures in the denominator. Repeat with unchanged and changed prefixes.
