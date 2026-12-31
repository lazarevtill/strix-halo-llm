# Pooled decode graph on Radeon 8060S

A single long query took **80.4% less time** with the guarded gather build. The reduction was **75.1%** with a second, short query and **62.5%** with four uneven histories. The second query still raised the candidate's graph latency from 339 to 460 µs. More work fits in each invocation, and each waiting query sees that invocation's latency.

This synthetic Vulkan test times a compressed key gather, scoring, top-512 selection, row packing, indexed attention and synchronization together. It excludes host cache maintenance, request scheduling and all other layers. Graph latency cannot predict application tokens per second.

## All 11 layouts

Each number is the arithmetic mean of two independent process measurements, rounded to two decimals. Time change uses the original precision. The order was control, candidate, candidate, control. The [44 measurements](timings.csv) include repetitions, exact time windows and matched sensor counts. Two samples per arm provide a directional comparison with limited evidence about variability.

| Pooled columns | Queries | Histories | Control µs | Candidate µs | Time change |
| ---: | ---: | --- | ---: | ---: | ---: |
| 8,192 | 1 | Balanced | 115.94 | 95.03 | -18.0% |
| 250,112 | 1 | Balanced | 1,729.58 | 338.76 | -80.4% |
| 8,192 | 2 | Balanced | 132.92 | 106.99 | -19.5% |
| 250,112 | 2 | Balanced | 1,852.46 | 459.81 | -75.2% |
| 250,432 | 2 | Uneven | 1,846.98 | 459.56 | -75.1% |
| 8,192 | 3 | Balanced | 138.79 | 116.48 | -16.1% |
| 250,112 | 3 | Balanced | 1,915.64 | 643.81 | -66.4% |
| 250,752 | 3 | Uneven | 1,980.18 | 649.80 | -67.2% |
| 8,192 | 4 | Balanced | 139.13 | 118.94 | -14.5% |
| 250,112 | 4 | Balanced | 2,019.72 | 758.16 | -62.5% |
| 251,072 | 4 | Uneven | 2,038.28 | 763.58 | -62.5% |

The balanced cases partition a fixed pool. The uneven cases keep 250,103 live pools for the first query and add 320 per extra query. Four cells occupy each pool. The unpooled tails have 3, 0, 1 and 2 cells in query order. The first query therefore sees 1,000,415 cells and the second sees 1,280 in the uneven two-query case. Nine columns are globally masked. Each query has its own visible interval, four 128-wide query heads, one shared KV head and 2,304 selected or padded row positions. [Exact boundaries and counts](runs.json) are under "layouts".

## What changed

The control uses the four-patch Vulkan library. The candidate uses the seven-patch library with direct scoring enabled. Both use the same executable and remaining libraries. This comparison measures the combined build and switch change. It cannot isolate the switch alone. The separate [masked top-k experiment](../topk-masked/README.md) is outside this patch stack.

Each build passed 11 comparisons against the CPU, giving [22 checks](checks.csv) in total. Each backend must match the generated scores exactly, including masked columns, and match an independent sorted multiset of live cell indices, partial tails and padding. A short query has fewer than 512 valid pools, so masked ties can change the location of holes. The final attention output must meet a normalized squared error limit of 0.0005 for each query. The fixture reports pass or fail. The candidate's gather trace records each width once per thread and does not prove dispatch separately for every layout.

The capture includes 164 [ADLX samples](adlx.csv) and 146 [Windows memory samples](memory.csv), with 149 and 134 respectively inside the six run windows. Each timing block has at least two readings from each collector. ADLX measures the whole adapter, including background work. Blank memory fields denote missing observations. Memory units are bytes except page rates. The metadata records counts of other GPU applications without application names.

## Reproduce on Windows x64

Run `python verify.py` in this folder with Python 3.10 or later to check the published snapshot. Keep the sibling benchmarks in place. The script verifies source and table checksums, both binary sets, layout coverage, dispatch markers, timestamps and sensor coverage.

