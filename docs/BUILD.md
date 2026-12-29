---
layout: guide
order: 19
section: Reference
title: "Download or build Halo Fair"
description: "Compare Halo Fair with stock llama.cpp for concurrent coding and sparse MoE prompts. Check the trade-offs before installing."
keywords: "why Halo Fair vs stock llama.cpp benchmark latency throughput download Windows x64 AVX-512 13733.4.1 kernel Vulkan build CMake launcher release server patch source ggml-vulkan.dll"
---

# Download or build Halo Fair

[Download the Windows Vulkan ZIP](https://github.com/lazarevtill/strix-halo-llm/releases/download/v13733.4.1/halo-fair-13733.4.1-win64-vulkan.zip) · [Release and checksums](https://github.com/lazarevtill/strix-halo-llm/releases/tag/v13733.4.1) · [Browse the patches](https://github.com/lazarevtill/strix-halo-llm/tree/v13733.4.1/scripts/windows/halo-fair)

## Why use Halo Fair

**Try it when one coding agent stops streaming as another sends a large file.** Halo Fair limits how much of the new prompt can join a batch that already contains output tokens. When nobody is generating, it can still process the prompt in larger batches.

| Your workload | What changes | How to decide |
| --- | --- | --- |
| Two to four agents with staggered prompts | The scheduler gives active streams more frequent chances to advance. The newcomer may wait longer for its first token. | [Compare pauses and first-token delay](SCHEDULING.md#compare-the-same-binary-with-the-cap-off-and-on) |
| Sparse mixture-of-experts (MoE) prompt processing | Smaller tiles reduce wasted work. At 4–16 rows per expert, one synthetic Radeon 8060S comparison showed **33–43% less time per operation** with the row kernel enabled. | [Check all five cases](RESULTS.md#vulkan-kernel-comparison) and time your own prompt |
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

## Check two and four clients

This optional probe sends **12 synthetic requests** to a running full-profile server. It can displace cached sessions. Reserve an idle window with the owner. It does not launch, stop or change the server.

1. Use the source checkout. Build the [ADLX collector](GPU-MONITORING.md#build-the-read-only-collector) from the repository root. The probe starts both collectors itself. Avoid duplicate monitoring.
2. Install `requests` and `psutil` in a private Python 3.11+ environment. From the repository root, run `python scripts/windows/halo-fair/recheck.py --port 8080` without Python optimization.
3. The probe waits for quiet slots. It checks independent first, middle and last markers in two sessions and then four. It repeats each input without pinning slots and checks that each repeat reused more than 1,000 tokens.
4. Inspect `groups.json`, `coverage.json` and the timestamped events in the newly printed `logs/bench/` directory. Check for sensor errors, other workloads and streaming gaps. Preserve partial runs privately.

The short probe checks overlap and marker retrieval on this workload. For an actual editor session, use the [coding-client test](CLIENTS.md#verify-an-actual-coding-turn). Keep the previous runtime and its settings together for rollback.
