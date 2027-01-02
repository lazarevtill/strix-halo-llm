# Strix Halo LLM

**A field guide to running llama.cpp on AMD Ryzen AI Max+ 395, Radeon 8060S (gfx1151) and Windows Vulkan.**

Start a local coding server, size the KV cache, check what changes under load and verify that generated code works.

[Search the field guide](https://strix.lazarev.cloud/) · [Benchmark charts](docs/CHARTS.md) · [Diagrams](docs/EXPLAIN.md#visual-index) · [Browse every recipe](docs/README.md) · [Calculate context and TPS](https://strix.lazarev.cloud/#planner) · [Agent index](https://strix.lazarev.cloud/llms.txt) · [All guides in Markdown](https://strix.lazarev.cloud/llms-full.txt)

![Four concurrent streams share a cache. Each request has its own input and output budget.](docs/assets/lanes.svg)

**Platform support.** The [Windows package](docs/INSTALL.md) is available. The [Linux launcher](scripts/linux/README.md) is a draft. See the [Windows and Linux site plan](docs/ROADMAP.md#windows-and-linux-site-plan).

## [Choose a platform](docs/PLATFORMS.md)

| Server host | Setup | Evaluation |
| --- | --- | --- |
| Windows · Vulkan | [Released package](docs/INSTALL.md) · [Scripts](scripts/windows/README.md) | [PowerShell checks](evals/windows/README.md) · [ADLX and memory](docs/GPU-MONITORING.md) |
| Linux · Vulkan | [Draft launcher](scripts/linux/README.md) | [Bash checks](evals/linux/README.md) · Native GPU measurements pending |

Both checks use the [same scoring rules](evals/README.md) offline. For an existing API, go straight to [client setup](docs/CLIENTS.md). [Charts](docs/CHARTS.md) identify the host, workload and which direction is better.

## Why use Halo Fair

**One agent is writing a patch. A second sends a large file.** Stock llama.cpp lets you reduce the batch size for every prompt. Halo Fair can limit the work between streamed tokens while keeping the larger batch when only prompts are running.

| Where it helps | What to check |
| --- | --- |
| **Two to four coding agents.** In earlier trials, a 512-token cap shortened the longest pause for active streams. The arriving client waited longer for its first token. | [Scheduling evidence and limitations](docs/RESULTS.md#staggered-coding-requests) · [Compare cap on and off](docs/SCHEDULING.md#compare-the-same-binary-with-the-cap-off-and-on) |
| **Sparse MoE prompts.** In one paired Radeon 8060S test, the Vulkan operation took **33–43% less time** at 4–16 rows per expert with automatic dispatch. The comparison used the same binary with the row kernel disabled. | [All five synthetic cases and limits](docs/RESULTS.md#vulkan-kernel-comparison) · [Eligibility and logs](docs/OPTIMIZATION.md#experimental-expert-row-dispatch) |

For a single chat or a larger context alone, start with [stock llama.cpp](docs/INSTALL.md). The [side-by-side comparison](docs/BUILD.md#why-use-halo-fair) explains when to switch. A faster kernel alone cannot predict tokens per second or code quality.

## Get the custom Vulkan build

**[Download Halo Fair 13733.4.1 for Windows x64](https://github.com/lazarevtill/strix-halo-llm/releases/download/v13733.4.1/halo-fair-13733.4.1-win64-vulkan.zip)** · [Verify and run](docs/BUILD.md) · [Source and patches](scripts/windows/halo-fair/README.md) · [Checksums](scripts/windows/halo-fair/SHA256SUMS)

The ZIP includes the custom Vulkan kernels, mixed-batch scheduler, four-slot launcher, benchmark and backend test tools. The prebuilt binaries require AVX-512. Supply your own compatible local weights. Start with a small context and check memory before selecting four 1M windows.

## Experimental prefix sharing and Vulkan kernels

**[Download 13733.5.0-rc.1 for Windows x64](https://github.com/lazarevtill/strix-halo-llm/releases/download/v13733.5.0-rc.1/halo-fair-13733.5.0-rc.1-win64-vulkan.zip)** · [Verify the ZIP](scripts/windows/halo-fair/experimental/SHA256SUMS) · [Build from source](docs/BUILD.md#build-the-experimental-overlay) · [Inspect all 162 measurements](scripts/windows/halo-fair/experimental/bench/README.md)

Use a separate directory. The scheduler changes are active in the release candidate. GPU switches are opt-in. The 13733.4.1 ZIP stays the release baseline.

| When to try it | What changes | Check the result |
| --- | --- | --- |
| A short task pushes a long session out of cache, or a request stalls waiting for a shared prefix | [03-prefix.patch](scripts/windows/halo-fair/experimental/03-prefix.patch) protects long idle histories on weak matches and lets a waiter continue if its source slot changes. | [Test a shared prefix and an independent request](docs/BENCHMARKS.md#check-the-experimental-overlay) |
| A GPU profile shows time in paired row selection or quantized KV reads | [04-vulkan.patch](scripts/windows/halo-fair/experimental/04-vulkan.patch) adds four opt-in paths. Direct reads took **29–55% less time per operation** on three matched synthetic shapes. | [Compare the timings and limits](docs/RESULTS.md#experimental-prefix-and-vulkan-results) |

[Build the overlay](docs/BUILD.md#build-the-experimental-overlay) · [Reproduce the operator checks](scripts/windows/halo-fair/experimental/bench/README.md) · [Measure end-to-end speed](docs/BENCHMARKS.md#read-the-timing-fields)

[Build the seven-patch experiment](scripts/windows/halo-fair/experimental/README.md#build-the-guarded-gather-and-cpu-changes) to test [direct Vulkan reads](docs/RESULTS.md#gather-and-score-in-one-pass) and [less CPU work per cache step](docs/RESULTS.md#cpu-work-per-cache-step). The [tile comparison](docs/RESULTS.md#where-the-result-changes) includes the slower cases. When graph widths alternate, compare [Vulkan submissions and first-graph time](docs/RESULTS.md#when-graph-width-changes). Each experiment links to patches, raw timings and offline checks.

[Compare the two shader patches](docs/RESULTS.md#keep-the-two-query-path-unchanged). The original four-head loop slowed several two-query cases. The guarded version leaves them alone. All eight eligible three- and four-query graphs took less time in both orders. The chart shows graph time, a single part of request latency.

## Start here

| What you want to do | Recipe | Check before moving on |
| --- | --- | --- |
| Get a first response | [Windows Vulkan quick start](docs/INSTALL.md) | Verify the selected device and one complete reply |
| Connect a coding agent | [OpenAI-compatible API and OpenCode](docs/CLIENTS.md) | Check a real file read and follow-up |
| Give two or four clients enough context | [KV cache and slot sizing](docs/MULTI-USER.md) | Compare total allocation with the limit on every slot |
| Keep an existing stream responsive | [Mixed batching and scheduling](docs/SCHEDULING.md) | Measure the longest pause when a new prompt arrives |
| Reuse a large repository prefix | [Prompt caching](docs/CACHE.md) | Check processed and cached token counts |
| Decide whether to enable MTP | [Speculative decoding](docs/SPECULATION.md) | Compare completed work at one, two and four clients |
| Diagnose allocation failures | [Vulkan tuning](docs/OPTIMIZATION.md) | Check the largest buffer, host memory and paging |
| Investigate low GPU use | [ADLX telemetry](docs/GPU-MONITORING.md) | Verify timestamps and sensor return codes |
| Compare engine changes | [Benchmark protocol](docs/BENCHMARKS.md) · [Evaluation harness](evals/README.md) | Check accuracy, timeouts and concurrent decode separately |

## Check a running server in PowerShell

Use the direct loopback port of a server you own. This check sends no prompt. If you have no server yet, follow the [installation steps](docs/INSTALL.md).

```powershell
$base = 'http://127.0.0.1:8080'
(Invoke-RestMethod "$base/health").status
$props = Invoke-RestMethod "$base/props"
$props.total_slots
$props.default_generation_settings.n_ctx
$slots = Invoke-RestMethod "$base/slots"
$slots | Select-Object id, n_ctx, is_processing
```

Check the startup log for the **total allocated cache**. A client needs the **single-request window**. Four requests at 1,048,576 tokens each require 4,194,304 positions for full simultaneous capacity. A matching slot display alone cannot establish allocation or recall at that depth.

## What transfers to your build

- **Standard server** recipes start with `llama-server --help`. Older releases expose different flags. Begin with a small context and expand under measurement.
- **Halo Fair** includes the [experimental scheduling changes](docs/SCHEDULING.md), [MoE kernels](docs/OPTIMIZATION.md) and [load-aware MTP gate](docs/SPECULATION.md). Some switches require the patched binary. Check the startup log and the actual workload.
- **Windows** launchers target PowerShell 5.1. [Linux Vulkan](scripts/linux/README.md) and [macOS Metal](scripts/macos/README.md) are draft ports. Review [script side effects](scripts/README.md) before using a shared host.

## Find a specific failure

Search this checkout by flag, symptom or code path. The [troubleshooting index](docs/TROUBLESHOOTING.md) maps common failures to the next check.

```bash
git grep -in -e 'SET_ROWS' -e 'Invalid URL' -e 'kv-unified-per-slot' -- 'docs/*.md'
```

For agents, read [AGENTS.md](AGENTS.md) and the [plain-text map](docs/llms.txt). For maintainers, see [contributing](CONTRIBUTING.md), [publication rules](docs/PUBLISHING.md) and the [MIT license](LICENSE). Keep model identities, settings, credentials and individual results private.
