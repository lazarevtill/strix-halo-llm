# Masked top-k selection on Radeon 8060S

A Vulkan experiment for selecting 512 indices from long score rows. With 262,144 scores per row and a separate visible interval per query, the measured time fell **44.9% for two rows** and **63.7% for four**. Dense rows took **10.9% to 11.2% longer**. The switch defaults to off.

Consider this path when independent requests have large disjoint score ranges. Keep the original path for dense traffic. A row count of two or four alone cannot establish how many entries are masked. These results measure the synthetic TOP_K operation. End-to-end latency, generation throughput and the live distribution of masks need separate measurement.

## Timing results

Each value is the arithmetic mean of two process-level microsecond measurements, in off/on/on/off order. Negative change means less time per operation. Percentages use the original readings before rounding. The [56 raw measurements](timings.csv) include the iteration counts.

| Scores per row | Rows | Visibility | Off, us | On, us | Time change |
| ---: | ---: | --- | ---: | ---: | ---: |
| 262,144 | 1 | Dense | 66.64 | 67.04 | +0.6% |
| 262,144 | 1 | Separate spans | 66.50 | 67.02 | +0.8% |
| 262,144 | 1 | All masked | 138.81 | 139.13 | +0.2% |
| 262,144 | 1 | Interleaved | 67.20 | 67.05 | -0.2% |
| 262,144 | 2 | Dense | 99.06 | 110.14 | +11.2% |
| 262,144 | 2 | Separate spans | 156.74 | 86.30 | -44.9% |
| 262,144 | 2 | All masked | 222.68 | 50.72 | -77.2% |
| 262,144 | 2 | Interleaved | 83.78 | 92.60 | +10.5% |
| 262,144 | 4 | Dense | 164.16 | 182.10 | +10.9% |
| 262,144 | 4 | Separate spans | 330.88 | 120.14 | -63.7% |
| 262,144 | 4 | All masked | 395.30 | 85.88 | -78.3% |
| 262,144 | 4 | Interleaved | 237.90 | 130.80 | -45.0% |
| 524,288 | 2 | Separate spans | 282.14 | 145.38 | -48.5% |
| 1,048,576 | 4 | Separate spans | 1248.12 | 420.42 | -66.3% |

A single row stays on the original pipeline. Across its controls the largest absolute change was 0.8%. For one row both separate-span and interleaved inputs are dense. For two interleaved rows every full first-pass tile has exactly 512 survivors, which misses the shortcut. Four interleaved rows have 256. All-masked rows are a limiting case. At 1,048,576 scores per row with four separate spans, time fell 66.3%. Score counts describe the input tensor and do not imply a context length in tokens.

## How the shortcut works

Each workgroup selects 512 winners from up to 1,024 elements. The [backend patch](masked-topk.patch) counts values above negative infinity with two subgroup reductions, reusing existing shared storage. When fewer than 512 survive, the threshold must be negative infinity. The shader can skip six histogram rounds and retain the original tie compaction. A fully masked tile avoids 6,144 shared atomic additions and 24 workgroup barriers. The number of dispatches, dependencies between passes and nominal buffer traffic stay unchanged.

The opt-in path requires the existing AMD UMA n-ary pipeline, 64-lane subgroups, two to four rows, k = 512 and a row width greater than 8,192 times the row count. Only full 1,024-element groups with 16 subgroups take the count. Partial tiles and counts of 512 or more retain the histogram. The original first pass maps NaNs to negative infinity. The shortcut preserves both signed zeros and all finite values. A host trace identifies the chosen pipeline and cannot show which individual tiles skipped the histogram.

## Correctness and evidence

Both settings passed the [same 40 CPU reference comparisons](checks.csv). Ordered 64-bit index fingerprints agreed on all 37 n-ary cases, including dropped entries, ties, nondivisible tails, counts of 511, 512 and 513, the five-row fallback and mixed signed zeros. The three cases at the configured radix crossover use the original radix path. They require matching score multisets, legal indices and no duplicates. Their index order is excluded from the 37 comparisons. A checksum match is evidence on these inputs only.

The [fixture patch](masked-topk-fixture.patch) uses patterns 0 for dense, 1 for disjoint contiguous spans, 2 for all masked, 3 for one survivor per tile, 4 for 511 visible entries, 5 for interleaved rows, 6 for signed-zero ties with holes, 7 for 512 and 8 for 513. The timing sweep uses 0, 1, 2 and 5. Equal query spans are synthetic and need not reflect cache fragmentation or sequence sharing.

The six processes recorded 64 [ADLX readings](adlx.csv) and 53 [Windows samples](memory.csv), with 44 and 44 inside the measured windows. The two short correctness runs each had one in-window sample of each type. ADLX is adapter-wide. The collector recorded 9 other process names per run. Empty Windows fields indicate unavailable measurements. The [run manifest](runs.json) includes UTC epoch bounds, driver version, collection interval, collector and binary digests, switches, pipeline selection and table checksums. Sensor coverage does not establish isolated kernel efficiency.

## Reproduce

1. Start with the [guarded gather source](../gather-guard/README.md) at tree `08b7996bf08dd9c0659f13f6bd2cb6e2636df612`. The complete patch order and exact revision are in [runs.json](runs.json). This experiment branches from the guarded tree before the separate prefill experiment.
2. Apply [masked-topk.patch](masked-topk.patch). The resulting backend tree is `132a0a38913ba48eb3ab6b3dc48cf7610e7eb40e`. For testing, apply the [gather fixture](../gather/fixture.patch), [guard fixture](../gather-guard/gather-guard-fixture.patch) and [masked fixture](masked-topk-fixture.patch) in that order. The fixture tree is `8d85c3ec4cc8ae9edf8b687ca3427ba9af2b0640`.
3. Use the [Windows Vulkan build procedure](../gather/README.md#reproduce-the-build) for `test-backend-ops`. Regenerate shader sources and variants and recompile every Vulkan unit because the device structure changes. Keep the same executable and libraries in both arms.
4. Use the exact switches listed in each run. Set `HALO_TOPK_MASKED_PROBES=1` and `GGML_VK_SPARSE_TOPK=1`. Leave `GGML_VK_TOPK_MASKED` unset for off and set it to `1` for on. Restart the probe between settings. For correctness add `GGML_VK_TOPK_MASKED_TRACE=1` and run `test-backend-ops test -b Vulkan0 -o TOP_K_MASKED_TILES`. The on trace must select `topk_nary_masked_1024` for two, three and four rows while one and five stay on `topk_f32_10`.
5. Unset the trace for timings. Run `test-backend-ops perf -b Vulkan0 -o TOP_K_MASKED_TILES` in the sequence above with the [monitoring procedure](../../../../../../docs/GPU-MONITORING.md). Reject incomplete telemetry, changed drivers or concurrent inference traffic.

Run `python verify.py` with Python 3.10 or later from this folder to check the snapshot and regenerate the timing table in the console. It uses the sibling benchmark verifiers and standard library only.
