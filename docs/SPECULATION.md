---
layout: guide
order: 8
section: Tune
platform: Shared method
title: "Test speculative decoding and MTP"
description: "Compare proposals with ordinary decoding under both single-user and concurrent load."
keywords: "draft-mtp MTP multi-token prediction draft model draft-simple ngram-mod --spec-type --spec-draft-n-max DFlash EAGLE LLAMA_HALO_MTP_SLOTS"
---

# Test speculative decoding and MTP

Speculation proposes several tokens and verifies them together. The speed benefit depends on accepted work, verification cost, cache updates and how other requests use the same device. Treat it as a separate experiment after validating ordinary decoding.

## Build a controlled comparison

Check the installed `llama-server --help` and the [upstream speculative decoding guide](https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md). Flags and required artifacts change across revisions. Confirm the startup log activates the intended path.

| Trial | Argument fragment | Prerequisite |
| --- | --- | --- |
| Control | `--spec-type none` | Identical cache, sampler, depth and output budget |
| Repeated source text | `--spec-type ngram-mod` | The installed build lists this method |
| Multi-token prediction | `--spec-type draft-mtp --spec-draft-n-max 2` | Compatible prediction tensors and backend support |
| Longer MTP proposal | `--spec-type draft-mtp --spec-draft-n-max 4` | The shorter run passed correctness checks |
| Separate draft | `--spec-type draft-simple --spec-draft-model PRIVATE_FILE` | Compatible draft, vocabulary and enough memory for both caches |

For EAGLE or DFlash variants, verify the exact draft format, target pairing and supported backend. A method appearing in help does not establish compatibility. Never mix new draft artifacts and a cache precision change in the same comparison.

## Measure completed work

1. Start [vendor and host telemetry](GPU-MONITORING.md). Fix the engine revision and the test data. Use a deterministic correctness probe before measuring.
2. Compare copy-heavy edits, unfamiliar code and tool calls. Include a prompt that gives the draft little predictable text.
3. Run one stream, two concurrent streams, then four. Include an arrival during generation. Keep the prompts and token budgets identical.
4. Record proposed, accepted and generated tokens separately. Divide accepted by proposed only when proposals exist. Include verification time, memory, pauses and timeouts.
5. Judge the whole task. A faster short decode can still lose when several clients verify drafts at once. Return to `--spec-type none` if correctness or loaded responsiveness suffers.

## Experimental load-aware MTP

In the [Halo Fair build](BUILD.md), `LLAMA_HALO_MTP_SLOTS` controls when **new** drafts may start. It accepts limits from one to four in the experimental implementation. It does not change the number of request slots.

With a limit of one, suppress new proposals when a second slot becomes active. Drain pending verification and replay. Keep draft state synchronized with accepted target tokens. Resume proposals after the active count drops. Pausing all state updates can corrupt continuation.

Test the transitions **one → two → one** and **two → four → two**. Verify pending outputs, cache continuity, cancellation and the first resumed proposal. Keep this experiment separate from the [mixed-batch cap](SCHEDULING.md).

## Verify which optimizations can run together

On this build, a paused MTP session still has a speculative context. The [mixed-batch cap](SCHEDULING.md#experimental-mixed-batch-cap) checks for the absence of that context. Pausing new proposals therefore leaves the cap inactive. Use a separate run with `--spec-type none` to test the cap.

Read the startup line for `prompt sharing between slots`. The server checks both target and draft memory when a draft context exists. A bounded rollback mode can rule out cross-slot copies even when ordinary within-slot reuse works. Confirm a copy event on a shared prefix and a correct follow-up on each branch. See [cache diagnostics](CACHE.md) and the [scheduler patch](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/02-fair.patch).
