# When repeated rows help Vulkan scoring

**These results apply to smaller synthetic backing tables only.** In these Windows Radeon 8060S runs the bounded probe saved +10.77% to +17.59% on the three balanced shared-prefix graphs. On disjoint direct inputs, its signed time savings ranged from -3.56% to -1.58%. All percentages below compare each candidate with its own four-head baseline on the same executable. Neither experiment changes a server default.

Each timing set contains four consecutive qualifying runs in off, on, on, off order. The exporter excludes interrupted runs and split pairs. Within each four-run set it checked the same observed service process and unchanged cumulative activity counters, including the boundaries between runs. Sensors cover each measured window separately. There is no continuous hardware trace between processes.

## How the two approaches differ

The [wide gather experiment](../gather-heads/README.md) scores logical columns against packed keys. When different histories share a physical prefix, multiple columns can name the same row. An equal prompt string alone gives no guarantee of shared storage.

- [Search](search.patch) finds possible repeated ranges with workgroup minimum reductions. It uses four barriers in the compiled shader. Its shared-memory check includes the extra scratch for row links.
- [Probe](probe.patch) proposes starts from a few ID reads near equal partitions and checks both ends of a 64-column anchor. It uses one barrier. It omits the extra path at width two when `8 * keys < 3 * backing_rows`. The uneven 312,512-key pair takes this fallback.
- Both require 2 to 4 queries, 32,768 to 1,048,640 logical pooled columns, and more logical columns than `floor(backing_rows / 4) + 64` for the extra path. The existing fused-gather checks still apply. The hints only select candidates. Delegation requires matching valid row IDs at the exact positions, with unique ownership and the destination's own mask. Changed IDs are reread on each replay.

## Why a larger table can hide both paths

The backing row count is the full packed tensor view `k->ne[1]`. Visible row IDs, active pools and prompt lengths can be much smaller. For **4,194,304 backing rows**, the calculation gives `floor(4,194,304 / 4) + 64 = 1,048,640`. Reuse needs a key count **strictly above** 1,048,640. The head kernel stops **at** 1,048,640. The two conditions never overlap, even with four identical histories. The same contradiction holds for every larger table.

Within the head range, these two patches therefore keep the ordinary four-head path at that capacity. Above the cap they fall back to the stock gather when fusion is available. These experiments use smaller synthetic tables. They cannot predict a reuse speedup at full capacity. The offline verifier checks the threshold, the adjacent smaller-table case and the extra pair restriction.

## Connected graph

Each row times gather, four-head scoring, top-512 selection, row packing, indexed attention and synchronization. The uneven pair has a shorter second history. The uneven group of four has two long and two short histories. The three balanced graphs share a long prefix with a separate suffix. Keys count logical columns across participating queries. A route receipt identifies the selected shader. It cannot tell how many scores were reused.

| Variant | Keys | Queries | Layout | Enabled route | Off 1 us | On 1 us | On 2 us | Off 2 us | Saved 1 | Saved 2 |
|---|---:|---:|---|---|---:|---:|---:|---:|---:|---:|
| search | 8,192 | 2 | short | stock | 89.04 | 89.69 | 88.56 | 89.05 | -0.73% | +0.55% |
| search | 312,512 | 2 | uneven | reuse | 524.90 | 551.27 | 555.32 | 521.28 | -5.02% | -6.53% |
| search | 500,032 | 2 | even | reuse | 791.81 | 724.70 | 727.57 | 787.70 | +8.48% | +7.63% |
| search | 500,864 | 4 | uneven | reuse | 1263.57 | 1189.37 | 1192.11 | 1262.35 | +5.87% | +5.56% |
| search | 750,016 | 3 | even | reuse | 1488.99 | 1342.79 | 1296.37 | 1489.23 | +9.82% | +12.95% |
| search | 1,000,064 | 4 | even | reuse | 2312.78 | 2099.14 | 2108.29 | 2312.11 | +9.24% | +8.82% |
| probe | 8,192 | 2 | short | stock | 99.10 | 97.17 | 99.31 | 93.49 | +1.95% | -6.23% |
| probe | 312,512 | 2 | uneven | heads | 539.32 | 543.11 | 531.36 | 529.89 | -0.70% | -0.28% |
| probe | 500,032 | 2 | even | reuse | 810.77 | 721.30 | 719.31 | 803.77 | +11.04% | +10.51% |
| probe | 500,864 | 4 | uneven | reuse | 1319.19 | 1136.95 | 1181.24 | 1274.01 | +13.81% | +7.28% |
| probe | 750,016 | 3 | even | reuse | 1534.62 | 1245.46 | 1285.86 | 1496.28 | +18.84% | +14.06% |
| probe | 1,000,064 | 4 | even | reuse | 2386.07 | 1928.95 | 1960.41 | 2334.63 | +19.16% | +16.03% |

