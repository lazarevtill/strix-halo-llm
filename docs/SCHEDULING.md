---
layout: guide
order: 6
section: Serve
platform: Shared method
title: "Keep streams moving during large prefills"
description: "Test simultaneous and staggered arrivals, then bound the amount of prompt work between tokens."
keywords: "scheduler continuous batching -cb n_prompt_tokens_processed next_token n_decoded staggered TTFT latency starvation mixed batch LLAMA_HALO_MIXED_BATCH LLAMA_HALO_DECODE_STEPS LLAMA_HALO_ROTATE_PREFILL LLAMA_HALO_SHORT_BURST LLAMA_HALO_SHORT_HOLD LLAMA_HALO_DECODE_BACKLOG LLAMA_HALO_MULTI_STEPS concurrent prefills subagents"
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

## Test a helper that joins during prefill

Reverse the arrival order. Start a cold repository request and wait until two consecutive slot polls show its processed prompt count increasing. Submit a shorter task to another slot. Repeat with three helpers and swap the long request's slot. Keep the rendered inputs, output budgets and point of admission fixed.

| Symptom | Inspect | What the measurement tells you |
| --- | --- | --- |
| Two slots are busy but the helper has no processed input | Compare `n_prompt_tokens_processed` with the count already scheduled in `n_prompt_tokens`. | The helper may be waiting for its first batch. More decode turns cannot help a request that has yet to start. |
| The helper has a token but the UI stays blank | Record first generated token, first nonblank text and the first complete tool call separately. | Reasoning, empty stream frames and tool arguments can arrive before readable text. |
| Text arrives in bursts | Sample cumulative decoded tokens and gaps between visible fragments. Count complete results at fixed wall times. | A fast finish after prefill can hide a long stall in the middle. |
| Several short requests end at similar ages | Match the client deadline, cancellation event, slot release and final completion record. | Similar timing alone cannot establish a retry or its cause. |

The pinned server can return `next_token` as a single-element list. Read `n_decoded` from that entry. Treat an empty or ambiguous reading as unknown. Match both slot and task IDs before subtracting counters. Never merge successive tasks on a recycled slot.

Measure the last time the long prompt was **confirmed incomplete**. Count useful helper output by that time, then compare the elapsed time to the same output milestone in every run. A slower prefill can create more time for helpers. Report the long request's own completion time and the last response in the group. Correctness checks should catch missing work, wrong tool arguments and mixed-up replies.

Use the same checks for an interrupted stream. Preserve its last observed position and mark later milestones unknown. Time to cancellation is separate from time to a successful answer.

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

## When a helper gets the first row but still waits

The output of a short request may wait for the entire batch. In this [CPU scheduler test](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/scheduler), a 1,300-token helper reaches four input boundaries. The long request can fill every unused row. The optional hold rule leaves that space open while the short request has priority.

![The helper uses 1,024, 16, 256 and 4 rows across four batches. Ordinary backfill makes every batch 1,024 rows.](assets/charts/helper-batches.svg)

The long request gets 2,796 fewer rows during these four batches. It still needs to process them later. This example measures scheduling decisions only. It cannot predict seconds saved. Try the same arrival order with and without the hold and compare **time to first visible text**, time to a fixed output count and completion of the long task.

### Build and test the optional scheduler

Use a **fresh** copy of the [Windows build folder](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair). Run `build.cmd serve prepare` to verify the source and `build.cmd serve` to compile. The archive and earlier source builds lack these extra controls.

| Control | What it changes | How to compare |
| --- | --- | --- |
| `LLAMA_HALO_ROTATE_PREFILL=1` | Change which eligible input gets the first position on the next batch. | Swap the two slot numbers and repeat with three helpers. |
| `LLAMA_HALO_SHORT_BURST=7` | Let a small input go first for up to seven priority starts when another input exceeds the budget. Requires rotation. | Keep rotation on and compare zero with seven. Count batch starts separately from completed requests. |
| `LLAMA_HALO_SHORT_HOLD=1` | Skip backfill from an already running large input after a priority start. Other small inputs can still fit. | Enable a positive burst first. Check the tail of the long request for regressions. |
| `LLAMA_HALO_DECODE_BACKLOG=4096` | Limit extra decode turns to one continuing prompt with at least 4,096 tokens left and a matching decoder. | Use a positive mixed cap and step count. Add a second large prompt and check the new gaps. |

With a positive step count, a zero backlog removes the restriction on extra turns. To disable extra turns, set both the step count and backlog to zero. The scheduler bypasses these priority rules for incompatible work such as speculative decoding, media inputs and active prefix dependencies. Always check the startup messages for the selected settings.

### When two long inputs compete with a helper

With two prompts still loading, the single-prompt rule above stops granting extra decode turns. If a helper has already started answering, watch how many tokens arrive during the next few seconds. A quick first word can hide a long pause.

The [optional multi-prompt patch](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/scheduler/multi) adds `LLAMA_HALO_MULTI_STEPS` to a separate build. From a fresh Windows build folder, run `build.cmd multi prepare` to verify the source and `build.cmd multi` to compile. The scheduler test runs 823 checks. The extra turn allowance defaults to zero. A qualifying mixed batch must advance a prompt first. The scheduler then lets compatible decoders run for a bounded number of turns. A changed task, cancellation, short tail or shared prefix dependency cancels the allowance.

1. Use three or four slots. Start two independent long inputs. Submit one or two short tasks after both long inputs show progress.
2. Keep the mixed cap, rotation, single-prompt allowance and backlog fixed. Compare zero, two and four multi-prompt turns on the same binary, then reverse the order.
3. Check all answers. Record time to visible text, time until **both** helpers reach the same output count and time to the last long answer. Repeat with the slot order reversed and a cancellation. Reject settings that starve a long input or break your completion budget.
4. Include a lone request on the original build and on the new build with the setting at zero. Match the slot, warmup, fresh input count, cached prefix and output length. Compare steady decode separately from prompt loading. This catches build regressions even when helpers finish sooner.

The source checks exercise decisions and invalid settings without a GPU. Use [monitored runs](GPU-MONITORING.md) for elapsed time. Leave speculation off for this experiment.

## Compare the same binary with the cap off and on

1. Extract the [same release](BUILD.md) into two fresh folders. Keep one copy unchanged. In the other copy, set `LLAMA_HALO_MIXED_BATCH` to the string `"0"` in `parallel.json`. Keep `LLAMA_HALO_DECODE_STEPS` at `"0"` in both. The launcher reads the file and overrides those shell variables.
2. Use `-Preview` in each folder. Check that only the cap differs. Keep the input, slot count, context, cache state, sampling and output budget fixed. Leave speculation off.
3. Run one copy at a time on an isolated port. Confirm the enabled run logs `mixed batch cap = 512, extra decode steps = 0`. A zero cap skips that message. Repeat the [staggered test](#reproduce-the-pause) in both orders, first with two clients and then with four.
4. Decide how long the new client can wait before testing. Keep the cap if it consistently shortens the longest pause, the new client stays within budget and both tasks still pass. Check total completion time as well.

This isolates the scheduler. Both copies retain the Vulkan changes. To compare against stock llama.cpp, repeat with the [unpatched revision](https://github.com/ggml-org/llama.cpp/tree/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c) and match the effective settings.

**Acceptance test.** Confirm the startup log acknowledges the change. Test an arriving short prompt, a long prompt, cancellation and continued generation after a slot becomes free. Check that each request advances and receives only its own answer. Use the [benchmark definitions](BENCHMARKS.md) to compare results.
