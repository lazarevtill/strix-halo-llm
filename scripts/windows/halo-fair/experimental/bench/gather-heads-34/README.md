# Guarded gather for three and four simultaneous queries

**All eight eligible synthetic graphs took less time with the four-head loop enabled, in both run orders.** The paired reductions ranged from 2.66% to 10.88% on Radeon 8060S. At the 32,768-column threshold the reductions ranged from 2.66% to 7.54%. The six fallback graphs kept the stock loop in both arms. Their changes ranged from -4.93% to +2.44%, a reminder that small differences can occur even without changing the dispatch.

The [previous experiment](../gather-heads/README.md) found regressions at width two. This [patch](width34.patch) changes its wide variant to use the four-head loop only at **3 or 4 queries and 32,768 through 1,048,640 pooled columns**, inclusive. It also requires an exact tracing switch for the new route receipts and combines both sets of graph controls. The compiled scoring shaders matched the previous wide variant. The loop still requires the original fusion, its device checks and both gather switches. Leave the head switch unset for the default behavior.

## Matched graph times

Each measurement covers packed row gather, scoring, top-512 selection, row packing, indexed attention and synchronization. The Keys column counts logical pooled columns. A shared prefix can represent several logical ranges with fewer physical rows. Width counts simultaneous queries. These microseconds apply to the complete graph. They exclude mask construction, the rest of the decoder, queueing and client work.

| Keys | Width | Layout | Fixture | On route | Off 1 us | On 1 us | On 2 us | Off 2 us | Pair 1 | Pair 2 |
|---:|---:|---|---|---|---:|---:|---:|---:|---:|---:|
| 250,112 | 1 | single | bounded | stock | 335.47 | 338.96 | 339.26 | 339.04 | +1.04% | +0.06% |
| 8,192 | 2 | even | bounded | stock | 86.99 | 89.11 | 91.70 | 96.46 | +2.44% | -4.93% |
| 250,112 | 2 | even | bounded | stock | 456.18 | 454.23 | 459.66 | 460.77 | -0.43% | -0.24% |
| 250,432 | 2 | uneven | bounded | stock | 454.81 | 463.59 | 455.58 | 473.24 | +1.93% | -3.73% |
| 250,112 | 3 | even | bounded | heads | 641.56 | 597.27 | 596.30 | 652.02 | -6.90% | -8.55% |
| 250,112 | 4 | even | bounded | heads | 762.23 | 705.29 | 707.17 | 775.78 | -7.47% | -8.84% |
| 251,072 | 4 | uneven | bounded | heads | 759.64 | 704.14 | 705.63 | 759.59 | -7.31% | -7.10% |
| 32,768 | 3 | even | bounded | heads | 164.35 | 159.98 | 159.82 | 167.25 | -2.66% | -4.44% |
| 32,768 | 4 | even | bounded | heads | 140.72 | 135.37 | 135.82 | 146.90 | -3.80% | -7.54% |
| 312,512 | 2 | uneven | shared | stock | 517.70 | 528.10 | 517.54 | 517.01 | +2.01% | +0.10% |
| 500,032 | 2 | even | shared | stock | 779.78 | 788.49 | 787.43 | 785.94 | +1.12% | +0.19% |
| 500,864 | 4 | uneven | shared | heads | 1369.45 | 1269.46 | 1267.75 | 1366.37 | -7.30% | -7.22% |
| 750,016 | 3 | even | shared | heads | 1636.84 | 1488.70 | 1504.34 | 1644.44 | -9.05% | -8.52% |
| 1,000,064 | 4 | even | shared | heads | 2614.94 | 2330.36 | 2328.08 | 2551.37 | -10.88% | -8.75% |

Pairs compare On 1 with Off 1 and On 2 with Off 2 using `100 * (on/off - 1)`. A negative change means less time. Two pairs show direction and spread. This experiment cannot establish an application speedup, a token rate, or the best threshold on other drivers. Dispatch comes from correctness traces. Timings run without diagnostics.

