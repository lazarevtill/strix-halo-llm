# Can a larger table still reuse repeated scoring rows?

This benchmark uses a synthetic 4,194,304-row packed table. It measures the scorer alone and a connected graph from row gathering through selected-row attention. No weights, inference server, sampler or tokenizer are needed.

The earlier [row reuse probe](../gather-reuse/README.md) required more than `rows / 4 + 64` keys. At this capacity that is greater than 1,048,640, the upper limit for the tiled path. The old probe could never activate here. The [new patch](full-table.patch) drops both capacity tests and reads the current physical row IDs. A missing anchor falls back to independent work. A successful anchor only proposes a cut. Every reused output still requires equal valid IDs and its own mask. The recorded commands retain no overlap decision across changed inputs.

The shader checks the centre first for four lanes and the first third for three. The early disjoint exit and the capacity change are bundled. This experiment cannot separate their effects. The route trace proves which shader ran. It does not count successful ID matches inside the shader.

## What changed in the measurements

The archive contains 30 monitored processes including six correctness checks.
- Connected graph timing windows cover 25 comparisons, 13 faster in both orders, 4 slower in both, 8 mixed or tied.
- Direct scorer timing windows cover 20 comparisons, 11 faster in both orders, 1 slower in both, 8 mixed or tied.
Each row is a separate matched comparison. Several suites repeat a shape, so these counts do not measure independent workloads.

The table gives both signed time savings. A positive number means less elapsed time. The gap is the absolute difference in percentage points. [Summary CSV](summary.csv) includes all four costs and same-arm changes. [Raw timing windows](timings.csv) give repetitions and coverage. [Correctness records](checks.csv) show the routes observed in separate tests.

