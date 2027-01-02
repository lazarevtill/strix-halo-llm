---
layout: guide
order: 10
section: Measure
platform: Shared method
title: "Benchmark concurrent inference"
description: "Measure completed work, first-token delay and simultaneous decode with fixed inputs."
keywords: "benchmark calculator Windows Linux server OS TPS tokens per second TTFT wall throughput pauses concurrency coding quantization reference fidelity KLD perplexity uncertainty experimental overlay prefix sharing donor slot stale wait GPU Vulkan paired rows direct gather n_kv FLASH_ATTN_EXT test-backend-ops"
---

# Benchmark concurrent inference

Start with the user action you want to improve. A streaming request, a tool call and an entire coding session have different completion criteria. Keep the unit of work fixed across runs.

## Compare final replies

Use the same successful assistant call, call ID and tool result in three fresh conversations. Reserve this test for tasks that are ready for the final answer.

| Final request | What to watch |
| --- | --- |
| Omit the tool list | Did the prompt lose a reusable prefix? |
| Resend the list in the same order and set `tool_choice="none"` | Did the route accept the option and return the exact answer? |
| Resend the list with automatic selection | Did the assistant request another tool? |

Never execute a second call in this test. Count it as an unfinished reply. Keep the first request identical within each comparison and use different private markers across workers. Rotate the order across independent batches of two and four. Record newly evaluated tokens on the final turn, time to the first visible answer, complete batch time and exact passes. A cached token count alone cannot tell you whether the task finished.

## Choose a check