## Scorer alone

Mode 0 wraps its large row table at 262,144 physical pools, away from the proposed partition starts. Mode 11 times a shared input. Mode 12 assigns a distinct row to every column. The short pair and single query exercise the stock route in both arms.

| Variant | Keys | Queries | Mode | Enabled route | Off 1 us | On 1 us | On 2 us | Off 2 us | Saved 1 | Saved 2 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| search | 8,192 | 2 | 0 | stock | 55.25 | 56.07 | 54.47 | 53.83 | -1.48% | -1.19% |
| search | 250,112 | 1 | 0 | stock | 236.56 | 239.35 | 236.47 | 236.09 | -1.18% | -0.16% |
| search | 500,032 | 2 | 0 | reuse | 440.76 | 516.70 | 519.31 | 435.78 | -17.23% | -19.17% |
| search | 500,864 | 4 | 0 | reuse | 610.88 | 695.27 | 704.51 | 615.49 | -13.81% | -14.46% |
| search | 750,016 | 3 | 0 | reuse | 806.79 | 928.58 | 922.65 | 817.99 | -15.10% | -12.79% |
| search | 1,000,064 | 4 | 0 | reuse | 1142.66 | 1379.06 | 1406.85 | 1145.55 | -20.69% | -22.81% |
| search | 65,537 | 2 | 11 | reuse | 95.52 | 98.02 | 99.56 | 96.68 | -2.62% | -2.98% |
| search | 65,599 | 4 | 11 | reuse | 110.52 | 98.90 | 105.55 | 111.77 | +10.51% | +5.57% |
| search | 500,034 | 2 | 12 | reuse | 586.22 | 637.38 | 649.82 | 590.03 | -8.73% | -10.13% |
| search | 1,000,063 | 4 | 12 | reuse | 1334.65 | 1479.73 | 1538.68 | 1326.73 | -10.87% | -15.98% |
| probe | 8,192 | 2 | 0 | stock | 57.13 | 60.03 | 60.79 | 59.18 | -5.08% | -2.72% |
| probe | 250,112 | 1 | 0 | stock | 231.83 | 237.10 | 240.05 | 236.16 | -2.27% | -1.65% |
| probe | 500,032 | 2 | 0 | reuse | 426.28 | 441.39 | 448.01 | 430.77 | -3.54% | -4.00% |
| probe | 500,864 | 4 | 0 | reuse | 616.65 | 638.93 | 628.85 | 607.68 | -3.61% | -3.48% |
| probe | 750,016 | 3 | 0 | reuse | 788.83 | 800.66 | 800.13 | 779.70 | -1.50% | -2.62% |
| probe | 1,000,064 | 4 | 0 | reuse | 1113.79 | 1180.39 | 1184.01 | 1129.81 | -5.98% | -4.80% |
| probe | 65,537 | 2 | 11 | reuse | 95.67 | 88.31 | 93.81 | 96.47 | +7.69% | +2.76% |
| probe | 65,599 | 4 | 11 | reuse | 111.30 | 95.63 | 96.81 | 110.54 | +14.08% | +12.42% |
| probe | 500,034 | 2 | 12 | reuse | 610.83 | 603.35 | 616.49 | 590.62 | +1.22% | -4.38% |
| probe | 1,000,063 | 4 | 12 | reuse | 1346.11 | 1384.08 | 1386.29 | 1329.02 | -2.82% | -4.31% |

Positive percentages mean less time. The first comparison is `100 * (1 - on1 / off1)`. The reverse pair uses On 2 and Off 2. [Summary](summary.csv) gives their two-value median and the two within-arm slopes in microseconds per elapsed minute. Each slope divides the change between the two costs by the distance between their interval midpoints. This measures observed drift, with too few points for a trend estimate. No cross-binary ratios, drift corrections, token rates or client latency claims follow from these samples.

## Evidence and limits

