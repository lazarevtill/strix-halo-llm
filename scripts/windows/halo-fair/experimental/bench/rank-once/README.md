# Rank each pick once during Vulkan row expansion

**Use this experiment when a trace shows 8 to 32 ungrouped query rows with the matching layout.** A four-client decode step with one row per client remains on the original path. Check row counts in the graph before choosing a patch. The number of connected users alone cannot predict a benefit.

The [patch](rank-once.patch) reduced the time for **all 14 eligible synthetic list and mask graphs** on Radeon 8060S in both measurement orders. Paired time reductions ranged from 10.97% to 40.96%. These graphs start with 512 picks already selected and end with the expanded row IDs and attention mask. The measurements exclude selection, attention, the rest of inference and network time. They cannot predict tokens per second.

## Why it helps

Each selected block contributes four cells. The original shader calculates a pick's rank separately for each output cell. The new shader gives each invocation one pick. It calculates the rank once and writes all four cells. Two workgroups of 256 invocations replace nine groups per row and output. The first group also writes three extra cells and 253 padding entries. This saves comparisons but exposes fewer groups for parallel execution.

The opt-in route requires the proprietary AMD driver on an RDNA 3 unified memory device, 512 picks, 512 to 1,048,640 score columns, four cells per block and a 2,304-cell output row. It checks input dimensions, types, strides, score presence and output layout. Only the I32 list and F16 mask can take the new route. The F32 mask and grouped paths retain their original shaders. Leave `GGML_VK_ROWS_RANK_ONCE` unset to keep the original dispatch.

## Two comparisons per shape

Read the columns in execution order. Each time column gives elapsed microseconds per complete two-output graph. A negative change means less time. The first change compares the first two runs and the second compares the last two, using `100 × (on / off − 1)`. Both runs use the same executable and library. Two pairs show variation but give no confidence interval.

| Score columns | Rows | New route | Off 1 µs | On 1 µs | On 2 µs | Off 2 µs | Change 1 | Change 2 |
|---:|---:|---|---:|---:|---:|---:|---:|---:|
| 8,192 | 8 | List and mask | 59.220 | 46.845 | 50.910 | 61.847 | -20.90% | -17.68% |
| 8,192 | 12 | List and mask | 72.785 | 55.742 | 50.795 | 71.969 | -23.42% | -29.42% |
| 8,192 | 16 | List and mask | 73.781 | 53.514 | 52.441 | 76.294 | -27.47% | -31.26% |
| 8,192 | 24 | List and mask | 86.049 | 66.748 | 66.399 | 83.858 | -22.43% | -20.82% |
| 8,192 | 32 | List and mask | 94.756 | 71.810 | 73.597 | 96.691 | -24.22% | -23.88% |
| 33,856 | 8 | List and mask | 57.955 | 45.369 | 47.921 | 53.826 | -21.72% | -10.97% |
| 33,856 | 12 | List and mask | 72.071 | 48.653 | 47.763 | 74.681 | -32.49% | -36.04% |
| 33,856 | 16 | List and mask | 71.193 | 51.566 | 53.614 | 74.017 | -27.57% | -27.57% |
| 33,856 | 24 | List and mask | 88.658 | 59.213 | 52.367 | 88.690 | -33.21% | -40.96% |
| 33,856 | 32 | List and mask | 88.064 | 67.239 | 70.751 | 94.708 | -23.65% | -25.30% |
| 262,208 | 8 | List and mask | 58.148 | 47.058 | 44.965 | 54.109 | -19.07% | -16.90% |
| 524,352 | 16 | List and mask | 73.141 | 49.481 | 53.553 | 76.470 | -32.35% | -29.97% |
| 524,352 | 32 | List and mask | 90.320 | 66.734 | 65.857 | 92.844 | -26.11% | -29.07% |
| 1,048,640 | 16 | List and mask | 77.955 | 48.698 | 51.731 | 68.603 | -37.53% | -24.59% |
| 8,192 | 16 | Neither | 68.731 | 67.073 | 71.091 | 71.585 | -2.41% | -0.69% |
| 33,856 | 256 | Neither | 133.823 | 139.462 | 145.393 | 149.173 | +4.21% | -2.53% |
| 8,192 | 16 | List only | 78.585 | 66.652 | 69.835 | 82.422 | -15.18% | -15.27% |

The two grouped controls used the same route in both arms. At 256 rows the change reversed direction. The last row pairs an accelerated list with an unchanged F32 mask. It isolates the effect on one output.

## What the checks cover

The [C++ probe](probe.cpp) computes expected bytes on the CPU, including duplicate and invalid indices, nonfinite scores, padding, strided inputs, group membership and changed inputs on graph replay. Each arm ran 49 shapes with four input phases. Both 76,960,968-byte output streams matched. The trace recorded 78 optimized dispatches with the switch on and zero with it off. The 96 MiB allocation guard applies per graph. The probe tested 32 rows at 524,352 columns and 16 rows at 1,048,640 columns separately.

