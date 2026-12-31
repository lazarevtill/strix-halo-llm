# Vulkan submit budgets across graph widths

The backend sizes submissions using the last **recorded** graph's estimated work. A narrow graph can leave a small budget for a wide one. This experiment tests a different estimate on a Radeon 8060S with unified memory. Inspired by [halo-box/strix-llama.cpp #356](https://github.com/halo-box/strix-llama.cpp/pull/356).

[Growth](growth.patch) uses the current estimate when previous work was known and at least one billion operations, the first node with positive estimated work is a matrix multiply of width at least 64 and estimated work has grown at least eightfold. An overflow retains the prior estimate. Use `GGML_VK_GROW_SUBMIT`.\n\n[Current](current.patch) re-estimates every recording, including the return to the narrower graph. Use `GGML_VK_CURRENT_SUBMIT`. The experiment defaults off and requires AMD, an RDNA3 backend classification and UMA. Replay bypasses budget selection.

## Measured pair time

| Policy | Widths | Mode | Off (ms) | On (ms) | Reduction AB | Reduction BA |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| current | 1 then 256 | Replay | 20.913 | 20.170 | +3.17% | +3.93% |
| growth | 1 then 256 | Replay | 20.876 | 20.132 | +3.77% | +3.36% |
| growth | 1 then 256 | Record | 21.353 | 20.484 | +3.70% | +4.43% |
| growth | 2 then 256 | Replay | 21.127 | 20.310 | +3.76% | +3.98% |
| growth | 4 then 256 | Replay | 21.593 | 20.735 | +4.05% | +3.90% |
| growth | 1 then 64 | Replay | 10.810 | 10.116 | +6.43% | +6.43% |
| growth | 1 then 1 | Replay | 3.237 | 3.210 | +1.38% | +0.31% |
| growth | 256 then 256 | Replay | 37.170 | 37.211 | -0.24% | +0.02% |

See the route table for the submission counts at each width. The first graph took longer in 10 of 16 order comparisons.

Each series uses two CPU-reference checks (off, on), then four fresh processes in **off, on, on, off** order. Each mean gives both runs equal weight. AB compares runs 1 and 2 of the timed block, BA compares 4 and 3. Reduction is `100 * (1 - on / off)`. Each process repeats the pair for at least 7.5 seconds. The 20,230 timed pairs across 48 total runs share processes and caches. They are correlated samples.

[Two serial graphs](transition.cpp) each chain 160 matrix multiplies with a reused FP16 permutation matrix of side 2048. The CPU checks exact input preservation and a cyclic shift of 672 after changing inputs, repetition and the timed loop. Timed calls synchronize and exclude readbacks. The fixture measures graph time. It cannot establish serving throughput, token rates, first-token latency or multi-user fairness.

## Verify the evidence

Run `python -IB packet.py` here with Python 3.10+. It verifies the pinned [summary](summary.json), source and table hashes, then reconstructs the comparisons offline.

- [Receipts](receipts.csv) record exact-check counts, completion and timed window boundaries in UTC epoch microseconds. [Durations](pairs.csv) are nanoseconds. Compute paired sums first, including for the nearest-rank p95.
- [Diagnostic routes](routes.csv) contain four pairs per test. The `current` bit indicates the switch is active. Replay records two pairs and reuses buffers for two. Record disables replay. Recorded submits and replayed command buffers are distinct counts. Tracing is absent during timing. The public receipt labels differ cosmetically from the original diagnostics.
- [Sensor provenance](sensors.json) includes driver and collector versions, digests, process and timing coverage. Inside the timed windows there are 104 [ADLX samples](adlx.csv) and 97 [Windows samples](memory.csv). The files also keep surrounding samples. ADLX retains raw host and device milliseconds and five return codes. Windows retains epoch seconds and byte counters. Missing process GPU counters stay blank. Windows listed 11 other processes and 11 other allocations over 100 MiB per sample. Residency alone cannot establish competing work. ADLX covers the whole adapter.

## Reproduce

Use a disposable, fresh guides checkout per patch. In this directory open x64 Developer PowerShell with Git, Ninja, MSVC, CMake and the Vulkan SDK. The [builder](../../../build.cmd) verifies the seven-patch `gather` tree on [b13733](https://github.com/ggml-org/llama.cpp/commit/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c). The included CMake wrapper builds the fixture and its dependencies. Apply one patch at a time.

```powershell
$variant = "growth"
$base = (Resolve-Path ../../..).Path
$src = Join-Path $base "src"
$build = Join-Path $base "build-transition"
if ((Test-Path $src) -or (Test-Path $build)) { throw "Need a fresh copy" }
& (Join-Path $base "build.cmd") gather prepare
if ($LASTEXITCODE) { throw "Base preparation failed" }
python -IB verify.py --source $src
if ($LASTEXITCODE) { throw "Wrong base" }
git -C $src apply --index --whitespace=error-all (Resolve-Path "$variant.patch").Path
if ($LASTEXITCODE) { throw "Patch failed" }
python -IB verify.py --source $src --variant $variant
if ($LASTEXITCODE) { throw "Wrong patched source" }
$cfg = @("-G","Ninja","-DCMAKE_BUILD_TYPE=Release","-DLLAMA_SOURCE:PATH=$src",
  "-DCMAKE_C_COMPILER=cl","-DCMAKE_CXX_COMPILER=cl","-DBUILD_SHARED_LIBS=ON",
  "-DGGML_BACKEND_DL=OFF","-DGGML_VULKAN=ON","-DGGML_NATIVE=ON")
cmake -S . -B $build @cfg
if ($LASTEXITCODE) { throw "Configuration failed" }
cmake --build $build --target transition --parallel 1
if ($LASTEXITCODE) { throw "Build failed" }
$probe = Join-Path $build "bin/transition.exe"
```

Use the same executable and driver for both arms. For each run, use a fresh shell with no inherited backend overrides and a single visible UMA adapter. Follow the [ADLX and Windows procedure](../../../../../../docs/GPU-MONITORING.md) from before launch through exit. Reject missing, stale or unsupported telemetry. Keep the exact environment and binary hashes privately.

Set `GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM=1` throughout. Set the policy switch to `0` or `1`. Only in Record mode set `GGML_VK_DISABLE_GRAPH_REPLAY=1`. Only for the two reference checks set `GGML_VK_SUBMIT_TRACE=1`. Both of these last flags depend on presence, including when set to `0`.

Run `& $probe test 1 256` and save stdout and stderr separately as UTF-8. Check for a successful exit. Use `python -IB verify.py --variant growth --widths 1 256 --test test.out test.err` before timing. Add `--enabled` for the on arm and `--record` when replay is disabled. Run `& $probe perf 1 256` with tracing unset. Add `--perf perf.out perf.err` to the matching verifier invocation. Repeat for the other widths in the table, retaining both orders.
