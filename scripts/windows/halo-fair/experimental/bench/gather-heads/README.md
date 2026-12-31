# Sharing one key across four scoring heads on Radeon 8060S

**At widths three and four, the measured graphs took 6.45% to 9.88% less time in matched pairs. Three of four long two-query layouts got slower in both orders. The fourth was mixed.** Leave the experiment off by default. The timings cover a synthetic Vulkan graph, from a packed row gather through scoring, top-512 selection, row packing, indexed attention and synchronization. They exclude host mask creation, the rest of the decoder, scheduling and client traffic. Width means the number of queries in one graph. Its elapsed time applies to each waiting query.

## Matched timings

Each row shows microseconds per graph in run order. Both arms keep [guarded gather](../gather-guard/README.md) enabled and use one build per variant. Only `GGML_VK_GATHER_HEADS=1` changes. Each percentage is `100 * (on/off - 1)` for the corresponding pair. Negative means less time. Two pairs give direction and spread, with limited evidence for small changes.

| Variant | Keys | Width | Layout | Off 1 | On 1 | On 2 | Off 2 | Pair 1 | Pair 2 |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| bounded | 250,112 | 1 | single | 337.88 | 342.39 | 337.14 | 341.69 | +1.33% | -1.33% |
| bounded | 8,192 | 2 | balanced | 88.93 | 86.54 | 90.39 | 87.46 | -2.69% | +3.35% |
| bounded | 250,112 | 2 | balanced | 461.01 | 464.98 | 462.19 | 460.04 | +0.86% | +0.47% |
| bounded | 250,432 | 2 | uneven | 458.25 | 468.61 | 469.32 | 464.98 | +2.26% | +0.93% |
| bounded | 250,112 | 3 | balanced | 649.23 | 594.43 | 592.94 | 643.93 | -8.44% | -7.92% |
| bounded | 250,112 | 4 | balanced | 759.61 | 710.60 | 706.97 | 758.88 | -6.45% | -6.84% |
| bounded | 251,072 | 4 | uneven | 761.51 | 711.08 | 706.05 | 759.72 | -6.62% | -7.06% |
| wide | 8,192 | 2 | balanced | 88.22 | 89.77 | 87.11 | 89.50 | +1.76% | -2.67% |
| wide | 312,512 | 2 | uneven | 518.22 | 524.79 | 526.80 | 520.72 | +1.27% | +1.17% |
| wide | 500,032 | 2 | balanced | 790.27 | 785.58 | 793.17 | 791.88 | -0.59% | +0.16% |
| wide | 500,864 | 4 | uneven | 1375.25 | 1261.59 | 1270.32 | 1378.30 | -8.26% | -7.83% |
| wide | 750,016 | 3 | balanced | 1639.94 | 1477.91 | 1489.13 | 1640.24 | -9.88% | -9.21% |
| wide | 1,000,064 | 4 | balanced | 2563.55 | 2378.13 | 2337.53 | 2554.94 | -7.23% | -8.51% |

Keys count logical pooled columns **across the graph**, including nine invalid or padded columns. The bounded [fixture](fixture.patch) uses disjoint histories. Its uneven layout leaves 320 columns per short query. The 8,192-key and width-one controls stay on the original route.

The optional [wide overlay](wide.patch) raises the cap to 1,048,640. It changes the fixture too. Above 262,208 columns the graph deliberately maps shared logical prefixes onto repeated physical rows, followed by distinct suffixes. It uses at most 262,144 physical pooled keys. The uneven four-query layout pairs two long histories with two short ones. A million logical columns here cannot establish independent million-token capacity. Compare each row within its own build. An earlier timing series had only one Windows sample inside one timing interval and was excluded in full.

[Raw repetitions and UTC windows](timings.csv) use integer Unix microseconds. [ADLX](adlx.csv) retains wall-clock and adapter millisecond timestamps, load, clocks, temperature, power and each status code. [Windows samples](memory.csv) use fractional Unix seconds, byte counts, process CPU seconds, paging rates and anonymous other-workload counts. Blank GPU fields mean unavailable. ADLX covers the whole adapter. Other allocations or processes need not have done work during a timing window.

