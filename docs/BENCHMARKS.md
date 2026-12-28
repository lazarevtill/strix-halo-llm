---
layout: guide
order: 10
section: Measure
title: "Benchmark concurrent inference"
description: "Measure completed work, first-token delay and simultaneous decode with fixed inputs."
keywords: "benchmark tokens per second TTFT wall throughput pauses concurrency Windows coding"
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

## Check correctness

Verify session markers, the requested tool and its arguments, the returned file and the follow-up. Run generated code only in a suitable sandbox. Keep strict scoring denominators, including failures and truncation. Classify an unavailable sandbox separately. See the [evaluation guide](https://github.com/lazarevtill/strix-halo-llm/blob/main/evals/README.md).

Keep raw outputs in private directories. In Windows PowerShell 5.1, verify JSON collection shape, BOMs and text encoding before parsing. See [experiment decisions](RESULTS.md) for interpretation.

## Interpret the parallel benchmark

The [Windows parallel script](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/bench-parallel.ps1) can issue a burst against an existing server. Inspect its workload and start [both collectors](GPU-MONITORING.md) first. It uses an HTTP batch and reports aggregate and per-request figures. Its summary selects the best aggregate rate across repeats. That can hide pauses and failed requests. Retain every attempt.

For a real coding comparison, prepare distinct disposable projects. Ask for a file read, a bounded edit and a test. Stagger one large read during another session's output. Record time to the first useful change and time to passing tests. Keep task failures in the denominator. Repeat with unchanged and changed prefixes.