[Run metadata](runs.json) pins the patch, probe, [dispatch records](checks.csv), [timings](timings.csv), [AMD readings](adlx.csv) and [Windows readings](memory.csv). The 18 processes produced 300 ADLX and 279 Windows samples, including 251 and 248 within the task windows. The two short correctness processes had only one sample per source inside each window. Each of the 68 timed intervals had at least two readings from each source. All five AMD statuses were successful with advancing vendor timestamps. Seven other GPU programs were visible. ADLX covers the adapter as a whole.

Run the [archive verifier](verify.py) from this directory with Python 3.10 or newer. It needs only the repository and standard library. It checks hashes and archived evidence. A new hardware run is required to regenerate the outputs.

```powershell
python -IB -X utf8 verify.py
```

## Reproduce the hardware test

Use a fresh checkout, an x64 Visual Studio developer PowerShell, CMake, Ninja and the Vulkan SDK. Start in [halo-fair](../../../README.md) without inherited backend switches. Prepare the pinned gather source tree, verify the four input files and apply this patch only. The build helper checks its own source tree, so use CMake directly after applying the extra patch.

```powershell
$probe = "experimental/bench/rank-once"
.\build.cmd gather prepare
if ($LASTEXITCODE) { throw "Source preparation failed" }
python -IB -X utf8 "$probe/verify.py" src
if ($LASTEXITCODE) { throw "Wrong source or archive" }
git -C src apply --index --whitespace=error-all "../$probe/rank-once.patch"
if ($LASTEXITCODE) { throw "Patch failed" }
cmake -S src -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_VULKAN=ON -DGGML_NATIVE=ON -DLLAMA_BUILD_TESTS=ON -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_OPENSSL=OFF -DCMAKE_C_COMPILER=cl -DCMAKE_CXX_COMPILER=cl -DLLAMA_BUILD_UI=OFF
if ($LASTEXITCODE) { throw "Configuration failed" }
cmake --build build --target test-backend-ops
if ($LASTEXITCODE) { throw "Backend build failed" }
cl.exe /nologo /O2 /MD /EHsc /std:c++17 /DGGML_SHARED /DGGML_BACKEND_SHARED /DGGML_USE_CPU /DGGML_USE_VULKAN /Isrc/ggml/include "$probe/probe.cpp" /Fobuild/rows.obj /Febuild/bin/rows.exe /link /LIBPATH:build/ggml/src /LIBPATH:build/ggml/src/ggml-vulkan ggml.lib ggml-base.lib ggml-vulkan.lib ggml-cpu.lib
if ($LASTEXITCODE) { throw "Probe link failed" }
```

For each process, start [GPU and Windows monitoring](https://strix.lazarev.cloud/GPU-MONITORING.html) before warm-up. Use separate new output paths, preserve stdout and stderr, record PID and creation time, and stop on any nonzero exit. The probe rejects existing output arrays. The following commands show the two correctness invocations in a disposable shell.

```powershell
$env:GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM = "1"
$env:GGML_VK_ROWS_PAIR_MIN = "4096"
$env:GGML_VK_BJ_TRACE = "1"
$env:GGML_VK_ROWS_RANK_ONCE = $null
.\build\bin\rows.exe test all stock.bin
if ($LASTEXITCODE) { throw "Control failed" }
$env:GGML_VK_ROWS_RANK_ONCE = "1"
.\build\bin\rows.exe test all once.bin
if ($LASTEXITCODE) { throw "Candidate failed" }
python -IB -X utf8 "$probe/verify.py" --compare stock.bin once.bin
if ($LASTEXITCODE) { throw "Output check failed" }
$env:GGML_VK_BJ_TRACE = $null
```

Match the `BJ_ROUTE` and `BJ_REPLAY` records against [checks.csv](checks.csv) before timing. The [qualification code](qualify.py) includes the log parser and corruption tests. For each range below, run four fresh processes with the rank switch unset, set to `1`, set to `1` and unset again. Keep the other two flags constant and tracing off. For example, use `.\build\bin\rows.exe perf 0 4` for the first range.

| Range | Graphs |
|---|---|
| `0 4` | Five sizes at 8,192 columns |
| `5 9` | Five sizes at 33,856 columns |
| `10 13` | Four larger score tables |
| `14 16` | Two grouped controls and one F32 mask |

Each graph warms up four times, checks its outputs, runs for at least 7.5 seconds and checks the final bytes again. Divide elapsed nanoseconds by iterations and 1,000 to recover the microseconds in the table. Check coverage separately for every interval, including fallback graphs.