[The manifest](manifest.json) pins the tables, source files, monitor versions, sample counts, time bounds and driver. The collectors sampled every two seconds. The packet contains 237 ADLX and 212 Windows samples. The collectors saw 11 other processes and 11 other GPU allocations over 100 MiB. One final ADLX reading for the wide score control arrived after the ledger closed. The raw table retains it outside the check interval. The rejected arm has a reconstructed coverage window from its nonzero exit and no final monitor snapshot. Each performance interval needs at least two readings from each monitor, a GPU memory reading, fresh timestamps, successful sensor status, gaps up to ten seconds and edges within five seconds. Tests may have only one in-window sample. Coverage alone cannot identify the utilization of an individual shader.

## What changed

[The patch](heads.patch) reads each staged four-value key once per iteration and feeds four independent dot accumulators. The original loop visits the same key for each head. This exposes more independent work but can increase register pressure. The backend still needs the original fusion, FP16, AMD RDNA3 UMA classification and 20,992 bytes of shared memory. The new pipeline only handles widths 2 through 4 and 32,768 through 262,208 pooled columns in the bounded build. The new dispatch uses 64 columns per group. Traces record the dispatch during checks. Timing runs omit tracing.

[Correctness records](checks.csv) use the standalone mode number for scores and a 0/1 uneven-layout indicator for connected graphs. `unfused` means the expected gather trace is absent. A pitched mask view, shared intermediates or incompatible block pitch can break fusion. Stock means the fused gather kept its original head loop. Both bounded arms passed 24 arrays (28,292,972 bytes per arm) and 11 graphs. Both wide arms passed 14 arrays (87,251,256 bytes per arm) and 8 graphs. The standalone tests compare against CPU with an exact dyadic case or normalized squared error at most 0.000001. The two Vulkan arms must also agree byte for byte on the complete float arrays, including invalid columns. Connected tests require exact scores, the expected sorted multiset of physical rows with partial tails and padding, and per-query attention normalized squared error at most 0.0005. Aggregate receipts omit the arrays.

### Why a seemingly equivalent loop failed

The first build used `score += max(a, 0.0) * weight` four times. Its optimized SPIR-V added four clamped values first and applied their common weight once. The stock loop applied the weight per head. On this driver the stock output matched a per-head fused multiply-add. The copied comparison graph can take a different fusion route, so the harness's `not deterministic` message alone does not establish a race.

The rejected arm failed 7 of 24 checks. Of 4,086,391 positions in those seven arrays, **433,833 differed**, with a maximum absolute difference of about 2.98e-8. The other 17 arrays matched. [Scalar replay](rounding.py) regenerated both outputs at every position in those seven cases before export. It uses the fixture seed, simulated half arithmetic, clamping, the 19-column mask cycle and the two different rounding orders. Run `python -IB rounding.py` to regenerate the discrepancy counts without a GPU. The failed arm appears only as an explicit negative control with telemetry. It supplies no timings.

The candidate uses four ordered `fma` operations and applies the mask afterwards. The optimized shader audit found four fused operations in sequence. Repeat byte comparisons on every compiler or driver change. A match here cannot guarantee equivalence across devices.

## Reproduce

Run `python -IB verify.py` from this directory with Python 3.10+ for an offline check. The verifier checks the pinned tables, recomputes the negative-control discrepancy counts, validates shape and dispatch coverage, and prints paired changes. The measurements are fixed observations. Independent checks of the Vulkan outputs require a fresh run.

