# Scoring more than four queries on Radeon 8060S

The original [guarded gather](../gather-guard/README.md) handles one to four queries. During prompt processing a wider batch can spend time expanding a packed table into floating-point rows and immediately reading those rows back. This experiment reads the packed rows directly in the scoring shader. It keeps the original narrow path.

**Where it helped.** The eight-query tile beat the separate operations in both passes at 8, 16, 32 and 64 queries at each tested key count. At 256 queries and 32,768 keys it took **57.7% longer**. The 16-query tile lost to the eight-query tile at every measured wide shape. Keep the new switch unset for general use. This is a synthetic operation comparison. Real serving results depend on the other graph nodes and the mix of prompt sizes.

## Read the results

Times below are microseconds per complete test graph, including submission. Each entry is the arithmetic mean of two separately timed processes. Use the [timings](timings.csv) to see iterations and individual values. The four-query case uses the original guarded path in all arms. Its variation shows the noise between runs.

| Pooled keys | Queries | Existing path | Tile of 8 | Tile of 16 | Time change with 8 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 32,768 | 4 | 87.46 | 89.45 | 88.95 | +2.3% |
| 32,768 | 8 | 139.86 | 114.88 | 257.38 | -17.9% |
| 32,768 | 16 | 196.56 | 166.69 | 268.56 | -15.2% |
| 32,768 | 32 | 305.30 | 261.43 | 473.46 | -14.4% |
| 32,768 | 64 | 520.48 | 463.46 | 863.99 | -11.0% |
| 32,768 | 256 | 1,845.89 | 2,910.54 | 3,823.76 | +57.7% |
| 131,072 | 4 | 224.68 | 221.38 | 221.20 | -1.5% |
| 131,072 | 8 | 927.30 | 310.68 | 888.83 | -66.5% |
| 131,072 | 16 | 1,275.18 | 551.82 | 948.56 | -56.7% |
| 131,072 | 32 | 1,948.02 | 1,016.46 | 1,797.32 | -47.8% |
| 131,072 | 64 | 3,325.34 | 2,259.75 | 3,800.32 | -32.0% |
| 131,072 | 256 | 11,438.54 | 11,237.62 | 16,311.58 | -1.8% |
| 262,144 | 4 | 383.74 | 384.88 | 385.60 | +0.3% |
| 262,144 | 8 | 1,709.87 | 591.18 | 1,737.21 | -65.4% |
| 262,144 | 16 | 2,485.88 | 1,087.48 | 1,867.58 | -56.3% |
| 262,144 | 32 | 3,919.10 | 2,136.88 | 3,700.94 | -45.5% |
| 262,144 | 64 | 6,700.33 | 4,412.87 | 7,602.98 | -34.1% |
| 262,144 | 256 | 22,647.62 | 22,053.88 | 30,393.10 | -2.6% |

A query is a row of scores. The key axis counts entries in a packed table. Neither number specifies the context limit or concurrent users. The shader processes 64 keys per workgroup. It stages two of the four heads at a time. At 256 queries, repeated unpacking and data movement can offset the skipped materialization. The timers do not identify which cost dominates.

## Reproduce

1. Follow the [guarded source recipe](../../README.md#build-the-guarded-gather-and-cpu-changes) through `build.cmd gather prepare`. Use a fresh checkout of that tree in every clean build.
2. Apply [prefill.patch](prefill.patch). The server tree is `24b42523aeb854b2fa127ee5ed95a3eb6cf95156`. This experiment is opt-in and separate from the seven-patch server.
3. For the backend test, also apply [the original fixture](../gather/fixture.patch), [the layout cases](../gather-guard/gather-guard-fixture.patch) and [the wide cases](prefill-fixture.patch) in that order. The test tree is `6d4e28c96cb9112b9eec793361f1b12ea0cf6a4d`.
4. Build the `test-backend-ops` target with the [Windows Vulkan instructions](../gather/README.md#reproduce-the-build). Regenerate embedded shaders and rebuild every Vulkan translation unit because the device structure changes. Use the same executable and libraries in all three arms.
5. Use the exact environment in [runs.json](runs.json) and one new process per row. Set `GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM=1`, `GGML_VK_INDEXER_GATHER=1`, `HALO_GATHER_PROBES=1` and `HALO_GATHER_PREFILL=1`. Leave `GGML_VK_INDEXER_PREFILL` unset for the reference. Set it to `8` or `16` for the two candidates. Clear unrelated overrides.
6. Set `GGML_VK_INDEXER_TRACE=1` and run `test-backend-ops test -b Vulkan0 -o INDEXER_GATHER` for each arm. Check all 24 cases. Repeat with `HALO_GATHER_PREFILL=long` for the five large cases. Each arm must agree with the CPU comparison and each GPU output fingerprint must match across arms. The 11 eligible regular shapes and all five large shapes must take the selected tile. The other 12 regular shapes must fall back. Width four must still take the narrow route.
7. Clear the trace, set `HALO_GATHER_PREFILL=1` again and run `test-backend-ops perf -b Vulkan0 -o INDEXER_GATHER`. Order the six processes as reference, 8, 16, 16, 8, reference. Use the [monitoring procedure](../../../../../../docs/GPU-MONITORING.md) throughout.

## Audit the snapshot

Run `python verify.py` with Python 3.10 or later. The checker uses the local baseline, patch digests, [checks](checks.csv), timing and telemetry tables. It validates routes, CPU pass flags, output fingerprints, series order, sensor status and coverage without launching a backend. Fingerprints cover these inputs only.

The 12 processes recorded 117 [ADLX readings](adlx.csv) and 88 [Windows samples](memory.csv), including 75 and 67 during the test windows. Each timing pass had 10 ADLX and nine Windows readings in the window. The collector counts include nine other process names per run. ADLX measures the adapter as a whole. Empty Windows fields were unavailable. No serving requests were observed during these windows.