| Group | Baseline | Keys | Width | Mode | Layout | First pair | Reverse pair | Gap |
|---|---|---:|---:|---:|---|---:|---:|---:|
| priority | tiled | 1000064 | 4 | 0 | shared | +15.73% | +16.35% | 0.62 |
| priority | tiled | 65600 | 4 | 0 | shared | -0.44% | +5.93% | 6.37 |
| priority | tiled | 65664 | 4 | 1 | split | -3.90% | +3.22% | 7.12 |
| priority | tiled | 135232 | 4 | 0 | shared | +7.69% | +2.85% | 4.84 |
| priority | tiled | 135296 | 4 | 1 | split | -0.08% | +2.22% | 2.30 |
| priority | tiled | 250176 | 4 | 1 | split | +0.03% | +0.82% | 0.80 |
| compact | tiled | 32832 | 2 | 0 | shared | +2.16% | +5.47% | 3.31 |
| compact | tiled | 32896 | 2 | 1 | split | +1.06% | -4.79% | 5.86 |
| compact | tiled | 49216 | 3 | 0 | shared | +8.46% | +2.51% | 5.95 |
| compact | tiled | 49280 | 3 | 1 | split | -1.30% | -4.44% | 3.13 |
| compact | tiled | 65600 | 4 | 0 | shared | +4.34% | +10.35% | 6.01 |
| compact | tiled | 65664 | 4 | 1 | split | -1.75% | -3.58% | 1.82 |
| larger | tiled | 67648 | 2 | 0 | shared | -11.74% | +1.22% | 12.95 |
| larger | tiled | 67712 | 2 | 1 | split | -0.68% | -8.34% | 7.66 |
| larger | tiled | 101440 | 3 | 0 | shared | +9.55% | +6.30% | 3.24 |
| larger | tiled | 101504 | 3 | 1 | split | -1.42% | +0.50% | 1.92 |
| larger | tiled | 135232 | 4 | 0 | shared | +9.52% | +7.67% | 1.85 |
| larger | tiled | 135296 | 4 | 1 | split | +0.12% | -4.28% | 4.40 |
| picks | base | 8192 | 2 | 0 | disjoint | +3.93% | -8.94% | 12.87 |
| picks | base | 250112 | 1 | 0 | disjoint | +4.34% | -3.12% | 7.46 |
| picks | base | 500032 | 2 | 0 | disjoint | +0.00% | -1.36% | 1.36 |
| picks | base | 500864 | 4 | 0 | disjoint | +12.84% | +11.17% | 1.68 |
| picks | base | 750016 | 3 | 0 | disjoint | +14.34% | +13.34% | 1.00 |
| picks | base | 1000064 | 4 | 0 | disjoint | +13.66% | +13.49% | 0.17 |
| picks | base | 65537 | 2 | 11 | replay-fixture | +7.38% | +7.64% | 0.26 |
| picks | base | 65599 | 4 | 11 | replay-fixture | +26.63% | +27.29% | 0.66 |
| picks | base | 500034 | 2 | 12 | high-disjoint | +1.83% | -0.03% | 1.87 |
| picks | base | 1000063 | 4 | 12 | high-disjoint | +12.66% | +9.64% | 3.02 |
| uncached | base | 8192 | 2 | 0 | disjoint | -0.41% | +5.23% | 5.64 |
| uncached | base | 250112 | 1 | 0 | disjoint | -0.90% | -1.92% | 1.03 |
| uncached | base | 500032 | 2 | 0 | disjoint | +0.50% | -0.95% | 1.46 |
| uncached | base | 500864 | 4 | 0 | disjoint | +8.72% | +9.84% | 1.11 |
| uncached | base | 750016 | 3 | 0 | disjoint | +12.56% | +12.22% | 0.33 |
| uncached | base | 1000064 | 4 | 0 | disjoint | +11.32% | +14.02% | 2.70 |
| uncached | base | 65537 | 2 | 11 | replay-fixture | +4.67% | -1.35% | 6.01 |
| uncached | base | 65599 | 4 | 11 | replay-fixture | +25.62% | +19.46% | 6.16 |
| uncached | base | 500034 | 2 | 12 | high-disjoint | +0.61% | -2.07% | 2.68 |
| uncached | base | 1000063 | 4 | 12 | high-disjoint | +13.82% | +8.74% | 5.08 |
| stress | base | 250432 | 2 | 1 | split | -5.73% | -3.11% | 2.62 |
| stress | base | 312512 | 2 | 1 | shared-skew | -6.78% | +0.00% | 6.79 |
| stress | base | 500032 | 2 | 0 | shared | +10.42% | +11.54% | 1.12 |
| stress | base | 500864 | 4 | 1 | two-forks | +17.50% | +17.11% | 0.39 |
| stress | base | 750016 | 3 | 0 | shared | +23.78% | +23.73% | 0.05 |
| stress | base | 1000064 | 4 | 0 | shared | +24.17% | +23.21% | 0.96 |
| stress | base | 250176 | 4 | 1 | split | +5.38% | +5.08% | 0.30 |

Within the process intervals there are 643 [ADLX](adlx.csv) and 597 [Windows](memory.csv) samples. The raw export keeps pre-start and drain samples. 1 ADLX readings arrived after their coverage snapshot, at least one second past the end. They contribute nothing to in-window counts. The verifier rejects bad statuses or duplicate clocks anywhere in each stream.

## How to read the results

Each row compares A against B in A, B, B, A order. B enables ID reuse. The first pair uses `100 * (1 - B1/A1)`, the reverse pair uses `100 * (1 - B2/A2)`. The middle estimate averages those two percentages. The CSV also records both within-arm drifts and slopes using each interval's midpoint. A mixed sign is inconclusive. Two orders give no reliable confidence interval. Compare only matching shapes and baselines.

- **base** enables the fused gather with ordinary scoring when eligible.
- **tiled** adds four-head staging. This control isolates the incremental effect of reuse.
- **reuse** adds the new ID probe to tiling. The base comparison includes both changes. Below 32,768 or above 1,048,640 keys, or for one query, eligible gathers use ordinary scoring. Ineligible layouts follow the unfused path.
- **priority**, **compact** and **larger** use the tiled baseline. **stress**, **picks** and **uncached** use the base baseline.
- **picks** and **uncached** time only standalone scoring. The latter disables command replay. It does not flush a hardware cache. Other groups leave ordinary replay enabled. Correctness traces are separate. Timing runs do not count replay hits.
- **compact** and **larger** cover two through four lanes with nominal full-pool lengths of 65,536 and 135,168 cells per lane. Shared controls retain 192 private pools per lane. Split controls add 64 active pools overall and shift one boundary. They are separate workloads. The skewed four-lane case shares only between the first two forks.
- The connected test scores a 128-value view of the 256-value rows in a 768 MiB packed table. The physical attention data stay compact. The graph includes selection of 512 pools, cell expansion, masks, tail handling, attention, submission and synchronization. Keys count logical columns including padding, not a per-user context size.

