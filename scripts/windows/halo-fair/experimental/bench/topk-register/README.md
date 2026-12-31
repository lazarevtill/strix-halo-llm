# Vulkan top-512 selection with per-lane packing

**Experimental, opt-in, synthetic only.** On the Radeon 8060S, the isolated selector took 1.81-9.43% less time across the nine eligible cases and both run orders. The long single-query graph took 1.59% and 1.98% less. The short control varied by more than that. Two pairs on one driver support further testing, with no established change in application throughput, multi-user latency or quality.

## Matched timings

Each cell gives mean microseconds per synchronized call, including all reduction passes. Compare the first two runs, then the last two in reverse order. Positive percentages mean less time with the switch on, calculated as `100 * (off - on) / off` from the printed two-decimal means. Every timed shape is in the CPU comparison set.

| Workload | Columns | Route on | Off | On | On | Off | First pair | Reverse pair |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Graph, single | 8,192 | radix | 85.22 | 89.54 | 86.78 | 88.55 | -5.07% | +2.00% |
| Graph, single | 250,112 | per-lane | 339.23 | 333.83 | 333.03 | 339.74 | +1.59% | +1.98% |
| Graph, uneven pair | 250,432 | original | 458.07 | 455.98 | 460.85 | 459.86 | +0.46% | -0.22% |
| Selector, dense | 16,384 | per-lane | 68.10 | 66.87 | 66.42 | 70.77 | +1.81% | +6.15% |
| Selector, all masked | 16,384 | per-lane | 90.62 | 85.16 | 91.75 | 93.91 | +6.03% | +2.30% |
| Selector, signed ties | 16,384 | per-lane | 71.42 | 66.87 | 68.72 | 73.42 | +6.37% | +6.40% |
| Selector, dense | 250,112 | per-lane | 127.21 | 120.01 | 120.86 | 129.96 | +5.66% | +7.00% |
| Selector, all masked | 250,112 | per-lane | 198.32 | 190.41 | 190.38 | 200.52 | +3.99% | +5.06% |
| Selector, signed ties | 250,112 | per-lane | 143.20 | 134.84 | 139.07 | 144.21 | +5.84% | +3.56% |
| Selector, dense | 262,144 | per-lane | 126.46 | 115.97 | 116.12 | 128.21 | +8.30% | +9.43% |
| Selector, all masked | 262,144 | per-lane | 201.46 | 191.84 | 191.80 | 196.57 | +4.78% | +2.43% |
| Selector, signed ties | 262,144 | per-lane | 145.93 | 138.16 | 139.14 | 146.04 | +5.32% | +4.72% |
| Selector, dense | 8,192 | radix | 55.28 | 54.84 | 54.48 | 54.60 | +0.80% | +0.22% |

Graph columns count pooled keys. For the uneven pair the two queries have 250,103 and 320 visible pools before tails. The [pooled fixture](../pooled-decode/pooled-decode.patch) uses four query heads, one key/value head, dimension 128, four cells per pool and top-512 selection. A graph call includes gather, scoring, selection, row packing, indexed attention and synchronization. Selector calls isolate one top-512 operation. The two workloads have distinct inputs and cannot be subtracted to assign time to a graph stage.

## What changed

[register-pack.patch](register-pack.patch) holds each index and score in a lane-local pair and writes each winning rank directly to its output slot. The rank bounds the tail store. This removes the 1,024-entry shared pair array and two barriers on the active branch. The default shader matched the original SPIR-V byte for byte in a separate build audit.

The opt-in `GGML_VK_TOPK_REGISTER=1` path requires the backend's AMD RDNA3 UMA classification, subgroup size 64, a 1,024-lane selection pipeline, and one contiguous aligned F32 indexer row with 16,384-262,144 columns divisible by 64 and 512 contiguous aligned I32 outputs. The 8,192-column case stays on radix selection. Rows of width two through four in the long graph retain the original reduction. [register-check.patch](register-check.patch) also permits standalone input tensors under the fixture flag and adds trace points. [selector-stamps.patch](selector-stamps.patch) times one selector per call. Keep both instrumentation patches out of deployment builds.

### Driver diagnostics

Two separate untimed selector runs requested Vulkan pipeline statistics after all performance measurements. The driver reported the following for the two pipelines. Local data share (LDS) usage fell by 8,192 bytes. The reported per-workgroup limit was 65,536 bytes in both cases. These counters cannot establish occupancy or explain the full timing difference.

| Pipeline | Vector registers | Scalar registers | LDS bytes | Scratch bytes |
| --- | ---: | ---: | ---: | ---: |
| `topk_f32_10` | 55 | 62 | 8,704 | 0 |
| `topk_register_1024` | 51 | 63 | 512 | 0 |

## Evidence and limits

