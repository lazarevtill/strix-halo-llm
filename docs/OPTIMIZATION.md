---
layout: guide
order: 7
section: Tune
title: "Tune Vulkan memory and MoE kernels"
description: "Separate allocator limits, physical memory pressure and expert dispatch before changing the engine."
keywords: "gfx1151 RDNA 3.5 MoE GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM MMID_ROWS SET_ROWS q5_1 flash attention ubatch VK_ERROR_OUT_OF_DEVICE_MEMORY"
---

# Tune Vulkan memory and MoE kernels

Start with a known-good single request and the [monitoring checklist](GPU-MONITORING.md). Record the engine revision, driver, device and launch arguments privately. Keep a rollback directory. A backend change, a cache change and a new workload need separate comparisons.

## Diagnose the first failure

| First symptom | Check | One change to test |
| --- | --- | --- |
| Device missing or layers stay on CPU | `--list-devices`, backend DLLs and actual layer placement | Select the correct Vulkan build and adapter |
| One large allocation fails | Device buffer limit and largest KV or index tensor | Lower context or try a supported smaller cache type |
| Prefill fails while decode works | Scratch buffers and attention mask growth | Reduce `-ub` from 512 to 256 while holding `-b` fixed |
| `SET_ROWS` fails | Operation, tensor shape, cache type and backend revision | Reproduce at a smaller depth with a higher-precision cache |
| Latency spikes after several turns | Working set, committed memory, available RAM and page-ins | Compare fewer checkpoints or a smaller host prompt cache |
| High adapter use with slow answers | Prompt depth, memory traffic, queued work and token progress | Compare identical workloads using one changed kernel path |

On unified memory, the GPU shares physical RAM with the CPU. Adding Windows shared GPU memory to installed RAM double-counts capacity. A free-memory display cannot guarantee a single buffer fits. Keep room for the OS, graphics, page tables and temporary compute buffers.

## Choose an allocation strategy

1. Compare flash attention with an otherwise identical supported control. Quantized value caches may require flash attention. Keep cache types compatible when comparing.
2. Change `-ctk` and `-ctv` together only when deliberately testing the pair. Check [retrieval and cache reuse](CACHE.md) after each change.
3. On a build that implements `GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM`, compare it set to `1` with the variable absent. Limit the change to an isolated process. Check actual memory selection, paging and throughput. Unknown environment variables can silently do nothing.
4. Try memory priority or host fallback only as separate controlled trials. Compare load time, first reply and sustained decode. A successful allocation with heavy paging can make the service unusable.

## Experimental expert-row dispatch

A mixture-of-experts (MoE) layer routes activation rows to different experts. Estimate average rows per expert as **tokens × experts selected per token ÷ total experts**. A kernel that rereads weights for small tiles can help sparse work and lose on dense batches.

The experimental Vulkan path groups rows per expert and uses tiles of 16 activation rows. It selects eligible AMD unified-memory devices and checks format and density. The following switches apply only to builds implementing that dispatcher.

| Comparison | Set in one isolated process | Verify |
| --- | --- | --- |
| Automatic | Leave both switches absent | Inspect actual dispatch at small and large batches |
| Existing kernel | `GGML_VK_DISABLE_MMID_ROWS=1` | Same input, sampler, backend and depth |
| Force candidate for diagnosis | `GGML_VK_FORCE_MMID_ROWS=1` | Supported types, tail rows and output agreement |

These switches test for presence. Remove the variable to disable the override. A value of `0` can still enable it. Keep the two switches mutually exclusive.

Before accepting a kernel change, compare backend results against a reference at partial tiles, empty experts, repeated IDs and dispatch thresholds. Test both prompt ingestion and generation. Keep profiler capture separate from uninstrumented timing. See [decision records](RESULTS.md) and [benchmark protocol](BENCHMARKS.md).
