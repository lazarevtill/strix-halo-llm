---
layout: guide
order: 9
section: Tune
platform: Shared method
title: "Choose the next speed experiment"
description: "Pick one controlled comparison for a slow first reply, uneven streams or high memory use."
keywords: "speed tps tokens per second throughput latency slow prompt performance GitHub guides gfx1151 Radeon 8060S Vulkan Windows HIP cross-agent cache tool ordering prefix reuse WHIRL"
---

# Choose the next speed experiment

Start with a [verified allocation](MULTI-USER.md) and save a private baseline. Keep inputs, sampler, engine, driver and hardware fixed except for the variable under test.

| Symptom | Observe first | Controlled comparison |
| --- | --- | --- |
| Slow first reply | Queue delay, prompt tokens processed and prefill rate | Same prefix cold, then repeated |
| Long pauses when another user joins | Gap between emitted tokens and newcomer latency | Same arrivals at two mixed-batch caps |
| Good total throughput, one slow user | Slowest request and common decode interval | Two clients, then four with the same work per client |
| Slow tool follow-ups | Reused prefix length and requests per completed workflow | Stable tool order versus changed prefix |
| Memory pressure after several turns | Checkpoint count, working set, available RAM and paging | Same histories with one checkpoint change |
| Speculation regresses | Draft acceptance, verification cost and memory | Baseline, then one compatible proposal method |
| Faster output with weaker answers | Completeness, recall and execution outcomes | Identical prompts and reference checks with fixed denominators |

## Decide whether to keep a change

1. Record an isolated baseline and confirm [telemetry coverage](GPU-MONITORING.md).
2. Test cold and warm requests separately. Repeat each case and retain slow or incomplete runs.
3. Run both simultaneous and staggered requests. Flag unrelated traffic. List any differences in input depth and generated length.
4. Compare the user's completion time, the worst affected stream and the quality check. Include time spent waiting for tools.
5. Keep a rollback build and its flags together. Reject changes that fail required behavior or exhaust headroom.

See [profile decisions](OPTIMIZATION.md), [measurement definitions](BENCHMARKS.md) and [experiment decisions](RESULTS.md).

## Which Strix Halo guides transfer to Windows Vulkan?

Use [the Strix Halo guide](https://github.com/hogeheer499-commits/strix-halo-guide) for the experiment history. Its [Windows chapter](https://github.com/hogeheer499-commits/strix-halo-guide/blob/5d4f24a67ec79c217eafabb8e1b9b3ca70ca17b4/WINDOWS_START.md) and [backend comparisons](https://github.com/hogeheer499-commits/strix-halo-guide/blob/5d4f24a67ec79c217eafabb8e1b9b3ca70ca17b4/BACKEND_CROSSOVER.md) help separate operating system, driver and workload effects. A result from Linux RADV or Windows HIP needs a new run on Windows Vulkan.

| Observation | Test next | Limit |
| --- | --- | --- |
| Prompt processing slows after a short answer | Time a narrow graph followed by a wide one. Count command submissions with tracing enabled, then time both graphs without tracing. | [The submit experiment](RESULTS.md#when-graph-width-changes) uses matrix multiplies. A server must also pass the first-token and concurrent-stream tests. |
| Several agents decode together | Compare two queries with three or four. Check each score and selected row before timing the full graph. | [The guarded shader](RESULTS.md#keep-the-two-query-path-unchanged) helped at three and four simultaneous queries. Check the graph width and pooled column count before expecting a change. |
| A newly installed binary starts slowly | Record process launch, readiness, first output and time to finish. Repeat from the same executable path, then compare fresh paths in reverse order. Keep the driver and clocks in the record. | Shader compilation, driver pipeline creation and KV reuse are separate. A fresh directory alone cannot prove a cold driver cache. |
| Two related agent tasks reread the project | Keep the rendered tool list, reasoning settings and shared files stable. Change a single file and compare fresh tokens with [the multi-agent test](CACHE.md#share-unchanged-files-across-different-agent-tasks). | The [four-agent soak](https://github.com/botAGI/strix-halo-multislot/tree/main/part2-four-agents-100k) used six separate slots. Recheck capacity on your server. |
| A helper request interrupts a stream | Log actual HTTP overlap and inter-token gaps. Compare one prefill limit at a time. | [WHIRL's adaptive batching](https://github.com/tsaipifong/whirl-llm/blob/main/docs/guide/en/server.md#batching) is a design reference from another backend. Its command-line options do not configure Halo Fair. |
| A second agent shares the instructions but edits different files | Look for the earliest token that diverges and the preceding usable checkpoint. | The [system checkpoint design](https://github.com/tsaipifong/whirl-llm/blob/main/docs/guide/en/kv-and-caching.md#system-ckpt) and [idle prefix reuse discussion](https://github.com/ggml-org/llama.cpp/discussions/30664) describe different mechanisms. The candidate's cross-slot donor must be processing a task. A warm idle slot can still serve its own next request. |
| Throughput changes at a batch boundary | Profile actual matrix widths before investigating [wide matvec dispatch](https://github.com/halo-box/strix-llama.cpp/blob/0d74e79f9a7c06806e15ae029ca9e3b841b21031/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L9067-L9162). Compare prefill and decode separately. | The [eight versus nine sequence result](https://github.com/hogeheer499-commits/strix-halo-guide/blob/5d4f24a67ec79c217eafabb8e1b9b3ca70ca17b4/MOE_CONCURRENCY.md) changed across builds. Matrix columns and client count are different measurements. |
| Long runs slow down | Compare [ADLX clocks and power](GPU-MONITORING.md) with display and power-state transitions. | [Display-off throttling](https://github.com/ihanesman/strix-halo-windows-llm-bench#display-off-throttle) was observed on one Windows machine. Verify it before changing a power policy. |
| A repeated answer changes after another session | Try the same fixed prompt from fresh state, after unrelated work and after restoring the prefix. Check exact outputs and numerical tolerances. | [A reported attention rounding issue](https://github.com/ggml-org/llama.cpp/issues/34760) is a reason to test history dependence. It cannot diagnose a particular wrong answer by itself. |

Search [Radeon 8060S](https://github.com/topics/radeon-8060s), [gfx1151](https://github.com/topics/gfx1151), [Strix Halo](https://github.com/topics/strix-halo), [Ryzen AI Max](https://github.com/topics/ryzen-ai-max) and the [community directory](https://github.com/jwmoss/awesome-strix-halo) for new cases. Check the upstream commit and the exact flag in the source. In particular, `GGML_VK_DENSITY_GATE` and `GGML_VK_MMV_MAX_COLS` are absent from the four-patch tree. Setting them there cannot reproduce the fork experiments.
