---
layout: guide
order: 19
section: Reference
platform: Windows · Vulkan
title: "Download or build Halo Fair"
description: "Compare Halo Fair with stock llama.cpp for concurrent coding and sparse MoE prompts. Check the trade-offs before installing."
keywords: "why Halo Fair vs stock llama.cpp benchmark latency throughput download Windows x64 AVX-512 13733.4.1 kernel Vulkan build CMake launcher release server patch source ggml-vulkan.dll experimental overlay 03-prefix.patch 04-vulkan.patch prefix sharing donor slot GGML_VK_ROWS_PAIR_MIN GGML_VK_ROWS_DIRECT"
---

# Download or build Halo Fair

- [Download the Windows Vulkan ZIP](https://github.com/lazarevtill/strix-halo-llm/releases/download/v13733.4.1/halo-fair-13733.4.1-win64-vulkan.zip)
- [Release and checksums](https://github.com/lazarevtill/strix-halo-llm/releases/tag/v13733.4.1)
- [Browse the patches](https://github.com/lazarevtill/strix-halo-llm/tree/v13733.4.1/scripts/windows/halo-fair)

## Why use Halo Fair

**Try it when one coding agent stops streaming as another sends a large file.** Halo Fair limits how much of the new prompt can join a batch that already contains output tokens. When nobody is generating, it can still process the prompt in larger batches.

| Your workload | What changes | How to decide |
| --- | --- | --- |
| Two to four agents with staggered prompts | The scheduler gives active streams more frequent chances to advance. The newcomer may wait longer for its first token. | [Compare pauses and first-token delay](SCHEDULING.md#compare-the-same-binary-with-the-cap-off-and-on) |
| Sparse mixture-of-experts (MoE) prompt processing | Smaller tiles reduce wasted work. At 4 to 16 rows per expert, one synthetic Radeon 8060S comparison showed **33% to 43% less time per operation** with the row kernel enabled. | [Check all five cases](RESULTS.md#vulkan-kernel-comparison) and time your own prompt |
| One chat, dense layers or a context-size problem | A single stream has no competing prompt. Dense layers skip the expert kernel. A larger context still costs memory. | Start with [stock llama.cpp](INSTALL.md) and [size the cache](MULTI-USER.md) |

**What the scheduler buys.** Suppose two agents each have one output token scheduled and a third submits a long text prompt. These are limits calculated from the scheduling rule, in tokens per logical batch.

| Scheduling choice | Prompt alone | Prompt alongside two output tokens |
| --- | ---: | ---: |
| Stock with `-b 1024` | 1,024 | 1,022 |
| Stock with `-b 512` | 512 | 510 |
| **Halo Fair with `-b 1024` and cap 512** | **1,024** | **510** |

The last row preserves the larger prompt-only batch while cutting mixed work. Halving a batch does not guarantee half the wait. The cap requires continuous batching and ordinary text requests. Speculation, media and preemption bypass it. See [what the earlier scheduling trials found](RESULTS.md#staggered-coding-requests).

The stock comparison uses [the unmodified revision for this release](https://github.com/ggml-org/llama.cpp/tree/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c). The slot count and 1M context setting describe capacity. Measure speed and answer quality separately.

## Before installing

Use the **Windows x64** download on an AVX-512 capable CPU with a Vulkan driver and the current Microsoft Visual C++ x64 runtime. Use a local build for a different CPU. The application is unsigned. Supply compatible weights privately.

## Verify the download

Save the ZIP in Downloads. Run these commands in Windows PowerShell 5.1. A checksum mismatch stops extraction. A matching checksum confirms the bytes match the release manifest.

```powershell
$zip = Join-Path $HOME 'Downloads\halo-fair-13733.4.1-win64-vulkan.zip'
$url = 'https://raw.githubusercontent.com/lazarevtill/strix-halo-llm/v13733.4.1/scripts/windows/halo-fair/SHA256SUMS'
$expected = ((Invoke-RestMethod $url).Trim() -split '\s+')[0]
if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $expected) { throw 'ZIP checksum mismatch' }
$dir = Join-Path $HOME 'halo-fair-13733.4.1'
if (Test-Path -LiteralPath $dir) { throw 'Choose a fresh directory' }
Expand-Archive -LiteralPath $zip -DestinationPath $dir
Set-Location -LiteralPath $dir
.\bin\llama-server.exe --version
```

Expect build `13733` and label `fa786e7e-halo-uma`. Keep every DLL with its matching executable. The shaders are embedded in `ggml-vulkan.dll`. The ZIP includes the server, `llama-bench`, `test-backend-ops`, the launch profile, the launcher and license files.

## Start one local session

```powershell
$file = Read-Host 'Local weight file'
.\run.ps1 -Model $file -Slots 1 -Context 8192 -Preview
.\run.ps1 -Model $file -Slots 1 -Context 8192
```

Preview reads the profile without loading weights. The live command runs in the foreground on `127.0.0.1:8080`. Choose another free `-Port` if necessary. Check the startup log, then try [a first request](INSTALL.md#3-send-a-first-request) from another terminal. This loopback listener has no built-in access control. Use an authenticated gateway for remote clients.

## Give each client a window

After draining your own trial, press Ctrl+C in its terminal. Choose a single launch command for the next test.

| Target | Arguments after `.\run.ps1 -Model $file` | Total KV positions |
| --- | --- | ---: |
| Two coding agents | `-Slots 2 -Context 65536` | 131,072 |
| Four medium sessions | `-Slots 4 -Context 131072` | 524,288 |
| Four full windows | `-Slots 4 -Context 1048576` | 4,194,304 |

The last row is the launcher's default. It requires compatible context support and enough physical memory. Check both [cache allocation and slot limits](MULTI-USER.md#verify-both-layers). The budget includes tool results and replies. Four concurrent full-window recall runs remain unverified.

## Identify the custom behavior

| Component | What to look for |
| --- | --- |
| [Vulkan kernels](OPTIMIZATION.md#experimental-expert-row-dispatch) | The dispatcher checks device, type and tensor shape before selecting the expert-row path. The build also includes fused operations and backend test cases. |
| [Mixed scheduling](SCHEDULING.md#experimental-mixed-batch-cap) | Startup reports a mixed cap of 512 and zero extra decode steps. Pure prefill can use the 1,024-token logical batch. |
| [Prompt reuse](CACHE.md) | Four checkpoints, quantized key and value caches, and no separate host prompt cache. Measure an appended turn as well as a replay. |
| [MTP gate](SPECULATION.md#experimental-load-aware-mtp) | The code can suspend new drafts above a chosen active-slot count. The supplied profile keeps speculative decoding off. |

## Rebuild from pinned source

Install Git, Visual Studio 2022 Build Tools with the C++ workload, CMake, Ninja and the Vulkan SDK. Use an x64 developer prompt for other Visual Studio locations. Start from a short writable directory, such as `D:\src`. Allow access to the upstream source, shader build dependencies and UI assets.

```powershell
git clone --depth 1 https://github.com/lazarevtill/strix-halo-llm.git
Set-Location .\strix-halo-llm\scripts\windows\halo-fair
.\build.cmd
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
.\build\bin\llama-server.exe --version
.\build\bin\test-backend-ops.exe --list-ops
```

Use the build helper on `main` for Windows long-path handling. It sets `core.longpaths` only inside the downloaded source checkout. The original `v13733.4.1` helper requires a short checkout path. If Git reported `Filename too long`, preserve that folder and prepare a fresh checkout before compiling.

The helper downloads the [pinned upstream revision](https://github.com/ggml-org/llama.cpp/tree/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c). It applies the kernel patch and then the scheduling patch. It checks the resulting source tree before compiling. Use `.\build.cmd prepare` to stop after that check. `GGML_NATIVE=ON` targets the build CPU. Compiler and dependency differences can change the binary hashes.

The [build directory](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair) contains the patches and packaging tool. From that directory, run `python release.py "$HOME\Downloads"` to verify the official ZIP offline. Use `python release.py --pack PATH_TO_NEW_DIRECTORY` to package a local build.

## Build the experimental overlay

Use the overlay when a short request displaces a long idle history, a slot gets stuck waiting for a prefix, or a profiler points to one of the [measured Vulkan operations](RESULTS.md#experimental-prefix-and-vulkan-results). The [source on main](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental) extends the same pinned llama.cpp revision and the two release patches. The downloadable 13733.4.1 binaries were built with patches 01 and 02 only.

### Try the release candidate

- [Download 13733.5.0-rc.1 for Windows x64](https://github.com/lazarevtill/strix-halo-llm/releases/download/v13733.5.0-rc.1/halo-fair-13733.5.0-rc.1-win64-vulkan.zip)
- [SHA-256 checksum](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/experimental/SHA256SUMS)

Extract it into a fresh directory after checking the digest. Run `.\bin\check-component.exe` there. Expect 84 tests, 523 assertions and no failures. Preview the launcher with your own weights and a free port before starting. Both archives report the same upstream build label. Identify the build by its checksum. The release candidate changes the scheduler when launched and keeps the four GPU paths opt-in.

### Compile all four patches

Use the [build prerequisites](#rebuild-from-pinned-source) above. Start in a short, writable directory with room for a second checkout. Keep the release intact for comparison.

```powershell
git clone --depth 1 https://github.com/lazarevtill/strix-halo-llm.git halo-trial
if ($LASTEXITCODE) { throw 'Clone failed' }
Set-Location .\halo-trial\scripts\windows\halo-fair
.\build.cmd experimental
if ($LASTEXITCODE) { throw 'Experimental build failed' }
```

| Patch | When it runs | How to compare |
| --- | --- | --- |
| [03-prefix.patch](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/experimental/03-prefix.patch) | The experimental server checks which slot can still supply a shared prefix. For eligible short prompts it can choose a smaller idle history to recycle. | Leave all four experimental Vulkan switches unset. Compare the same turns against the release build. |
| [04-vulkan.patch](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/experimental/04-vulkan.patch) | Four opt-in GPU paths check the RDNA 3 unified-memory device and tensor layout. Unmatched operations stay on the ordinary path. | Compare fresh processes of the same experimental build, changing one switch at a time. |

### When the scheduler preserves a long history

The idle-slot rule applies to independent text completions with automatic slot selection, exact-copy memory and no separate prompt cache. The originally chosen history must have at least 8,192 tokens and be at least four times the incoming prompt length. If the request can reuse at most 10% of its input there, the scheduler looks for a smaller idle history with enough capacity. It respects explicit slot choices and keeps stronger matches. It reserves no slot, so a busy server can still evict the long history.

### Choose a Vulkan switch

| Process environment | Candidate operation |
| --- | --- |
| `GGML_VK_ROWS_PAIR_MIN=8191` | For two lists of 512 selections each, sort the selected indices in shared memory. The threshold counts candidate pools. |
| `GGML_VK_ROWS_DIRECT=1` | Read selected Q5_1 key and value rows directly for eligible two-query attention shapes. |
| `GGML_VK_TINY_TILES=1` | Try tiled multiplication for eligible seven- or eight-column Q8_0 projections on devices with cooperative matrices. |
| `GGML_VK_SPARSE_TOPK=1` | Try radix selection for eligible `TOP_K` operations with `k=512`. Row width and count affect dispatch. |

Set these only in the test process. For diagnostics, `GGML_VK_ROWS_TRACE=1` logs the first eligible pair and direct-gather decisions. Start a fresh process after changing a switch. The [benchmark recipe](BENCHMARKS.md#check-the-experimental-overlay) covers controls and traces.

To undo GPU overrides, start a fresh process without them. To restore the original slot scheduler, return to the complete release directory and its launch settings. Allow time to refill the cache after restarting. Neither patch writes prompt data to disk.

### Build the guarded gather and CPU changes

Use this source build to test [direct scoring of compressed rows](RESULTS.md#gather-and-score-in-one-pass) or [less CPU work per cache step](RESULTS.md#cpu-work-per-cache-step). The 13733.5.0-rc.1 archive stops at patch 04. Keep it intact for comparison.

In a fresh copy of the build folder, run these commands.

```powershell
.\build.cmd gather prepare
if ($LASTEXITCODE) { throw 'Pinned source check failed' }
.\build.cmd gather
if ($LASTEXITCODE) { throw 'Build or component checks failed' }
```

The [seven-patch recipe](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental#build-the-guarded-gather-and-cpu-changes) includes the block layout guard and excludes benchmark fixtures. For a control checkout use `build.cmd experimental prepare` in a second, clean folder.

Test `GGML_VK_INDEXER_GATHER=1` and `GGML_KPOOL_COMPACT=1` in separate server processes before combining them. Both are opt-in. Check `GGML_VK_INDEXER_TRACE=1` for a gathered query width. A missing trace means the run cannot demonstrate fusion. The [workgroup experiment](RESULTS.md#where-the-result-changes) targets a different operation. Leave its switch unset when measuring the other changes.

## Build the optional scheduler

If a late helper stalls during a large input, try [the serving scheduler](SCHEDULING.md#when-a-helper-gets-the-first-row-but-still-waits). This source variant adds one patch to the seven-patch gather tree. In another clean copy of the build folder, run `build.cmd serve prepare` to check the source, then `build.cmd serve` to compile. Use Python 3.10 or newer. The additional [CPU tests](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/scheduler) exercise the scheduler without loading weights.

This build also accepts `GGML_KPOOL_COMPACT=80` to keep up to 80 fresh pool marks inline. The earlier setting `1` still selects 16. The literal `16` leaves this optimization off. Hold this setting fixed when testing request priorities. Test the larger limit separately if fresh batches regularly overflow the smaller list. [Paired CPU timings](RESULTS.md#when-16-inline-marks-run-out) show the effect of batch width and retained state.

For two simultaneous long inputs, the [multi-prompt scheduler](SCHEDULING.md#when-two-long-inputs-compete-with-a-helper) has a separate build target. Run `build.cmd multi prepare` in a fresh folder to check all nine patches, then `build.cmd multi` to build and run the scheduler checks. The additional turns default to zero. For a single long query, the [top-512 shader test](RESULTS.md#when-faster-selection-changes-the-whole-graph) starts from the gather tree. Build and time these experiments separately.

## Check two and four clients

This optional probe sends **12 synthetic requests** to a running full-profile server. It can displace cached sessions. Reserve an idle window with the owner. It does not launch, stop or change the server.

1. Use the source checkout. Build the [ADLX collector](GPU-MONITORING.md#build-the-read-only-collector) from the repository root. The probe starts both collectors itself. Avoid duplicate monitoring.
2. Install `requests` and `psutil` in a private Python 3.11+ environment. From the repository root, run `python scripts/windows/halo-fair/recheck.py --port 8080` without Python optimization.
3. The probe waits for quiet slots. It checks independent first, middle and last markers in two sessions and then four. It repeats each input without pinning slots and checks that each repeat reused more than 1,000 tokens.
4. Inspect `groups.json`, `coverage.json` and the timestamped events in the newly printed `logs/bench/` directory. Check for sensor errors, other workloads and streaming gaps. Preserve partial runs privately.

The short probe checks overlap and marker retrieval on this workload. For an actual editor session, use the [coding-client test](CLIENTS.md#verify-an-actual-coding-turn). Keep the previous runtime and its settings together for rollback.