- [Runs](runs.json) gives the ordered source stack, LF-normalized SHA-256 digests, driver, collector provenance, run windows and sample counts. This is a historical experiment on the seven-patch guarded gather tree. Use the recorded revision even if later releases have moved on.
- [Checks](checks.csv) covers 55 standalone and 11 graph cases per arm. The last 110 checks belong only to the two diagnostic runs. Standalone CPU comparisons check selected score multisets, uniqueness and range. All 54 non-radix cases matched ordered GPU index fingerprints between arms, including ties, masked tails, signed zeros and infinities. These are finite tests, with no NaN guarantee. The short radix case has no ordered assertion. Graph checks require exact selected scores and rows under the fixture rules, with worst-query attention NMSE at most 0.0005. The packet records pass decisions and limits. To independently recompute them, rerun the fixtures.
- [Routes](routes.csv) counts recorded pipeline choices per input length and pass. Recording may repeat, so counts are lower-bound checks. Radix bypasses this instrumentation. Its route follows from the size threshold and the absence of a reduction trace. Gather traces cover query widths one through four. Timed runs have tracing and pipeline statistics disabled. [Statistics](statistics.csv) contains only the separate driver readings.
- [Timings](timings.csv) preserves iterations, printed means and UTC epoch-second boundaries. Each shape follows warm-up and accumulates at least 6.5 seconds inside synchronous backend calls. Runs 5-8 and 9-12 are separate off/on/on/off series on the same build. Only complete runs with both collectors and matching controls appear. Gaps between runs do not count as measurements. Averages within one run are not independent repeats.
- [ADLX](adlx.csv) retains Unix milliseconds, device timestamps, utilization, GPU and VRAM clocks, temperature, power and all five return codes. [Windows](memory.csv) retains UTC epoch seconds, byte counters, CPU seconds, paging rates and anonymous background counts. Full traces include 212 ADLX and 192 Windows samples, with 176 and 168 inside the 14 run windows. Every timed shape has three or four samples from **each** collector. Samples are roughly two seconds apart. Brief checks may have only one in-window sample. Blank values are unavailable. The verifier requires increasing clocks, successful ADLX readings, a sample within five seconds of each boundary, gaps at most ten seconds and process GPU memory observations in timed windows.
- ADLX measures the whole adapter. The monitor listed 11 other processes and 11 allocations above 100 MiB during sampling. Counts describe residency and do not establish competing activity. The packet contains no process identities. Driver, thermal state and background work can affect small differences.

## Verify or reproduce

`python -B verify.py` checks the local packet offline with Python 3.10 or later. From this directory, `python -B verify.py --bench .. --commands` also checks all sibling and base patches, then **prints** the 14 invocation blocks. It launches nothing.

For a fresh build, use an x64 developer PowerShell with MSVC, Git, CMake, Ninja and the Vulkan SDK. Start here with a fresh, disposable upstream checkout and no build directory. Set `$src` and `$build` to absolute paths outside the packet. Use LF line endings. The original capture reused unchanged objects. This recipe builds the corresponding sources from scratch.

```powershell
$ErrorActionPreference = "Stop"
$manifest = Get-Content -Raw runs.json | ConvertFrom-Json
$stack = $manifest.source
$base = (Resolve-Path ../../..).Path
git -C $src checkout --detach $stack.revision
if ($LASTEXITCODE -or (git -C $src status --porcelain)) { throw "Expected a clean pinned checkout" }
$i = 0
foreach ($name in $stack.patches.PSObject.Properties.Name) {
    $folder = if ($i -lt 7) { $base } else { (Get-Location).Path }
    $patch = (Resolve-Path (Join-Path $folder $name)).Path
    git -C $src apply --index --whitespace=error-all $patch
    if ($LASTEXITCODE) { throw "Patch failed $name" }
    $i++
    if ($i -eq 7 -and (git -C $src write-tree) -ne $stack.guarded_tree) { throw "Unexpected guarded tree" }
}
$cfg = @("-G","Ninja","-DCMAKE_BUILD_TYPE=Release","-DGGML_VULKAN=ON","-DGGML_NATIVE=ON",
  "-DLLAMA_BUILD_TESTS=ON","-DLLAMA_BUILD_EXAMPLES=OFF","-DLLAMA_OPENSSL=OFF",
  "-DCMAKE_C_COMPILER=cl","-DCMAKE_CXX_COMPILER=cl","-DLLAMA_BUILD_NUMBER=13733",
  "-DLLAMA_BUILD_COMMIT=fa786e7e-halo-uma","-DLLAMA_BUILD_UI=OFF")
cmake -S $src -B $build @cfg
if ($LASTEXITCODE) { throw "Configuration failed" }
cmake --build $build --target test-backend-ops --parallel 1
if ($LASTEXITCODE) { throw "Build failed" }
$probe = Join-Path $build "bin/test-backend-ops.exe"
```

Run each printed block in a **fresh child shell** with `$probe` set, without inherited `GGML_*`, `HALO_*` or `VK_*` overrides. Follow the [ADLX and Windows monitoring procedure](../../../../../../docs/GPU-MONITORING.md) for every run. Keep the same executable, libraries and adapter throughout. Require both selector checks, matching ordered fingerprints, both graph checks and the recorded dispatch choices before timing. Save each run's stdout, stderr and raw sensor traces separately. Stop on any failure or missing coverage. Missing driver statistics are unreported. Keep diagnostic runs outside the timing series.
