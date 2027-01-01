# Checking Vulkan rotary angles at large positions

A generated shader can agree with the unfused GPU result and still differ from the mathematical rotation. At a base position of **1,048,000**, changing the frequency calculation and preserving the product remainder lowered relative RMS error from **1.6374% to 0.5388%** against a binary64 reference. Timing did not improve consistently. These are synthetic operation tests. They establish neither application quality nor a supported context size.

[Per-shape errors](errors.csv) · [Two timing orders](timings.csv) · [Build and sensor records](runs.json) · [Original probe](../rope-rounding/probe.cpp)

## What changed

The rows are cumulative. Each step uses the previous one.

| Implementation | Relative RMS at 1,048,000 | Phase p95, rad | Largest error in one step, rad |
| --- | ---: | ---: | ---: |
| [Match rounding order](../rope-rounding/first.patch) | 1.6374% | 0.04033 | 0.10006 |
| [Reduce the angle](reduction.patch) | 1.1750% | 0.02606 | 0.06221 |
| [Carry the remainder](remainder.patch) | 1.0907% | 0.02010 | 0.0000005825 |
| [Use a logarithmic frequency step](step.patch) | 0.5388% | 0.01091 | 0.0000005825 |

- The [rounding experiment](../rope-rounding/README.md) aligns the generated multiply and add with the separate GPU operations.
- The range reduction comes from [llama.cpp PR 35234](https://github.com/ggml-org/llama.cpp/pull/35234). Two parts of 2π bring the angle near zero before taking the sine and cosine. The peak first-pair error here fell from 0.09037 to 0.000000327 radians.
- In the unscaled path with unit divisor, a fused multiply-add recovers the low bits of position times frequency. Add them after range reduction and correct any extra turn at the boundary. Both shader paths must use the same rounding order.
- The last patch computes the logarithmic frequency increment on the CPU in double precision and sends it in a float. The shader multiplies it by the pair index and uses `exp2`. The field changes meaning. Rebuild the backend and both kinds of shaders together.

A small error between adjacent positions can coexist with accumulated phase drift. At the last step the largest absolute phase error was still **0.03987 radians**. One approach to choosing a patch is to check both the phase and its change between neighbors on the intended hardware.

## Timing cost

The table compares each generated variant with the rounding-only control from the same sweep. Positive percentages mean more time. Each process measures 1, 4 and 33 rows for at least 7.4 seconds each after warmup. The 33-row result can reverse between sweeps.

| Rows | Range reduction | With remainder | With logarithmic step |
| ---: | ---: | ---: | ---: |
| 1 | -9.83% / +3.29% | -1.49% / +5.17% | +1.46% / -0.64% |
| 4 | -3.48% / +5.40% | +4.61% / +10.49% | +0.96% / +5.71% |
| 33 | -0.39% / -9.53% | +4.52% / -8.69% | +8.83% / -5.90% |

The first experiment runs rounding, reduction, remainder and then the reverse. The second runs rounding, step and then the reverse. They use mode 40 with 16 heads and 64 of 256 channels rotated. Each setting has two independent process observations. See [timings.csv](timings.csv) for unrounded elapsed nanoseconds and iteration counts.

## Recompute

Use Python 3.11 or later. The standard-library verifier checks the saved traces and recomputes RMS, maxima and cost changes. It checks recorded percentile ordering and file digests. Recomputing percentiles from individual phase values needs the raw output.

```powershell
python -IB verify.py
```

To produce your own arrays, follow the [original build and probe procedure](../rope-rounding/README.md). Start with the seven-patch server tree `08b7996bf08dd9c0659f13f6bd2cb6e2636df612` at upstream commit [fa786e7](https://github.com/ggml-org/llama.cpp/commit/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c). Use one fresh tree per setting. Apply `../rope-rounding/first.patch` followed in order by the patches in this table up to the desired row. Check each with `git apply --check` first. Rebuild generated sources, the embedded shaders and the full Vulkan backend. Never mix libraries across rows.

Use the unfused, generated and handwritten probe modes from the original procedure, the exact environment for each row in [runs.json](runs.json) and [ADLX and Windows monitoring](../../../../../../docs/GPU-MONITORING.md) throughout. Compare each generated array with its own unfused control. Run the following on the generated dump in an environment with NumPy installed.

```powershell
python -IB precision.py path/to/score.bin
```

The [calculator](precision.py) reconstructs the initial vectors, weights and positions using the probe's generator. It normalizes and rotates the inputs in binary64. For each base, it sums squared complex error across rotated pairs and divides by total reference energy before taking the square root. Angles use the argument of the complex inner product across all 16 heads. Neighbor error uses the wrapped difference of those angles for consecutive rows in the 33-row cases. There are 91,200 phase samples and 76,800 differences per base per setting.

## Coverage and limits

The probe tested modes 0, 2, 8 and 40, widths 64 through 512, quarter and full rotation, and bases 100, 32,768 and 1,048,000 followed by a reset to 100. Every generated run matched its own separate reference for all 18,677,760 values including the reset. Each build passed 174 exact tests and 511 wider checks. One BF16 to FP16 case was unsupported on all four builds. Scaled positions, other frequency bases, gradients, task accuracy and resident long histories need separate checks.

Across 29 processes, [ADLX](adlx.csv) recorded 296 samples and [Windows](memory.csv) recorded 247. Of these, 187 and 173 respectively fell inside task windows. Two short unfused checks finished between Windows readings. All 30 timed intervals have at least two readings from each collector. Six CPU time fields and 75 sets of process GPU allocation counters are unavailable. Blank cells mean unknown. Seven other application names were observed. ADLX measures the entire adapter.

The timing file uses Unix seconds for boundaries. ADLX has host and device milliseconds. The Windows sample clock uses Unix seconds and allocation counters use bytes. Failed or interrupted measurements stay outside these comparisons. In particular a shorter attempt had insufficient Windows coverage, and an intermediate shader failed the exact match until both paths used the same rounding order.