- [Control receipts](checks.csv) include 19 direct cases and eight connected graphs per arm. Mode 11 repeats five extra passes on each of three shapes. Each arm produced 34 score arrays, 121,416,640 bytes. The exporter compared every byte across arms. Initial and restored arrays matched, and the five distinct states produced different outputs. Class numbers are local to one shape. The equal-byte column is populated only for the direct comparison on the enabled arm.
- [Replay fixture](replay.patch) changes row IDs, visible ranges, masks and suffix ownership without rebuilding the graph. Pass 0 uses shared rows. Pass 1 separates them. Pass 2 shifts starts and includes holes. Pass 3 leaves false anchors. Pass 4 masks one entire query. Pass 5 restores pass 0. Each of passes 2 through 5 needs one preceding command-replay event. A further event after pass 5 belongs to the graph-copy check and is excluded from the pass count.
- Width five, a non-block row pitch and an intervening mask view must refuse fusion. The disjoint control and single-query fallback remain in the results. Direct CPU checks require exact mode 1 or normalized squared error at most 0.000001 elsewhere. Connected graphs require exact scores, the selected physical-row multiset including tails and padding, and per-query attention normalized squared error at most 0.0005.
- [Timings](timings.csv) retain 128 intervals in Unix microseconds and all repetition counts. [ADLX](adlx.csv) contains 506 raw, millisecond-stamped samples with return codes. [Windows](memory.csv) contains 442 readings with Unix seconds, bytes, CPU seconds and paging counters. Missing allocations stay blank. The full traces include observations outside timing windows. Each timing window needs at least two readings from each sampler and a GPU memory reading. Each edge must have coverage within five seconds and gaps cannot exceed ten seconds. Controls can have a single reading.
- [Provenance](manifest.json) records driver, source, tool and collector digests, timestamps and sample counts. ADLX covers the entire adapter. Windows recorded 10 to 11 other process entries and 10 to 11 other allocations over 100 MiB per sample. The counts cannot assign GPU usage to one job. Avoid interpreting Task Manager utilization as compute load.

## Verify the archive

Keep this directory beside `gather-heads`. Run `python -IB verify.py` with Python 3.10 or newer. Add `--coverage` for counts, leading and trailing offsets and maximum internal gaps. Private process identities and service counters are omitted. The series entry is an exporter attestation. The offline check verifies archived receipts, arm order, routes, comparator, timing bounds, sensor coverage and summary arithmetic. The raw score arrays stay outside this small packet. The fresh-controls command below compares newly generated arrays.

## Reproduce each variant

