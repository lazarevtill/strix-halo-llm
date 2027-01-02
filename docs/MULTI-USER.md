---
layout: guide
order: 4
section: Serve
platform: Shared method
title: "Size the KV cache for concurrent requests"
description: "Calculate a per-request window and verify what two or four clients can actually use."
keywords: "parallel concurrency subagents context slots 1m -np -c -kvu --kv-unified-per-slot --parallel 128k /props /slots"
---

# Size the KV cache for concurrent requests

A slot is the server state for an active request. One editor can use several slots when it starts subagents. A queue can also return four successful responses while serving them one at a time.

## Size the pool before setting a client limit

For simultaneous independent requests of equal maximum size, budget **slots × window** cache positions. The input allowance is **window − output reserve**. Count system instructions, chat formatting, reasoning, tools and earlier turns. Cached input still counts.

| Active slots | Window each | Total positions | Reserved output each | Remaining input each |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 8,192 | 8,192 | 2,048 | 6,144 |
| 2 | 32,768 | 65,536 | 8,192 | 24,576 |
| 4 | 131,072 | 524,288 | 32,768 | 98,304 |
| 2 | 1,048,576 | 2,097,152 | 32,768 | 1,015,808 |
| 4 | 1,048,576 | 4,194,304 | 32,768 | 1,015,808 |

These are capacity targets. Actual memory depends on architecture, cache precision, alignment, temporary buffers and other work. A larger allocation cannot extend the supported training window. Use the [interactive calculator](https://strix.lazarev.cloud/#planner) to try another combination.

## Try two clients first

Keep the private file, executable and loopback settings from [installation](INSTALL.md). Replace the allocation flags for an isolated run. Only use unified mode when the installed help lists both `-kvu` and `--kv-unified-per-slot`.

```text
-c 65536 -np 2 -kvu --kv-unified-per-slot 32768 -b 1024 -ub 256 -fa on
```

For a build with fixed partitions, try `-c 65536 -np 2 --no-kv-unified` when supported. Check the resulting slot size. A unified cache allocates positions dynamically. Setting only a per-slot ceiling can leave too little total space for all clients to reach it together.

## Scale to four long windows

This is the high-capacity **allocation recipe**. Verify every option, context support and memory demand first. Increase depth in stages. The cache types must work with this backend and flash attention.

```text
-c 4194304 -np 4 -kvu --kv-unified-per-slot 1048576
-b 1024 -ub 256 -fa on -ctk q5_1 -ctv q5_1
--ctx-checkpoints 4 --cache-ram 0 --no-cache-idle-slots --spec-type none
```

The lines form one argument list. Use a higher-precision [cache control](CACHE.md) for comparison. The logical batch bounds scheduling work. The smaller physical microbatch limits temporary allocations. Fewer checkpoints and no separate RAM prompt cache reduce extra host demand. Verify prefix reuse after each change.

## Verify both layers

```powershell
$base = 'http://127.0.0.1:8080'
$props = Invoke-RestMethod "$base/props"
$props.total_slots
$props.default_generation_settings.n_ctx
$slots = Invoke-RestMethod "$base/slots"
$slots | Select-Object id, n_ctx, is_processing
(Invoke-RestMethod "$base/v1/models").data[0].meta.n_ctx
```

1. Inspect the **startup log** for the actual main KV allocation and any auxiliary cache. [Convert the allocations to bytes per position](CACHE.md#size-the-kv-payload-from-the-startup-log) before changing precision. For the last row above, look for 4,194,304 positions. Check the later per-slot cap separately.
2. Check the direct **slot count and size**. Expect four slots at 1,048,576 each for the last row. Some versions omit metadata. A missing field stays unknown.
3. Check the **client**. Use the per-request value. A proxy can omit or rewrite limits. Keep the output reserve inside the window.
4. Test two sessions, then four, with distinct markers near the start, middle and end. Check each response against its own expected values. Record actual token counts, overlap and truncation.

Four matching slot records alone do not demonstrate full-window recall. The short concurrent checks and a separate long-context check answer different questions. **Four simultaneous full-window recall runs remain unverified.**

## Protect independent sessions

Give each user separate durable history and authorization. Clients resend the turns they need. Slots and cached tokens can be evicted. Never use a slot number as an account boundary. If another user joins mid-stream, follow the [staggered arrival test](SCHEDULING.md).