For a fresh build, use the [Windows prerequisites](../../README.md#build-the-guarded-gather-and-cpu-changes) and an x64 developer PowerShell with MSVC, Ninja, CMake, Git and the Vulkan SDK. Use two new sibling copies of `scripts/windows/halo-fair` named `control` and `candidate`. Start in their parent directory. The pinned revision and eight patches are listed in [runs.json](runs.json). The first four give the control, the first seven give the candidate, and only [pooled-decode.patch](pooled-decode.patch) follows the seventh.

```powershell
$ErrorActionPreference = "Stop"
$cfg = @("-G","Ninja","-DCMAKE_BUILD_TYPE=Release","-DGGML_VULKAN=ON","-DGGML_NATIVE=ON",
  "-DLLAMA_BUILD_TESTS=ON","-DLLAMA_BUILD_EXAMPLES=OFF","-DLLAMA_OPENSSL=OFF",
  "-DCMAKE_C_COMPILER=cl","-DCMAKE_CXX_COMPILER=cl","-DLLAMA_BUILD_NUMBER=13733",
  "-DLLAMA_BUILD_COMMIT=fa786e7e-halo-uma","-DLLAMA_BUILD_UI=OFF")
foreach ($arm in "control","candidate") {
    Push-Location $arm
    try {
        $stack = if ($arm -eq "control") { "experimental" } else { "gather" }
        .\build.cmd $stack prepare
        if ($LASTEXITCODE) { throw "Unexpected source tree" }
        if ($arm -eq "candidate") {
            git -C src apply --index --whitespace=error-all ../experimental/bench/pooled-decode/pooled-decode.patch
            if ($LASTEXITCODE) { throw "Fixture patch failed" }
            if ((git -C src write-tree) -ne "1cd3fd6104356054321a79f60de145821f1e9ad0") { throw "Fixture tree mismatch" }
        }
        cmake -S src -B build @cfg
        if ($LASTEXITCODE) { throw "Configure failed" }
        $target = if ($arm -eq "control") { "ggml-vulkan" } else { "test-backend-ops" }
        cmake --build build --target $target
        if ($LASTEXITCODE) { throw "Build failed" }
    } finally { Pop-Location }
}
$bin = ".\candidate\build\bin"
New-Item -ItemType Directory -Path .\probe-control
foreach ($file in "test-backend-ops.exe","ggml.dll","ggml-base.dll","ggml-cpu.dll") {
    Copy-Item -LiteralPath (Join-Path $bin $file) -Destination .\probe-control
}
Copy-Item -LiteralPath .\control\build\bin\ggml-vulkan.dll -Destination .\probe-control
```

Repeat the following block for each run key in order. Use a clean process environment without inherited GGML or HALO settings. Follow the [ADLX and Windows collection procedure](../../../../../../docs/GPU-MONITORING.md) for each run. Both tests must pass before timings. Check for width traces 1 through 4 on the candidate test only. Each timed block follows a warmup and executes the complete graph once per repetition for at least 6.5 seconds.

```powershell
$meta = Get-Content -Raw .\candidate\experimental\bench\pooled-decode\runs.json | ConvertFrom-Json
$filter = "^(" + ($meta.layouts.PSObject.Properties.Name -join "|") + ")$"
$id = "test-01-control"  # Then test-02-candidate, perf-03-control, perf-04-candidate, perf-05-candidate, perf-06-control
$r = $meta.runs.$id
$folder = if ($r.arm -eq "control") { ".\probe-control" } else { ".\candidate\build\bin" }
$probe = Join-Path $folder "test-backend-ops.exe"
try {
    foreach ($v in $r.env.PSObject.Properties) { [Environment]::SetEnvironmentVariable($v.Name, $v.Value, "Process") }
    & $probe $r.mode -b Vulkan0 -o POOLED_DECODE -p $filter -j 1
    if ($LASTEXITCODE) { throw "Probe failed" }
} finally {
    foreach ($v in $r.env.PSObject.Properties) { [Environment]::SetEnvironmentVariable($v.Name, $null, "Process") }
}
```