The three scorer checks each include 19 CPU comparisons and 34 saved float arrays including changed inputs. Pass 0 warms, 1 captures and 2 through 5 must replay. The last pass restores the original outputs. The verifier compares every saved byte with the tiled control and checks five distinct input outcomes. Separate connected controls check 21 shapes per arm, exact scores and selected live row multisets including padding, and worst-query attention NMSE at most 0.0005. Timings do not measure full decoding rate or client latency.

## Verify and rebuild on Windows

Run `python -IB verify.py` here. With data present, `python -IB verify.py --coverage` lists counts, first delay, last delay and maximum gap in seconds for each interval. A dash means only one reading. The verifier depends on the adjacent [gather-reuse verifier](../gather-reuse/verify.py) and [sensor reader](../gather-heads/sensors.py). The manifest pins the normalized source files, synthetic toolchain artifacts and exported tables.

Start with a clean copy of the Windows build kit, Visual Studio x64 developer PowerShell, Vulkan SDK, Python 3.10+, CMake and Ninja. Use the probe variant only. The following steps stop if the expected source differs.

```powershell
$ErrorActionPreference = "Stop"
$kit = (Resolve-Path ../../..).Path
$src = Join-Path $kit src
$build = Join-Path $kit build-full-table
if ((Test-Path $src) -or (Test-Path $build)) { throw "Fresh paths required" }
& (Join-Path $kit build.cmd) gather prepare
if ($LASTEXITCODE) { throw "Preparation failed" }
foreach ($part in @("../pooled-decode/pooled-decode.patch", "../gather-heads/heads.patch",
                    "../gather-heads/fixture.patch", "../gather-heads/wide.patch",
                    "../gather-reuse/replay.patch", "../gather-reuse/probe.patch")) {
    git -C $src apply --index --whitespace=error-all (Resolve-Path $part).Path
    if ($LASTEXITCODE) { throw "Prerequisite failed" }
}
python -IB verify.py --before $src
if ($LASTEXITCODE) { throw "Wrong baseline" }
git -C $src apply --index --whitespace=error-all (Resolve-Path full-table.patch).Path
if ($LASTEXITCODE) { throw "Patch failed" }
python -IB verify.py --source $src
if ($LASTEXITCODE) { throw "Source mismatch" }
$cfg = @("-G","Ninja","-DCMAKE_BUILD_TYPE=Release","-DGGML_VULKAN=ON","-DGGML_NATIVE=ON",
         "-DLLAMA_BUILD_TESTS=ON","-DLLAMA_BUILD_EXAMPLES=OFF","-DLLAMA_OPENSSL=OFF",
         "-DCMAKE_C_COMPILER=cl","-DCMAKE_CXX_COMPILER=cl","-DLLAMA_BUILD_UI=OFF")
cmake -S $src -B $build @cfg
if ($LASTEXITCODE) { throw "Configuration failed" }
cmake --build $build --target test-backend-ops --parallel 1
if ($LASTEXITCODE) { throw "Build failed" }
$exe = Join-Path $build "bin/test-backend-ops.exe"
```

## Run paired controls

Follow [GPU monitoring](../../../../../../docs/GPU-MONITORING.md) for every attempt. Start and validate ADLX plus Windows counters for each process. Save raw UTC timestamps, sensor status, clocks, power, utilization, temperature, memory, paging, collector versions, competing workloads and exit status. Use one visible adapter, one executable and one driver throughout. Keep more than 6.5 GiB free on entry and 4 GiB during each interval. Reject stale or missing telemetry. ADLX is adapter-wide. The memory table includes anonymous counts of other processes and allocations. Empty allocation counters are unavailable observations.

Use a clean PowerShell session. The function below runs one probe per call. It does not start monitoring. Review sensor coverage after each call before continuing.

