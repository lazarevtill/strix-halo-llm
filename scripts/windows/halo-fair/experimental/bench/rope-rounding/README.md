# Check Vulkan RoPE rounding on a Radeon 8060S

For large positions, also [check the angles against a binary64 reference](../rope-phase/README.md).

The [two-line patch](first.patch) made generated RMS normalization, multiplication and rotary position embedding (RoPE) match the unfused Vulkan result on Windows driver `32.0.32031.5009`. The change is experimental. The release archives do not contain it.

Use this if `FUSION_EXACT_NORM_MUL_ROPE` fails. Try the patch in a separate build before disabling shader generation across the backend. Other drivers may round the unfused operation differently. Test again after a driver update.

## What changed

Each rotated output combines two products. Moving one product into a fused multiply-add changes which intermediate result rounds first. The patch uses `fma(x0, cos_theta, -(x1 * sin_theta))` and `fma(x0, sin_theta, x1 * cos_theta)`. The [opposite order](second.patch) is a negative control. Apply either patch to a fresh copy of the same source.

| Path | Unequal array pairs out of 384 | Changed values out of 18,677,760 |
| --- | ---: | ---: |
| CPU, both branches | 0 | 0 |
| Vulkan, separate operations | 0 | 0 |
| Handwritten Vulkan fusion | 0 | 0 |
| Original generated shader | 384 | 933,918 |
| Generated shader with first product fused | 0 | 0 |
| Generated shader with second product fused | 384 | 3,331,816 |

The largest absolute difference was **4.77 × 10⁻⁷** in both nonmatching runs. The upstream exact test multiplies a residual by one million. The [probe](probe.cpp) compares the original float32 values directly. One graph branch inserts an identity row gather between the multiply and rotation. Its output also matched the fully unfused GPU run in every GPU comparison. The CPU check compares its own two branches.

The suite uses 16 heads, widths 64 through 512 in powers of two, quarter and full rotation, and 1, 4 and 33 token rows. It covers normal, NeoX, multi-axis and interleaved RoPE. Each graph visits base positions 100, 32,768, 1,048,000 and 100 again. A high position tests the arithmetic. It allocates no million-token history.

The same upstream tester went from **171/174 to 174/174** on the exact fusion suite. A run with pipeline tracing confirmed that the three affected cases still used generated shaders. Both builds passed 511 wider cases and skipped the same BF16 to FP16 conversion. An independent CPU run passed all 512. See [exceptions and affected cases](exceptions.csv). No test tolerance changed.

## Check the measurements

Run `python verify.py` in this directory with Python 3.10 or newer. It validates the [manifest](runs.json), [comparisons](pairs.csv), [iteration counts and wall times](timings.csv), [ADLX readings](adlx.csv) and [Windows memory samples](memory.csv). No GPU, weights or network access are required. Only numeric sensor data and counts of other programs are exported. Empty fields indicate unavailable measurements.

The baseline is the **handwritten fusion**. The original generated path failed the exact test and was excluded from timing. Each entry below gives the change in warm graph time with the corrected generated shader. Negative means faster. For the first pair the handwritten path ran first. For the second it ran last.

| Rotated dimensions out of 256 | Tokens | First pair | Reverse pair |
| ---: | ---: | ---: | ---: |
| 64 | 1 | −3.08% | −1.86% |
| 64 | 4 | −3.14% | −4.97% |
| 64 | 33 | −4.51% | −3.31% |
| 256 | 1 | −2.13% | +1.90% |
| 256 | 4 | −0.24% | +3.95% |
| 256 | 33 | −3.47% | +5.33% |

The partial rotation won both ways. Every full-width comparison changed direction. Five warm-ups preceded each 7.4-second window. The time includes host submission and completion of one synthetic graph per call. The benchmark measures neither request throughput nor answer quality.

ADLX averaged 60.7% adapter use. The maximum Windows engine reading for this process averaged 28.5%. These counters have different scopes. Seven other program names appeared in the observation windows. All 90 ADLX and 87 Windows timing samples passed validation. The short correctness checks have their own sample counts.

## Reproduce locally

1. Use a fresh [experimental build](../../README.md#build-and-check) on the [pinned source](https://github.com/ggml-org/llama.cpp/tree/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c). For the additional synthetic fixtures used here, follow the [gather build](../gather/README.md#reproduce-the-build) and [guard addendum](../gather-guard/README.md) in order. The two rounding patches touch only `ggml-vulkan-codegen.cpp`.
2. Keep an unchanged copy and a second clean working tree for the candidate. From the directory containing `build.cmd` in the candidate copy, apply just the first patch.

```powershell
$probe = 'experimental/bench/rope-rounding'
git -C src apply --check "../$probe/first.patch"
if ($LASTEXITCODE) { throw 'Source differs' }
git -C src apply "../$probe/first.patch"
if ($LASTEXITCODE) { throw 'Patch failed' }
```

3. In each copy use an x64 Visual Studio developer PowerShell. Set `$probe` as above. Rebuild and link the standalone probe against that copy's libraries.

```powershell
cmake --build build --target test-backend-ops
if ($LASTEXITCODE) { throw 'Build failed' }
cl.exe /nologo /O2 /MD /EHsc /std:c++17 /DGGML_SHARED /DGGML_BACKEND_SHARED /DGGML_USE_CPU /DGGML_USE_VULKAN /Isrc/ggml/include "$probe/probe.cpp" /Fobuild/rotation.obj /Febuild/bin/rotation.exe /link /LIBPATH:build/ggml/src /LIBPATH:build/ggml/src/ggml-vulkan ggml.lib ggml-base.lib ggml-vulkan.lib ggml-cpu.lib
if ($LASTEXITCODE) { throw 'Probe link failed' }
```

4. Follow the [monitoring procedure](https://strix.lazarev.cloud/GPU-MONITORING.html). Use a fresh process, output file and log directory for each run. The [manifest](runs.json) gives the exact environment by arm. Keep inherited backend overrides out of the test. Set `GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM=1` throughout. In the original tree make an unfused reference. In the patched tree collect a generated result.

```powershell
# Original, in its own shell
$env:GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM = '1'
$env:GGML_VK_DISABLE_CODEGEN = '1'
$env:GGML_VK_DISABLE_FUSION = '1'
.\build\bin\rotation.exe vulkan reference.bin
if ($LASTEXITCODE) { throw 'Control failed' }

# Patched, in a new shell with no disabled fusion or code generation
$env:GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM = '1'
.\build\bin\rotation.exe vulkan corrected.bin
if ($LASTEXITCODE) { throw 'Candidate failed' }
```

5. Compare the captures with `python verify.py --dumps PATH_TO_REFERENCE PATH_TO_CANDIDATE`. Each file is 149,422,080 bytes. The program checks the two branches, finite values, the position changes and bit equality across runs. Run the upstream tests with `test-backend-ops.exe test -b Vulkan0 -j 1 -o 'FUSION_EXACT_.*'` and then `-o RMS_NORM_MUL_ROPE`. Check skipped cases even when the process exits successfully.
6. For the handwritten path disable only code generation in the original tree. Verify its output too. Use the diagnostic flags in the manifest to confirm the executed paths. Turn off the trace flags for timing. Run `rotation.exe perf partial` or `rotation.exe perf full` with the matching libraries, in the order handwritten, corrected, corrected, handwritten. The perf path runs only the target branch. Record both orders and any interference.