## What the checks prove

- [Checks](checks.csv) record 42 individual score arrays and 29 connected graphs per arm. The enabled arm used the four-head loop for 18 score arrays and 15 graphs. Another 13 score arrays and 14 graphs used stock gather. Eleven score layouts prevented fusion. The disabled arm used stock for every fused case.
- At widths 2, 3 and 4, the score controls exercise 32,767, 32,768 and 32,769 columns. Width 4 also tests 1,048,640 and 1,048,641. Exact mode 11 checks disjoint physical IDs and visible intervals at 250,048 columns. All live values must be finite and all masked positions must be negative infinity. Mode 1 is also exact. The remaining score controls bound normalized squared error against CPU at 0.000001.
- The two Vulkan arms matched byte for byte across 128,596,684 bytes per arm. Connected graphs require exact scores and selected-row multisets, with per-query attention normalized squared error at most 0.0005. Eight graph controls use the wide fixture and 21 use the bounded fixture. Three shape labels overlap but their data differ. Timing uses the bounded data up to 262,208 columns and shared-prefix data above that.
- [Timings](timings.csv) contain all 56 graph intervals with Unix microsecond timestamps. [ADLX](adlx.csv) records 230 samples with millisecond timestamps and sensor status codes. [Windows](memory.csv) records 210 samples with Unix seconds, memory in bytes, CPU seconds and paging rates. The last Windows row of `timing3-on` arrived 1.30 seconds after the run ended. Its unavailable process and GPU fields stay blank. That row contributes no timing coverage.
- [Provenance](manifest.json) records the driver, tool and collector hashes, intervals and sample counts. The target interval was two seconds. Timing windows require at least two fresh samples from each collector and a GPU memory reading. Controls can have a single sample. Every boundary must be within five seconds of coverage and no gap may exceed ten seconds. ADLX covers the whole adapter. Windows observed eleven other processes and eleven other allocations above 100 MiB. Counts alone cannot attribute GPU work.

## Verify offline

Keep this folder beside `gather-heads`. Run `python -IB verify.py` from this directory with Python 3.10 or newer. Add `--coverage` for first and last offsets and longest gaps in seconds. A dash means that a single sample supplies no gap measurement. The verifier checks pinned receipts and recomputes paired changes. Fresh device checks need the synthetic fixture because this packet omits the score arrays.

## Reproduce

