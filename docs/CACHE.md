---
layout: guide
order: 5
section: Serve
title: "Reuse the prompt cache across coding turns"
description: "Keep stable prefixes intact, check token reuse and separate KV memory from host snapshots."
keywords: "cache_prompt prefix hit miss cached_tokens cache_n checkpoints --cache-ram --no-cache-idle-slots q5_1 q8_0 kv prompt caching"
---

# Reuse the prompt cache across coding turns

The best cache test is a second coding turn that still answers correctly. An identical replay is a useful control. A tool result appended to existing history tells you more about everyday use.

## Run a three-turn comparison

1. Send a stable system instruction, a fixed tool list and a disposable source file. Ask for the name of a function. Save the formatted input size, newly processed tokens and time to first output.
2. Repeat the exact request on the same worker. If supported, use `cache_prompt: true` in the request body. Compare the server's `timings.cache_n` or the gateway's `usage.prompt_tokens_details.cached_tokens`. Record a missing field as unknown.
3. Append the previous assistant message, the real tool result and a follow-up about the same function. Check the answer and newly processed tokens.
4. Repeat with a new timestamp inserted near the beginning. A large drop in reuse points to prefix instability. Remove the timestamp and repeat the control.

For performance measurements, collect [telemetry](GPU-MONITORING.md) for all phases. A first request can already hit a warm prefix. Record cache state instead of assuming it.

## Preserve the prefix

| Symptom | Change | Check |
| --- | --- | --- |
| Every request reprocesses the repository | Put stable instructions and tool definitions first. Append volatile context last. | Compare serialized prefixes privately |
| Follow-ups miss only through the gateway | Keep the same worker and inspect whether the gateway forwards extra fields | Compare direct and gateway usage counters |
| Reuse drops after a tool call | Preserve tool order, IDs and message roles. Keep formatting deterministic. | Check which turn first diverges |
| Reuse disappears after competing work | Test two sessions with distinct markers and no slot pinning | Check evictions, routing and checkpoint restoration |

For Bifrost installations that require explicit passthrough, the tested provider used the header `x-bf-passthrough-extra-params: true`. Confirm gateway policy first. In OpenCode v1, model options carry extra settings. In v2, the model body carries them. Only forward fields supported by the intended route.

## Diagnose a cache-reuse flag that appears to do nothing

Ordinary prefix reuse and `--cache-reuse N` exercise different paths. The flag sets a minimum chunk length for attempting KV shifting. It depends on prompt caching and support for shifting in the active context.

First repeat an identical prompt. Then insert a small edit before a large unchanged block and repeat with the same worker. Compare the number of newly evaluated tokens with the flag absent and with a threshold smaller than that unchanged block. Inspect the server log for an unsupported shift or a disabled cache. A hit on the identical prompt alone cannot show that chunk shifting worked.

If the backend cannot shift this state, restore the control. Keep stable prefixes and append changes as later turns. See the [upstream cache options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md).

## Separate the memory costs

- **Active KV cache** holds token state. Changing `-ctk` and `-ctv` changes its precision. Compare `q8_0` with `q5_1` against an unquantized control on a compatible build. Check retrieval at depth and tool correctness.
- **Context checkpoints** help resume a partially matching history. Try `--ctx-checkpoints 4` under host pressure. Fewer checkpoints can increase recomputation.
- **Host prompt cache** can retain saved state outside active slots. The pair `--cache-ram 0 --no-cache-idle-slots` removes this extra budget on supported builds. Recheck warm reuse, eviction and available RAM.

A cached token still occupies part of the request window. Clients must keep their own history. Restore the previous settings if saved memory costs more time on the follow-up than it saves.

See [slot sizing](MULTI-USER.md), [client setup](CLIENTS.md) and the [upstream server options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md).