Use a fresh checkout for each variant. Start here in a clean x64 Visual Studio developer PowerShell with Git, Python, CMake, Ninja and the Vulkan SDK. The [base recipe](../../../README.md) prepares the seven-patch gather tree at [b13733](https://github.com/ggml-org/llama.cpp/commit/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c). This test uses the wide four-head baseline. Omit the separate width-three/four-only patch.

```powershell
$ErrorActionPreference = "Stop"
$variant = "search"  # Repeat from a fresh checkout with "probe"
if ($variant -notin @("search","probe")) { throw "Unknown variant" }
$base = (Resolve-Path ../../..).Path
$src = Join-Path $base src
$build = Join-Path $base "build-$variant"
if ((Test-Path $src) -or (Test-Path $build)) { throw "Fresh source and build required" }
if (Get-ChildItem Env: | Where-Object { $_.Name -match '^(GGML_|HALO_)' }) { throw "Inherited switches" }
& (Join-Path $base build.cmd) gather prepare
if ($LASTEXITCODE) { throw "Base failed" }
foreach ($file in @("../pooled-decode/pooled-decode.patch","../gather-heads/heads.patch",
                     "../gather-heads/fixture.patch","../gather-heads/wide.patch")) {
    git -C $src apply --index --whitespace=error-all (Resolve-Path $file).Path
    if ($LASTEXITCODE) { throw "Prerequisite failed" }
}
python -IB verify.py --before $src
if ($LASTEXITCODE) { throw "Unexpected wide source" }
foreach ($file in @("replay.patch","$variant.patch")) {
    git -C $src apply --index --whitespace=error-all (Resolve-Path $file).Path
    if ($LASTEXITCODE) { throw "Variant patch failed" }
}
python -IB verify.py --variant $variant --source $src
if ($LASTEXITCODE) { throw "Source mismatch" }
$cfg = @("-G","Ninja","-DCMAKE_BUILD_TYPE=Release","-DGGML_VULKAN=ON","-DGGML_NATIVE=ON",
         "-DLLAMA_BUILD_TESTS=ON","-DLLAMA_BUILD_EXAMPLES=OFF","-DLLAMA_OPENSSL=OFF",
         "-DCMAKE_C_COMPILER=cl","-DCMAKE_CXX_COMPILER=cl","-DLLAMA_BUILD_UI=OFF")
cmake -S $src -B $build @cfg
if ($LASTEXITCODE) { throw "Configure failed" }
cmake --build $build --target test-backend-ops --parallel 1
if ($LASTEXITCODE) { throw "Build failed" }
$exe = Join-Path $build "bin/test-backend-ops.exe"
```

Follow [GPU monitoring](../../../../../../docs/GPU-MONITORING.md) for every synthetic process below. Start and validate each pair of collectors independently. Retain the exit status and review each interval before accepting a result. Confirm the target adapter is Vulkan0. Keep the same executable, device and driver throughout each variant. The helper below launches only one synthetic probe per call.

```powershell
function Invoke-RowProbe {
    param([string]$JobName)
    if ($JobName -cnotmatch '^(scores|graph|focus[1-4]|picks[1-4])-(off|on)$') { throw "Unknown job" }
    $enabled = $Matches[2] -eq 'on'
    $group = $Matches[1] -replace '[1-4]$',''
    if (Get-ChildItem Env: | Where-Object { $_.Name -match '^(GGML_|HALO_)' }) { throw "Inherited switches" }
    $out = Join-Path $build $JobName
    if (Test-Path $out) { throw "Output exists" }
    New-Item -ItemType Directory -Path $out | Out-Null
    $env:GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM = "1"
    $env:GGML_VK_SPARSE_TOPK = "1"
    $env:GGML_VK_ROWS_PAIR_MIN = "8191"
    $env:GGML_VK_ROWS_DIRECT = "1"
    $env:GGML_VK_TINY_TILES = "1"
    $env:GGML_VK_INDEXER_GATHER = "1"
    $env:GGML_VK_GATHER_HEADS = "1"
    try {
        if ($enabled) { $env:GGML_VK_GATHER_MIRROR = "1" }
        if ($group -in @("scores","picks")) {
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
        if ($group -in @("focus","picks")) {
            $filter = python -IB verify.py --filter $group
            if ($LASTEXITCODE) { throw "Missing filter" }
            & $exe perf -b Vulkan0 -o $op -p $filter -j 1 > "$out/stdout" 2> "$out/trace"
        } else {
            $env:GGML_VK_INDEXER_TRACE = "1"
            & $exe test -b Vulkan0 -o $op -j 1 > "$out/stdout" 2> "$out/trace"
        }
        if ($LASTEXITCODE) { throw "Probe failed" }
    } finally {
        $env:GGML_VK_GATHER_MIRROR = $env:GGML_VK_INDEXER_TRACE = $null
        $env:GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM = $env:GGML_VK_SPARSE_TOPK = $null
        $env:GGML_VK_ROWS_PAIR_MIN = $env:GGML_VK_ROWS_DIRECT = $env:GGML_VK_TINY_TILES = $null
        $env:GGML_VK_INDEXER_GATHER = $env:GGML_VK_GATHER_HEADS = $null
        $env:HALO_GATHER_HEADS = $env:HALO_HEADS_SCORES = $null
        $env:HALO_MIRROR_REPLAY_TRACE = $env:HALO_POOLED_DECODE = $null
    }
}

Invoke-RowProbe scores-off
Invoke-RowProbe scores-on
Invoke-RowProbe graph-off
Invoke-RowProbe graph-on
python -IB verify.py --variant $variant --controls $build
if ($LASTEXITCODE) { throw "Stop before timing" }
```

After all four controls and their coverage pass, run each timed probe separately without tracing. Require six connected shapes or ten direct shapes per arm, at least 6.5 seconds of measured repetitions per shape, and a complete four-run sequence in each group. Discard the entire group after interruption. Keep the same observed service owner and check for unchanged request counters between arms when sharing a host.

```powershell
Invoke-RowProbe focus1-off
Invoke-RowProbe focus2-on
Invoke-RowProbe focus3-on
Invoke-RowProbe focus4-off
Invoke-RowProbe picks1-off
Invoke-RowProbe picks2-on
Invoke-RowProbe picks3-on
Invoke-RowProbe picks4-off
```
