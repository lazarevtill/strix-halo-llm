# Test compiler reuse on Windows Vulkan

The [compiler patch](compiler.patch) lets different pipeline specializations reuse an identical generated shader. This is an experiment after the four-patch candidate. The downloadable binaries do not include it.

The RAM cache checks the entire recipe, optimization flag, generated epilogue and slot count. A changed input requires a separate compile. The cache holds up to 64 entries with a 64 KiB input and shader payload limit per entry. Vulkan handles remain device-local. The cache holds compiler data only and disappears on process exit.

## Read the evidence

Run `python verify.py` here to verify the [timings](timings.csv), [run settings](runs.json), [ADLX readings](adlx.csv) and [Windows memory samples](memory.csv). The three settings use the same executable and Vulkan DLL. Each setting passed all 56 reference cases. The fixture covers two matrix shapes, four epilogues and seven widths. Each perf row records both iteration count and mean microseconds per invocation.

- **Control** leaves both new switches unset.
- **Reuse** sets `GGML_VK_EP_SPIRV_REUSE=1`. It checks for identical compiler inputs across specializations.
- **Split** also sets `GGML_VK_SKIP_MMV_EP56=1`. It skips eligible five- and six-column Q8_0 matvec epilogues on the supported unified-memory device. A separate dispatch performs the remaining operations.

In the uncontended performance passes, compiler traces recorded 44 generated variants with reuse off. With reuse on, 24 were cache hits. Summing the reported Shaderc durations gives **1,678.7 ms before and 681.3 ms after**. Pipeline creation took another 7.2 and 6.1 ms respectively. These totals come from trace lines rounded to tenths of a millisecond.

Disabling epilogues at widths five and six showed no useful steady-state gain. Across all 16 affected shapes the median split-to-reuse time ratio was 1.000. Keep that switch off. The initial split performance run overlapped incoming requests and is excluded. The comparison uses its uncontended rerun.

Timings cover one session per setting on a Radeon 8060S. The driver can retain earlier compilations. Trace output separates shader compilation from pipeline creation. A compiler cache hit does not eliminate first-use pipeline work. ADLX is adapter-wide and includes desktop and browser activity. The short correctness passes have few sensor readings. Exclude requests that overlapped other inference work from the timing comparison.

## Run a comparison

Use a separate copy of the [experimental build](../../README.md) after the four patches and its CPU checks. Open a Visual Studio x64 developer PowerShell in `scripts/windows/halo-fair`. Use the same Vulkan SDK and compiler as the initial build. Keep the canonical release tree clean.

```powershell
git -C src apply --check ../experimental/bench/codegen/compiler.patch ../experimental/bench/codegen/fixture.patch
if ($LASTEXITCODE) { throw 'Check the pinned tree' }
git -C src apply ../experimental/bench/codegen/compiler.patch ../experimental/bench/codegen/fixture.patch
if ($LASTEXITCODE) { throw 'Patch application failed' }
cmake --build build --target test-backend-ops
if ($LASTEXITCODE) { throw 'Build failed' }
```

The recorded fixture also included the [other synthetic cases](../probe.patch). They are outside this operator filter. Follow [the GPU monitoring procedure](https://strix.lazarev.cloud/GPU-MONITORING.html) before testing. Use a fresh process and a new log directory per setting. Copy the process environment from the matching entry in `runs.json`. Include `HALO_TEST_TAILS=1` and `GGML_VK_CODEGEN_VERBOSE=1` in all arms. Keep the trace switches consistent between repeats.

```powershell
& .\build\bin\test-backend-ops.exe test -b Vulkan0 -o MUL_MAT_EPILOGUE -p 'type_a=q8_0,'
if ($LASTEXITCODE) { throw 'Reference test failed' }
```

Require 56 passing cases and inspect the variant trace. Run `perf` in place of `test` only after the checks pass. Test a complete application separately before deciding whether to enable either path.
