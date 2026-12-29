---
layout: guide
order: 6
section: Serve
title: "Keep streams moving during large prefills"
description: "Test simultaneous and staggered arrivals, then bound the amount of prompt work between tokens."
keywords: "scheduler continuous batching -cb staggered TTFT latency starvation mixed batch LLAMA_HALO_MIXED_BATCH LLAMA_HALO_DECODE_STEPS subagents"
---

# Keep streams moving during large prefills

A coding agent is streaming a patch. A second agent sends a large repository prompt. Total throughput can look good while the first agent waits several seconds for its next token. Measure both sides of the handoff.

## Reproduce the pause

1. Enable [monitoring](GPU-MONITORING.md). Prepare two independent files and a different expected marker for each client.
2. Request a long explanation from A. Record token arrival timestamps, including reasoning and tool events separately.
3. After A starts decoding, send a much larger input from B. Keep the arrival offset consistent. Check the longest gap in A and time to first output for B.
4. Repeat with simultaneous arrivals. Then repeat with four clients. Compare cold runs separately from repeated prefixes.
5. Discard an affected timing comparison if unrelated traffic entered the test. Retain the raw run and record the reason.

A group has a common decode interval only when the latest first token arrives before the earliest last token. Four outstanding HTTP connections can include queued requests.

## Standard llama.cpp controls

Check `--cont-batching` and the slot count. With a fixed prompt and active users, compare `-b 1024 -ub 256` against `-b 512 -ub 256`. Then vary only `-ub`. The logical batch limits scheduled tokens. The physical microbatch affects temporary work and memory. Reducing either can slow pure prompt processing.

Measure A's maximum pause, B's first visible answer, the last completion time and correctness. Restore the original setting if the change just moves waiting time to the incoming client.

## Experimental mixed-batch cap

The [Halo Fair build](BUILD.md) includes this modified scheduler. The stock server does not gain the behavior from an environment variable alone. The following describes the algorithm for implementers.

| State | Decision |
| --- | --- |
| No generation tokens scheduled | Keep the normal prompt batch |
| Ordinary text completion already decoding | Count tokens already scheduled. Cap total mixed work while allowing prompt progress. |
| Speculation, media input, preemption or continuous batching disabled | Leave the normal path intact and clear the extra wait |
| Mixed batch admitted prompt tokens | Optionally run a bounded number of decode-only steps before admitting more |

```text
started = tokens already in the decode batch
prompt_end = min(logical_batch, max(started + 1, mixed_cap))
remaining_prompt_work = max(0, prompt_end - started)
```

Apply the same upper bound when selecting another prompt and when adding its tokens. Leave context sizing and checkpoint offsets unchanged. Reset the wait when the mixed condition ends.

The **release profile** uses `LLAMA_HALO_MIXED_BATCH=512` with `-b 1024 -ub 256` and `LLAMA_HALO_DECODE_STEPS=0`. With two scheduled generation tokens, at most 510 prompt tokens join that mixed batch. Pure prefill can still use 1,024. The [scheduler patch](https://github.com/lazarevtill/strix-halo-llm/blob/v13733.4.1/scripts/windows/halo-fair/02-fair.patch) implements this rule.

## Compare the same binary with the cap off and on

1. Extract the [same release](BUILD.md) into two fresh folders. Keep one copy unchanged. In the other copy, set `LLAMA_HALO_MIXED_BATCH` to the string `"0"` in `parallel.json`. Keep `LLAMA_HALO_DECODE_STEPS` at `"0"` in both. The launcher reads the file and overrides those shell variables.
2. Use `-Preview` in each folder. Check that only the cap differs. Keep the input, slot count, context, cache state, sampling and output budget fixed. Leave speculation off.
3. Run one copy at a time on an isolated port. Confirm the enabled run logs `mixed batch cap = 512, extra decode steps = 0`. A zero cap skips that message. Repeat the [staggered test](#reproduce-the-pause) in both orders, first with two clients and then with four.
4. Decide how long the new client can wait before testing. Keep the cap if it consistently shortens the longest pause, the new client stays within budget and both tasks still pass. Check total completion time as well.

This isolates the scheduler. Both copies retain the Vulkan changes. To compare against stock llama.cpp, repeat with the [unpatched revision](https://github.com/ggml-org/llama.cpp/tree/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c) and match the effective settings.

**Acceptance test.** Confirm the startup log acknowledges the change. Test an arriving short prompt, a long prompt, cancellation and continued generation after a slot becomes free. Check that each request advances and receives only its own answer. Use the [benchmark definitions](BENCHMARKS.md) to compare results.
