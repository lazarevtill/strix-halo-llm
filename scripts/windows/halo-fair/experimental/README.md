# Experimental prefix sharing and Vulkan kernels

Halo Fair 13733.5.0-rc.1 extends the [stable Windows build](https://strix.lazarev.cloud/BUILD.html). Keep the current installation intact. Use the release candidate in a separate directory on a private test port.

## Try the Windows x64 archive

Check the archive against the [candidate checksum](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/experimental/SHA256SUMS). Extract it to an empty directory. The binaries require AVX-512, the Visual C++ runtime and a Vulkan driver. Run these commands there with a local file you choose.

```powershell
.\bin\check-component.exe
if ($LASTEXITCODE) { throw 'CPU tests failed' }
.\run.ps1 -Model 'C:\private\MODEL_FILE' -Slots 2 -Context 32768 -Port 8088 -Preview
```

The preview does not load weights. Remove `-Preview` to start the server. The launcher keeps the four optional GPU switches unset unless you supply them. Read [the switch guide](https://strix.lazarev.cloud/BUILD.html#choose-a-vulkan-switch) and [results](https://strix.lazarev.cloud/RESULTS.html#experimental-prefix-and-vulkan-results) before enabling them. The shared build label in `--version` identifies the upstream base. Use the archive checksum to distinguish these binaries.

## Build and check

Use a fresh copy of `scripts/windows/halo-fair` in a short path on Windows. Install Visual Studio 2022 Build Tools with C++ x64, CMake, Ninja, Git and the Vulkan SDK. The command below fetches the pinned source, applies patches 01 through 04 and checks the resulting Git tree before compiling. An existing release source tree intentionally fails this check.

```powershell
.\build.cmd experimental
if ($LASTEXITCODE) { throw 'Experimental build or CPU tests failed' }
python .\experimental\bench\verify.py
if ($LASTEXITCODE) { throw 'Benchmark snapshot failed validation' }
```

The shared Windows configuration omits the CMake component test target. The helper compiles and runs the component suite directly. Expect 84 tests and 523 assertions. For the recorded synthetic timings and how to reproduce them, see [the benchmark directory](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench).

Keep the executable and DLLs together. Follow the [monitoring procedure](https://strix.lazarev.cloud/GPU-MONITORING.html) before any Windows GPU run. With telemetry running, test the six registered edge cases in a fresh PowerShell process.

```powershell
$env:GGML_VK_ROWS_PAIR_MIN = '8191'
$env:GGML_VK_ROWS_TRACE = '1'
& .\build\bin\test-backend-ops.exe test -b Vulkan0 -p 'n_kv=33026,'
if ($LASTEXITCODE) { throw 'Vulkan edge cases failed' }
```

Check the test count and sparse-pair trace. A generic fallback can also pass these cases.

## What changes

The server changes take effect when running the patched binary. With recurrent checkpoints and no separate prompt cache, an unrelated short job can use a substantially smaller idle history. The scheduler respects explicit slot choices and busy slots. A request that can use a meaningful checkpoint keeps its match.

Waiting requests are processed in reverse assignment order so that a previous prefix can be copied before another task replaces it. The server checks donor identity, adapter compatibility and reachability. When a dependency is stale, the request continues independently. It avoids rescanning the full prefix on each incomplete prefill step.

The Vulkan changes are opt-in. Set these only in the process environment of the isolated server or test program. Each switch is read on first use. A fresh process is required to compare settings.

| Environment variable | Trial value | Effect |
| --- | --- | --- |
| `GGML_VK_TINY_TILES` | `1` | Use the tiled path for eligible seven- and eight-column Q8_0 projections. Keep the vector path for smaller batches. |
| `GGML_VK_ROWS_PAIR_MIN` | `8191` | Sort and compact two groups of 512 selected indices in shared memory when the number of eligible pools meets the threshold. This avoids scanning the whole pool array. |
| `GGML_VK_ROWS_DIRECT` | `1` | Read quantized cache rows directly for the tested two-query layout with 32–128 slices and 32,768–131,072 cache cells. |
| `GGML_VK_SPARSE_TOPK` | `1` | Select the radix implementation of TOP_K on eligible shapes with k equal to 512. The crossover depends on both row width and row count. |
| `GGML_VK_ROWS_TRACE` | `1` | Log the first sparse-pair and direct-gather decisions during diagnostics. |

All four optimizations require the RDNA 3 UMA path and have additional shape checks. Measure the entire request, including first-use shader compilation. Check repeated prompts and simultaneous turns separately. Compare exact answers and actual prefix copies against an uncached reference. A faster operation alone cannot establish a gain in application throughput.

## Build the guarded gather and CPU changes

This source experiment combines patches 01 through 04, [direct scoring](bench/gather/README.md), [compact CPU bookkeeping](bench/compact/README.md) and the [whole-block guard](bench/gather-guard/README.md). The 13733.5.0-rc.1 archive contains the first four patches only.

From a fresh copy of the parent folder, use the same compiler and Vulkan SDK as the four-patch build. Check the snapshots and the seven-patch source tree before compiling.

```powershell
.\build.cmd gather prepare
if ($LASTEXITCODE) { throw 'Source tree mismatch' }
foreach ($probe in 'gather', 'gather-guard', 'compact') {
    python ".\experimental\bench\$probe\verify.py"
    if ($LASTEXITCODE) { throw "Failed to verify $probe" }
}
.\build.cmd gather
if ($LASTEXITCODE) { throw 'Build or component tests failed' }
```

Expect Git tree `08b7996bf08dd9c0659f13f6bd2cb6e2636df612` for the server. Test fixtures stay out of this checkout. Use `build.cmd experimental prepare` in another clean directory for the four-patch control. The CPU harness needs that control as its `--source` input.

Start each arm in a fresh process with the same requests and memory budget. Keep both switches unset for the control. Test each individually, then together.

| Switch set to `1` | What to check |
| --- | --- |
| `GGML_VK_INDEXER_GATHER` | On a supported Vulkan UMA adapter, look for an eligible compressed-row gather followed by scoring of one to four queries. |
| `GGML_KPOOL_COMPACT` | Compare host time for pooled cache updates and check restores, edits, cancellations and shared slots. |

Set `GGML_VK_INDEXER_TRACE=1` for a dispatch check. A `gathered indexer tokens=` line reports a query width once per thread. It cannot count launches. Unset the trace for timing. Keep `GGML_VK_INDEXER_SMALL` unset while testing fusion. Start [telemetry](https://strix.lazarev.cloud/GPU-MONITORING.html) before any GPU work. Check prompt reuse, exact answers, time to first token, per-stream decode speed and total elapsed time across one, two and four clients.

## Rollback

For GPU-only comparisons, leave the switches unset in a new test process. This selects the generic paths in the patched DLL. Use the original release for a binary baseline. To roll back scheduler behavior, use the original executable and its matching DLLs. Neither patch enables disk storage for prompt data.