Use a fresh guides checkout and x64 Developer PowerShell with Git, MSVC, CMake, Ninja and the Vulkan SDK. Start here in a disposable shell without inherited GGML or HALO switches. The base command prepares the seven-patch gather tree on [b13733](https://github.com/ggml-org/llama.cpp/commit/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c). Apply the [pooled graph](../pooled-decode/README.md), then the exact wide variant before this patch.

```powershell
$ErrorActionPreference = "Stop"
$base = (Resolve-Path ../../..).Path
$src = Join-Path $base "src"
$build = Join-Path $base "build-guarded"
if ((Test-Path $src) -or (Test-Path $build)) { throw "Use a fresh checkout" }
& (Join-Path $base "build.cmd") gather prepare
if ($LASTEXITCODE) { throw "Base failed" }
foreach ($file in @("../pooled-decode/pooled-decode.patch","../gather-heads/heads.patch",
                     "../gather-heads/fixture.patch","../gather-heads/wide.patch")) {
    git -C $src apply --index --whitespace=error-all (Resolve-Path $file).Path
    if ($LASTEXITCODE) { throw "Prerequisite failed" }
}
python -IB verify.py --before $src
if ($LASTEXITCODE) { throw "Unexpected wide source" }
git -C $src apply --index --whitespace=error-all (Resolve-Path width34.patch).Path
if ($LASTEXITCODE) { throw "Guard failed" }
python -IB verify.py --source $src
if ($LASTEXITCODE) { throw "Unexpected guarded source" }
$cfg = @("-G","Ninja","-DCMAKE_BUILD_TYPE=Release","-DGGML_VULKAN=ON","-DGGML_NATIVE=ON",
    "-DLLAMA_BUILD_TESTS=ON","-DLLAMA_BUILD_EXAMPLES=OFF","-DLLAMA_OPENSSL=OFF",
    "-DCMAKE_C_COMPILER=cl","-DCMAKE_CXX_COMPILER=cl","-DLLAMA_BUILD_UI=OFF")
cmake -S $src -B $build @cfg
if ($LASTEXITCODE) { throw "Configure failed" }
cmake --build $build --target test-backend-ops --parallel 1
if ($LASTEXITCODE) { throw "Build failed" }
$exe = Join-Path $build "bin/test-backend-ops.exe"
```

Start [ADLX and Windows monitoring](../../../../../../docs/GPU-MONITORING.md) for each separate probe. Preserve the logs, exit status and collector provenance. Use the same executable and driver throughout. Set `$id` to each of `scores-off`, `scores-on`, `graph-off`, `graph-on`, `bounded-off` and `bounded-on` in order. Run this block once per ID.

```powershell
$id = "scores-off"
$env:GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM = "1"
$env:GGML_VK_SPARSE_TOPK = "1"
$env:GGML_VK_ROWS_PAIR_MIN = "8191"
$env:GGML_VK_ROWS_DIRECT = "1"
$env:GGML_VK_TINY_TILES = "1"
$env:GGML_VK_INDEXER_GATHER = "1"
$out = Join-Path $build $id
if (Test-Path $out) { throw "Use a fresh output directory" }
New-Item -ItemType Directory -Path $out | Out-Null
try {
    if ($id.EndsWith("-on")) { $env:GGML_VK_GATHER_HEADS = "1" }
    $op = "POOLED_DECODE"
    if ($id.StartsWith("scores-")) {
        $env:HALO_GATHER_HEADS = "1"
        $env:HALO_HEADS_SCORES = $out
        $op = "GATHER_HEADS"
    } else { $env:HALO_POOLED_DECODE = "1" }
    if ($id.StartsWith("bounded-")) { $env:HALO_POOLED_BOUNDED = "1" }
    if ($id.StartsWith("timing")) {
        $env:HALO_POOLED_MIXED = "1"
        $filter = python -IB verify.py --filter
        if ($LASTEXITCODE) { throw "Missing layout filter" }
        & $exe perf -b Vulkan0 -o $op -p $filter -j 1 > "$out/stdout" 2> "$out/trace"
    } else {
        $env:GGML_VK_INDEXER_TRACE = "1"
        & $exe test -b Vulkan0 -o $op -j 1 > "$out/stdout" 2> "$out/trace"
    }
    if ($LASTEXITCODE) { throw "Probe failed" }
} finally {
    $env:GGML_VK_GATHER_HEADS = $env:GGML_VK_INDEXER_TRACE = $null
    $env:HALO_GATHER_HEADS = $env:HALO_HEADS_SCORES = $env:HALO_POOLED_DECODE = $null
    $env:HALO_POOLED_BOUNDED = $env:HALO_POOLED_MIXED = $null
}
```

Check sample coverage, then verify the six control outputs.

```powershell
$checks = @("scores-off","scores-on","graph-off","graph-on","bounded-off","bounded-on") |
    ForEach-Object { Join-Path $build $_ }
python -IB verify.py --controls @checks
if ($LASTEXITCODE) { throw "Stop before timing" }
```

Repeat the probe block for `timing1-off`, `timing2-on`, `timing3-on` and `timing4-off`. Keep tracing unset. Require 14 layouts per arm, at least 6.5 seconds of graph time per layout and independent telemetry coverage for each interval. Compare the four measured costs for each shape in the displayed order.
