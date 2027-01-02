---
layout: guide
order: 7
section: Tune
platform: Windows · Vulkan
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

## Check an unexpected out-of-memory result

Record an idle baseline before loading the engine. Compare **TotalCommitted**, **DedicatedUsage**, **SharedUsage**, available host RAM and page-ins at load, after prefill and during generation. Retain the per-process rows and the adapter total. These are overlapping views of memory. Never add them together as free capacity.

If a second attempt fails after a previous process exited, inspect the process list and wait for counters to settle. Check for other workloads and a stale child process by PID and creation time. Do not terminate another user's work. Repeat only after you can explain the difference in baseline. One failed allocation cannot establish the physical limit of the machine.

## Isolate an engine upgrade

Keep old and new binaries in separate directories. Save the version banner and help from each. Compare actual allocations and effective flags after loading. Automatic fitting can change unspecified settings. On builds with `--load-mode`, test `--load-mode none` separately from the default. Compare startup time, residency and page-ins after idle time as well as generation speed.

Treat these Vulkan switches as developer diagnostics. Verify each spelling and effect in the exact backend source or startup logs. An accepted environment variable in the shell proves nothing about dispatch.

| Diagnostic | Use it to examine | What to compare |
| --- | --- | --- |
| `GGML_VK_MEMORY_LOGGER` | Allocation order and buffer sizes | First failing allocation. Disable diagnostic output for timings. |
| `GGML_VK_ENABLE_MEMORY_PRIORITY` | Residency under competing GPU work | Paging and pause duration at a fixed depth |
| `GGML_VK_ALLOW_SYSMEM_FALLBACK` | Whether allocation falls back to system memory | First-token delay, host pressure and sustained decode |
| `GGML_VK_DISABLE_COOPMAT` | A suspected cooperative matrix regression | Output agreement and elapsed time on identical shapes |

Keep the launch environment private and scoped to one process. Remove an override when returning to the control. See the [upstream build and server options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md).

## Experimental expert-row dispatch

A mixture-of-experts (MoE) layer routes activation rows to different experts. Estimate average rows per expert as **tokens × experts selected per token ÷ total experts**. A kernel that rereads weights for small tiles can help sparse work and lose on dense batches.

The [Halo Fair Vulkan implementation](BUILD.md) groups rows per expert and uses tiles of 16 activation rows. It selects eligible AMD unified-memory devices and checks format and density. The following switches apply only to builds implementing that dispatcher.

| Comparison | Set in one isolated process | Verify |
| --- | --- | --- |
| Automatic | Leave both switches absent | Inspect actual dispatch at small and large batches |
| Existing kernel | `GGML_VK_DISABLE_MMID_ROWS=1` | Same input, sampler, backend and depth |
| Force candidate for diagnosis | `GGML_VK_FORCE_MMID_ROWS=1` | Supported types, tail rows and output agreement |

These switches test for presence. Remove the variable to disable the override. A value of `0` can still enable it. Keep the two switches mutually exclusive.

The [release dispatcher](https://github.com/lazarevtill/strix-halo-llm/blob/v13733.4.1/scripts/windows/halo-fair/01-base.patch) checks for AMD RDNA3-class unified memory. It requires an eligible quantized input path, F32 output, a reduction dimension divisible by 256 and compatible buffer and dispatch limits. Automatic selection applies these additional ceilings.

| Weight format | Maximum average rows per expert |
| --- | ---: |
| Q4_K | 128 |
| Q5_K | 64 |
| Q6_K | 32 |

Look for `ggml_vulkan: using row-per-lane MUL_MAT_ID` in the process log. It reports the first use only. A single line cannot confirm that every operation took that path. See the [measured comparison and reproduction steps](RESULTS.md#vulkan-kernel-comparison).

Before accepting a kernel change, compare backend results against a reference at partial tiles, empty experts, repeated IDs and dispatch thresholds. Test both prompt ingestion and generation. Keep profiler capture separate from uninstrumented timing. See [decision records](RESULTS.md) and [benchmark protocol](BENCHMARKS.md).