```powershell
function Invoke-FullTableCase {
    param([string]$Case)
    if ($Case -cnotmatch '^(scores|graph|(?:priority|compact|larger|stress|picks|uncached)[1-4])-(base|tiled|reuse)$') {
        throw "Unknown case"
    }
    $arm = $Matches[2]
    $group = $Matches[1] -replace '[1-4]$',''
    if (Get-ChildItem Env: | Where-Object { $_.Name -match '^(GGML_|HALO_|VK_)' }) { throw "Inherited options" }
    $out = Join-Path $build $Case
    if (Test-Path $out) { throw "Choose a fresh output" }
    New-Item -ItemType Directory -Path $out | Out-Null
    try {
        $env:GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM = "1"
        $env:GGML_VK_SPARSE_TOPK = "1"
        $env:GGML_VK_ROWS_PAIR_MIN = "8191"
        $env:GGML_VK_ROWS_DIRECT = "1"
        $env:GGML_VK_TINY_TILES = "1"
        $env:GGML_VK_INDEXER_GATHER = "1"
        if ($arm -ne "base") { $env:GGML_VK_GATHER_HEADS = "1" }
        if ($arm -eq "reuse") { $env:GGML_VK_GATHER_MIRROR = "1" }
        if ($group -eq "uncached") { $env:GGML_VK_DISABLE_GRAPH_REPLAY = "1" }
        if ($group -in @("scores","picks","uncached")) {
            $op = "GATHER_HEADS"
            $env:HALO_GATHER_HEADS = "1"
        } else {
            $op = "POOLED_DECODE"
            $env:HALO_POOLED_DECODE = "1"
        }
        if ($group -eq "scores") {
            $env:HALO_HEADS_SCORES = $out
            $env:HALO_MIRROR_REPLAY_TRACE = "1"
        }
        if ($group -in @("scores","graph")) {
            $env:GGML_VK_INDEXER_TRACE = "1"
            & $exe test -b Vulkan0 -o $op -j 1 > "$out/stdout" 2> "$out/trace"
        } else {
            $pattern = python -IB verify.py --filter $group
            if ($LASTEXITCODE) { throw "Missing filter" }
            & $exe perf -b Vulkan0 -o $op -p $pattern -j 1 > "$out/stdout" 2> "$out/trace"
        }
        if ($LASTEXITCODE) { throw "Probe failed" }
    } finally {
        $env:GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM = $env:GGML_VK_SPARSE_TOPK = $null
        $env:GGML_VK_ROWS_PAIR_MIN = $env:GGML_VK_ROWS_DIRECT = $null
        $env:GGML_VK_TINY_TILES = $env:GGML_VK_INDEXER_GATHER = $null
        $env:GGML_VK_GATHER_HEADS = $env:GGML_VK_GATHER_MIRROR = $null
        $env:GGML_VK_DISABLE_GRAPH_REPLAY = $env:GGML_VK_INDEXER_TRACE = $null
        $env:HALO_GATHER_HEADS = $env:HALO_POOLED_DECODE = $null
        $env:HALO_HEADS_SCORES = $env:HALO_MIRROR_REPLAY_TRACE = $null
    }
}
```

Use these six jobs in order, with separate monitored windows.

```powershell
Invoke-FullTableCase scores-tiled
Invoke-FullTableCase scores-reuse
Invoke-FullTableCase graph-tiled
Invoke-FullTableCase graph-reuse
Invoke-FullTableCase scores-base
Invoke-FullTableCase graph-base
python -IB verify.py --controls $build
if ($LASTEXITCODE) { throw "Control mismatch" }
```

After the controls and their telemetry pass, run each timing arm separately without tracing. For compact and larger substitute the group name in the first sequence. For stress and uncached substitute it in the second sequence. Use the same background workload and require uninterrupted, non-overlapping runs with unchanged request counters. Keep at least 6.5 seconds of measured repetitions per shape and two valid readings per collector per shape. Discard the entire group on interruption.

```powershell
Invoke-FullTableCase priority1-tiled
Invoke-FullTableCase priority2-reuse
Invoke-FullTableCase priority3-reuse
Invoke-FullTableCase priority4-tiled

Invoke-FullTableCase picks1-base
Invoke-FullTableCase picks2-reuse
Invoke-FullTableCase picks3-reuse
Invoke-FullTableCase picks4-base
```
