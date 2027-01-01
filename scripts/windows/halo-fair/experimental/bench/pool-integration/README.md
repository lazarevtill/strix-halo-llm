# Four long histories on the CPU

An input writer can be faster in isolation and still lose time in the surrounding work. This check times batch setup, cache updates, the input fill and the step to the next batch together. It uses synthetic positions and the real cache implementation. No weights or GPU kernels are involved.

| Target per sequence | Active sequences | Original → in place, first order | Original → in place, reverse order |
| ---: | ---: | ---: | ---: |
| 8,192 | 1 | 46.30 → 51.00 µs | 53.65 → 67.35 µs |
| 135,094 | 4 | 512.60 → 500.65 µs | 525.80 → 516.70 µs |
| 1,000,300 | 2 | 2.469 → 2.053 ms | 2.484 → 1.723 ms |
| 1,048,576 | 2 | 2.521 → 2.006 ms | 2.556 → 1.899 ms |
| 1,048,576 | 4 | 5.113 → 3.962 ms | 5.220 → 3.941 ms |

[All widths, lengths and orders](results.md) · [Raw batches](cases.csv) · [Telemetry windows](runs.json)

The [pool-end patch](../pool-end/pool-end.patch) avoids copying one end position per complete pool. The [earlier test](../pool-end/README.md) measured only the fill. With four long histories the change also saved 1.15 and 1.28 ms per measured batch across the CPU stages. The short single-sequence case got slower both ways. A single sequence at 1,000,300 changed direction when the test order reversed.

**When to try it.** First check that the workload reaches `set_input_kpool` and measure how much time it takes. This is an experimental patch. The test excludes attention, model execution, server queueing and device transfers. A 22.51% reduction in these CPU stages cannot be read as a 22.51% increase in tokens per second.

## What to verify

Four disjoint sequences grow to 1,048,576 positions each. At each target the test records eight one-token steps at widths one, two and four. Inactive lanes catch up between widths. The last step uses 4,194,304 physical cells and 1,048,640 padded columns. The first three batches test a separate boundary. 80 new marks fit, 81 take the dense route and 64 fit again. Two deliberately oversized batches exercise the boundary.

The [host probe](host.cpp) checks each entry of eight output tensors, including masks by bit pattern, sentinel and tail cells. It checks append order, position and the final cache size. Only the two trace executables observe the route. The uninstrumented order was A, B, B, A. The table reports medians of eight steps in each process. These consecutive steps are correlated. Do not treat them as independent replications.

The timed stages cover batch initialization, apply, input writing and next. Output allocation and comparison are outside the stage timers. The start and stop timestamps include the checks. A full run has 16,487 state updates and 99 recorded batches. The short preliminary check had insufficient sensor coverage and contributes no timings.

## Verify the published numbers

Use Python 3.10 or later from this directory. The verifier needs the sibling bench folders in the same checkout. It runs without a compiler, network access or a server.

```powershell
python -IB -X utf8 verify.py
```

The verifier checks both builds. It reconstructs every batch, both sets of medians and all sensor windows. [ADLX](adlx.csv) and [Windows memory](memory.csv) include samples before the measured interval. Times are relative to the probe start. Device timestamps use their own origin. The first six windows contain 27 ADLX and 26 Windows samples. Eight other processes were observed on the adapter. The [standalone replay](static/runs.json) contains 30 ADLX and 30 Windows samples in its six windows with seven other processes. One post-exit CPU counter is blank in [the standalone Windows log](static/memory.csv). Readings cover whole processes. The sampling interval is too long for individual calls. Missing process GPU counters remain unavailable.

## What a clean build reproduced

[Standalone timings](static/results.md) · [All batches](static/cases.csv) · [Adapter readings](static/adlx.csv)

The standalone probe also passed all 594 recorded batches. With four active sequences at the final target, B measured 3.50 ms in each order. A varied from 5.26 to 7.96 ms. Those reference times make the apparent saving vary from 33.38% to 56.05%. For one active sequence at 8,192 the result reversed from 32.78% faster to 38.70% slower. The data do not isolate the cause of this variance. Keep the two builds separate and compare the raw times.

## Build a standalone reproduction

The measured build relinked the original host objects, changing only the input writer. This standalone recipe uses a static CPU library from the [upstream revision](https://github.com/ggml-org/llama.cpp/commit/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c). It needs no service, credentials or model downloads. Both normal input writers and both traced writers reproduce the measured C++ sources byte for byte. The linked programs differ, so compare them as a separate experiment.

Use a Visual Studio 2022 x64 Developer Command Prompt, CMake 3.20 or newer, Ninja, Git and Python. Choose fresh directories. Keep at least 7 GiB of host memory available before each run. These are CPU-only probes. Compile with one worker if memory is tight.

```bat
git clone --config core.autocrlf=false --no-checkout https://github.com/ggml-org/llama.cpp upstream
git -C upstream checkout --detach fa786e7e98e32a671afe3bdae7fefb98f21f2d8c
python -IB -X utf8 generate.py upstream units
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DUPSTREAM="%CD%\upstream" -DUNITS="%CD%\units"
cmake --build build --parallel 1
```

Check each command before continuing. The [source generator](generate.py) applies the same four changes as the smaller fixture. The [CMake project](CMakeLists.txt) keeps upstream files intact. It omits the upstream writer and links one generated version per executable.

Run the checks in a fresh output directory. Each command below is a functional check. Capture [AMD and Windows telemetry](https://strix.lazarev.cloud/GPU-MONITORING.html) separately when measuring performance. Keep the original time series, sensor return codes, process identities, compiler version and any concurrent workloads.

```bat
set GGML_KPOOL_COMPACT=80
build\probe-trace-a.exe trace full > trace-a.log
python -IB verify.py --trace --capture trace-a.log
build\probe-trace-b.exe trace full > trace-b.log
python -IB verify.py --trace --capture trace-b.log
build\probe-a.exe raw full > a1.log
python -IB verify.py --capture a1.log
build\probe-b.exe raw full > b1.log
python -IB verify.py --capture b1.log
build\probe-b.exe raw full > b2.log
python -IB verify.py --capture b2.log
build\probe-a.exe raw full > a2.log
python -IB verify.py --capture a2.log
```

A complete trace ends with `PASS,4194304,99,16487,16487`. An ordinary run ends with `PASS,4194304,99,16487,0`. Stop on an error, keep partial logs separate and use new filenames for later runs.