| Check | What happens | What it can establish |
| --- | --- | --- |
| [Server check](INSTALL.md) | Inspects the engine and sends one small request | Device selection, route and response shape |
| [Concurrent probe](SCHEDULING.md) | Sends distinct prompts during active generation | Interference, actual overlap and response independence |
| [Experimental overlay](#check-the-experimental-overlay) | Exercises a shared prefix or a synthetic Vulkan operation | Whether a slot copied the intended state or a specialized GPU path ran |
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

| Metric | Calculation or interpretation | What to aim for and why |
| --- | --- | --- |
| Time to first token | First generated event minus submission time, including queueing and prefill | **Lower** starts the stream sooner. |
| First visible text | First user-visible text minus submission time. A tool-only turn might have none. | **Lower** shortens the wait for readable output. |
| Prefill rate | Newly evaluated input tokens divided by prompt evaluation time | **Higher** processes the same new input sooner. |
| Per-request decode rate | Output tokens over that request's generation interval | **Higher** generates more tokens per second for that request. |
| Common decode interval | Latest first token to earliest last token across the group. If empty, there is no simultaneous decode rate. | **Evidence of overlap.** A positive interval shows overlap between output streams. Pauses count toward the interval. Client timing alone cannot prove simultaneous GPU execution. |
| Wall throughput | Sum of completed output tokens divided by the interval from first submission to final completion | **Higher** delivers more output per second including queue time. |
| Longest stream pause | Maximum interval between consecutive generated events on an existing stream | **Lower** keeps an existing stream responsive. |
| Follow-up reuse | Sum of cached prompt tokens divided by the sum of follow-up prompt tokens when both counters exist | **Higher** can avoid repeated input work when the prompt and authorization still match. |

**Keep task success visible.** Higher pass rates mean more correct results. Lower error and timeout rates mean fewer unusable attempts. Extra output tokens can inflate throughput on an incorrect answer. GPU utilization, cache capacity and stream overlap describe conditions. Maximizing them alone can make replies slower.

Use actual token counts. A request can finish early, and a shorter answer can change the wall rate. Keep the slowest request visible. Exclude unrelated traffic from controlled comparisons and label it in the retained data.

### Find stalls that a token rate can hide

1. Timestamp submission, the first generated delta, the first nonblank answer or tool argument and the validated result. Track reasoning separately. A header, heartbeat or progress message is insufficient evidence that the user saw an answer.
2. Measure the longest gap between nonblank answer fragments and the delay to the first fragment. Keep the two numbers separate. If the gateway coalesces events, report chunk gaps. Only report token gaps when counters advance by one per event.
3. Start a long prompt after a second stream emits visible text. Repeat in reverse order, then add two independent streams. Change the expected value in each task and verify every answer. Check how long the arriving job waits and whether the active stream stalls.
4. Compare request IDs, slot occupancy and completed request counts with the planned workload. Mark the run as shared if another request overlaps, even when the client's own trace looks clean. Keep that result as a load observation and repeat the controlled comparison on a quiet server.

### Check whether a short request can get through

Keep one answer streaming. Start a large file review and a small lookup close together. Record which slot each request received and when both prompts first made progress. Repeat with the slots reversed. A queue that always starts at the lowest slot can make either task look fast by accident.

| Question | What to compare |
| --- | --- |
| Does the lookup wait behind the review? | First useful output for each slot order |
| Does the running answer freeze? | Longest gap between visible fragments during the overlap |
| Can repeated lookups starve the review? | Completed prompt tokens over time as new lookups arrive |
| Did the group finish sooner? | Time from first submission to last correct answer |

Run the same cases with the original policy and the candidate. Reverse the test order on the next pass. Show the first run after startup separately. A limit on the number of times a short request goes first can protect the long request. It does not bound seconds spent on each batch.

The [llama.cpp stall report](https://github.com/ggml-org/llama.cpp/issues/29175) describes one implementation. [Sarathi-Serve](https://arxiv.org/abs/2403.02310) and [research on fairness in chunked prefill](https://arxiv.org/abs/2606.09061) describe scheduling trade-offs. Measure them on your own runtime before choosing a batch size.

## Calculate TPS

![Illustrative timeline. A streams from 2 to 8 seconds and B from 4 to 6. Both stream for just 2 seconds.](assets/diagrams/overlap.svg)

In this example the group takes **eight seconds**. Six seconds elapse between the first token and the last completion. Only two seconds contain output from both workers. Use all eight seconds for wall throughput.

Use the [TPS calculator](https://strix.lazarev.cloud/#speed) with one run at the chosen slot count. Select the **Server OS** where inference ran, even if the client uses a different OS. Enter your own timings. The Windows and Linux fields both start blank. The calculator runs in your browser and sends no requests to an inference server.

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

The page keeps one set of measurements for each combination of server OS, slot count and context window. Switching back restores those measurements. Reloading clears them. Changing the reply reserve projects a different length at the same measured rate. For staggered arrivals, inspect the [common decode interval and longest pause](SCHEDULING.md#reproduce-the-pause) before drawing conclusions about individual users.

## Check correctness

Verify session markers, the requested tool and its arguments, the returned file and the follow-up. Run generated code only in a suitable sandbox. Keep strict scoring denominators, including failures and truncation. Classify an unavailable sandbox separately. See the [evaluation guide](https://github.com/lazarevtill/strix-halo-llm/blob/main/evals/README.md).

Keep raw outputs in private directories. In Windows PowerShell 5.1, verify JSON collection shape, BOMs and text encoding before parsing. See [experiment decisions](RESULTS.md) for interpretation.

### Check one tool call per worker

To compare file orders, use four workers in a single authorized project. Give workers 1 and 3 the same set of headers, and workers 2 and 4 another set. Include a different local limit in each worker's snapshot. Ask for one tool call containing a member name from a real header and the worker's own limit. Capture the tool arguments without executing them.

1. Run the same snapshots in filename order and [grouped order](CACHE.md#group-related-workers-in-one-project). Fix the expected values, questions, tool schema and sampling settings. Give each batch an independent cache namespace or a fresh, equal-length marker before the files.
2. Test simultaneous arrivals and then a 150 ms gap between submissions. Reverse the run order on the next pass. Keep first runs and cache hits separate.
3. Assemble streamed arguments by call index. Require exactly one call, the requested function, valid JSON, both expected values and the expected finish reason. A second call fails even if the first was correct. Record wrong values and cross-worker matches separately.
4. If the endpoint supports it, repeat with `parallel_tool_calls=false` only for tasks that require one call. Keep the same four concurrent requests. A per-response limit cannot verify the argument values.
5. Record the latest first event, total wall time, fresh tokens, actual copy events and task pass count per batch. Exclude traffic overlaps from clean speed comparisons and retain the failed runs in the audit. A tool proposal alone does not test execution or the follow-up turn.

## Check the experimental overlay

Start with the [experimental build](BUILD.md#build-the-experimental-overlay) in its own directory. Preserve the release for comparison. Run only on an isolated endpoint you control, with a fresh output directory and [ADLX plus Windows monitoring](GPU-MONITORING.md) across warm-up and measurement.

### Verify both prefix copies

A request may wait for one slot while another request still needs its old state. The slot supplying a prefix is the **donor**. This test forces the two copies to involve different histories. Leave experimental GPU overrides unset.

1. Use four slots with unified KV, prompt caching on and no separate RAM prompt cache. Check the startup log for `prompt sharing between slots is enabled`. For the exact-copy test, also check for `copy at the end of the shared tokens only`.
2. Seed slot 0 with a short prefix A. Keep the slot's cached state after completion. Start a long, unrelated prefix B on slot 1.
3. While slot 1 is still processing, send B with a different final question to slot 0. Wait for the log to show slot 0 waiting for slot 1. Then send A with a new question to slot 2 and independent work to slot 3.
4. Check the server log for `copying the first` with source 0 and destination 2, then source 1 and destination 0. Match each copy length to the cached-token count. Use distinct markers in the questions. Verify request overlap from timestamps.
5. Repeat both questions with caching off. Compare answers, tool arguments and markers. Report a missing copy, timeout or incorrect answer separately. A run that missed the overlap cannot establish that the dependency worked.

Pinning slots makes the copy path observable. To check **automatic slot choice**, remove the pins. Leave one long idle history and a much smaller one. Send a short request sharing only a common header, then append a turn to the long history. Check for `keeping long context in slot`, count the tokens recomputed and time both requests. Repeat with a strong prefix match to check that the scheduler keeps it.

### Verify Vulkan dispatch

Use the [benchmark cases and procedure](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/experimental/bench/README.md) for the overlay. Record the executable, matching DLLs, device and case list. The release test binary has a different set of cases.

| Test | One variable to change | Dispatch evidence with `GGML_VK_ROWS_TRACE=1` |
| --- | --- | --- |
| Paired row selection | Set `GGML_VK_ROWS_PAIR_MIN=8191` | Look for `sparse pair rows` and verify `n_group=2` in the timed case |
| Direct KV reads | Set `GGML_VK_ROWS_DIRECT=1` | Look for `direct gather active` and check the cell and slice counts |

1. Start with all four [experimental switches](BUILD.md#choose-a-vulkan-switch) unset. Use the same device and memory policy for both runs. The [published measurements](RESULTS.md#experimental-prefix-and-vulkan-results) used `GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM=1`.
2. Check numerical agreement before timing. Confirm the expected number of cases actually ran. An empty filter result or a skipped backend is inconclusive.
3. Use a fresh process for each setting. Collect a diagnostic trace, then time matching shapes with the same logging policy on both sides. Reverse the order and repeat. Keep cold shader compilation separate from steady-state timings.
4. Calculate time saved as `100 × (1 − experimental µs / control µs)`. Keep negative values and unmatched cases visible. Compare the entire client workflow separately using the [request timing fields](#read-the-timing-fields).

## Compare quantization fidelity on a fixed corpus

Use this check to isolate changes in next-token predictions. Keep the underlying checkpoint, tokenizer, template, data order, context length, chunk boundaries and evaluated positions identical. Change only the weight representation. For a KV precision test, keep the weights fixed instead.

1. Choose a private, representative corpus before comparing candidates. Save its exact bytes and a record of the evaluated token positions privately.
2. Check `llama-perplexity --help` in the same engine build. Where supported, use `--kl-divergence-base` to save reference distributions. Confirm the expected file size and available disk space first.
3. Score each candidate against the same reference and corpus with the build's `--kl-divergence` mode. Record the number of scored positions and any skipped chunks. Reject comparisons with mismatched tokenization or position counts.
4. Compare perplexity on the same token stream and the divergence from the reference distribution. Lower Kullback-Leibler divergence (KLD) means closer agreement on those positions. Inspect outliers as well as the mean.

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