Use one clean guides checkout per variant. Open x64 Developer PowerShell with MSVC, CMake, Ninja, Git and the Vulkan SDK in this directory. Prepare the seven-patch `gather` stack on [b13733](https://github.com/ggml-org/llama.cpp/commit/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c) and apply the [pooled fixture](../pooled-decode/README.md) before these patches.

```powershell
$variant = "bounded" # or "wide" in a separate checkout
$base = (Resolve-Path ../../..).Path
$src = Join-Path $base "src"
$build = Join-Path $base "build-heads"
if ((Test-Path $src) -or (Test-Path $build)) { throw "Need a fresh checkout" }
& (Join-Path $base "build.cmd") gather prepare
if ($LASTEXITCODE) { throw "Base preparation failed" }
$series = @("../pooled-decode/pooled-decode.patch","heads.patch","fixture.patch")
if ($variant -eq "wide") { $series += "wide.patch" }
foreach ($patch in $series) {
    git -C $src apply --index --whitespace=error-all (Resolve-Path $patch).Path
    if ($LASTEXITCODE) { throw "Patch failed" }
}
python -IB verify.py --source $src --variant $variant
if ($LASTEXITCODE) { throw "Unexpected patched source" }
$cfg = @("-G","Ninja","-DCMAKE_BUILD_TYPE=Release","-DGGML_VULKAN=ON","-DGGML_NATIVE=ON",
  "-DLLAMA_BUILD_TESTS=ON","-DLLAMA_BUILD_EXAMPLES=OFF","-DLLAMA_OPENSSL=OFF",
  "-DCMAKE_C_COMPILER=cl","-DCMAKE_CXX_COMPILER=cl","-DLLAMA_BUILD_UI=OFF")
cmake -S $src -B $build @cfg
if ($LASTEXITCODE) { throw "Configure failed" }
cmake --build $build --target test-backend-ops --parallel 1
if ($LASTEXITCODE) { throw "Build failed" }
$exe = Join-Path $build "bin/test-backend-ops.exe"
```

Use a clean disposable shell without inherited GGML or HALO switches. Start [ADLX and Windows monitoring](../../../../../../docs/GPU-MONITORING.md) for **each** probe. Preserve raw logs and exit codes. Run the following block separately for `scores-off`, `scores-on`, `graph-off` and `graph-on`, in order. Set `$id` to the next label each time. Keep the same executable and driver.

```powershell
$id = "scores-off"
$env:GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM = "1"
$env:GGML_VK_SPARSE_TOPK = "1"
$env:GGML_VK_ROWS_PAIR_MIN = "8191"
$env:GGML_VK_ROWS_DIRECT = "1"
$env:GGML_VK_TINY_TILES = "1"
$env:GGML_VK_INDEXER_GATHER = "1"
$out = Join-Path $build $id
if (Test-Path $out) { throw "Need a fresh output directory" }
New-Item -ItemType Directory -Path $out | Out-Null
try {
    if ($id.EndsWith("-on")) { $env:GGML_VK_GATHER_HEADS = "1" }
    $op = "POOLED_DECODE"
    if ($id.StartsWith("scores-")) {
        $env:HALO_GATHER_HEADS = "1"
        $env:HALO_HEADS_SCORES = $out
        $op = "GATHER_HEADS"
    } else { $env:HALO_POOLED_DECODE = "1" }
    if ($id.StartsWith("timing")) {
        $filter = python -IB verify.py --variant $variant --filter
        if ($LASTEXITCODE) { throw "Filter failed" }
        & $exe perf -b Vulkan0 -o $op -p $filter -j 1 > "$out/stdout" 2> "$out/trace"
    } else {
        $env:GGML_VK_INDEXER_TRACE = "1"
        & $exe test -b Vulkan0 -o $op -j 1 > "$out/stdout" 2> "$out/trace"
    }
    if ($LASTEXITCODE) { throw "Probe failed" }
} finally {
    $env:GGML_VK_GATHER_HEADS = $env:GGML_VK_INDEXER_TRACE = $null
    $env:HALO_GATHER_HEADS = $env:HALO_HEADS_SCORES = $env:HALO_POOLED_DECODE = $null
}
```

Before timing, require all four tests to pass, check coverage and verify the files.

```powershell
python -IB verify.py --variant $variant --compare "$build/scores-off" "$build/scores-on" --traces `
    "$build/scores-off/trace" "$build/scores-on/trace" "$build/graph-off/trace" "$build/graph-on/trace"
if ($LASTEXITCODE) { throw "Stop before timing" }
```

Repeat the probe block for `timing1-off`, `timing2-on`, `timing3-on` and `timing4-off`. Use the marked intervals after warmup, at least 6.5 seconds per shape. Keep interrupted runs separate and repeat the full matched series if any timing fails coverage.
