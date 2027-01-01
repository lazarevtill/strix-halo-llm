# Vulkan kernel timings on Radeon 8060S

On Windows, the staged build reduced the time to build a list and mask for **16 queries over 1,048,576 synthetic cells from 1,031.71 to 27.39 µs**. The sum covers two GPU operators. It excludes tokenization, the rest of the graph, scheduling, and network time. Cell count describes a tensor dimension. It cannot establish a supported application context or a generation rate.

Run `python verify.py` here with Python 3.10+ to verify the three CSV digests, sample coverage and all nine matched comparisons offline. To check an original benchmark log, add `--log pair-control ORIGINAL_LOG` using its run ID from [runs.json](runs.json). The check compares parsed dimensions, iteration counts and times in order.

## Comparable measurements

Each entry is control → staged in microseconds per operation or pair of operations. Ratios divide control time by staged time. These are single benchmark sessions with repeated kernel iterations. No run-to-run confidence interval was measured.

| Cells | List + mask, 9 queries | List + mask, 16 queries |
| ---: | ---: | ---: |
| 32,768 | 54.13 → 25.93 (2.09×) | 54.83 → 26.26 (2.09×) |
| 131,072 | 191.94 → 26.33 (7.29×) | 198.87 → 26.82 (7.41×) |
| 1,048,576 | 1,038.68 → 26.52 (39.17×) | 1,031.71 → 27.39 (37.67×) |

`pair-control` scans the full pool array. `pair-staged` sorts the selected IDs for two queries in shared memory. Both use the same fixture binary. Add the I32 list and F16 mask times at **group 2** only. Group 1 is a separate algorithm. Each row picks 512 four-cell blocks, with 75% overlap by design and up to three extra cells. Pool count is cells/4 − 1.

| Attention at 32,768 cells | Control µs | Staged µs | Ratio |
| ---: | ---: | ---: | ---: |
| 32 slices | 1,074.09 | 485.82 | 2.21× |
| 64 slices | 1,664.97 | 968.81 | 1.72× |
| 128 slices | 2,814.70 | 1,988.03 | 1.42× |

`fa-control` uses the direct-gather prototype with its switch **off**. `fa-staged` uses the same fixture binary with direct quantized reads enabled in the combined build. Both staged runs enabled the full experimental flag set, including tracing. Attention uses two queries per slice, 4,608 list entries, two KV heads, GQA 8, head width 256 and Q5_1 storage. The three staged 131,072-cell measurements lack a matching control. Only the 128-slice case there reaches the original full-cache conversion threshold.

## Evidence and limitations

- [Timings](timings.csv) lists all 162 synthetic measurements in these 15 sessions. `nb` counts queries in the list fixture and queries per slice in attention. Dense tests use matrix dimensions `m,n,k`. Blank columns do not apply.
- [Run metadata](runs.json) includes binary SHA-256 IDs, collector hashes, driver, flags, Unix start and end seconds, and counts as `[in window, total]`. The staged and control Vulkan DLLs differ. Prototype switches may be absent or narrower in the published patch.
- [ADLX](telemetry.csv) has 105 in-window samples out of 152. All five sensor return codes were zero. The two-second polling interval gives only 20/6 samples for the paired control/staged jobs and 4/4 for attention. Other GPU allocations were present. ADLX is adapter-wide and cannot attribute power or utilization to one kernel.
- [Windows memory](memory.csv) has 108 in-window samples out of 134. Four final samples precede the run end by up to 0.51 s. Both streams retain timestamps and samples outside each run for coverage checks.

Keep the slower trials when choosing settings. Compare `fa-original` with `fa-no-fold`, `fa-mask`, `fa-wg40` and `fa-wg160`. The dense prototypes forced tiles even at small column counts, where some shapes slowed down. Compare control and prototype with the same suffix. These historical dense trials do not measure the combined build.

## Recreate the synthetic cases

From a Visual Studio x64 developer prompt in the [build folder](../README.md), use a fresh source tree with the four patches applied. The [probe patch](probe.patch) combines the historical input generators for a new build. It changes only the test harness. The new executable will have a different hash.

```powershell
git -C src apply --check ../experimental/bench/probe.patch
git -C src apply ../experimental/bench/probe.patch
cmake --build build --target test-backend-ops
```

Stop on any error. Follow the monitoring procedure in the guide for each GPU run. Use a new process per setting and keep separate logs. Set `HALO_KERNEL_PROBES=1` only in the test environment. Keep `GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM=1` for both runs. First leave the experimental switches unset, then repeat with the staged switches recorded in [runs.json](runs.json). This gives a same-build comparison. Run correctness first, then replace `test` with `perf` and check that cases executed.

```powershell
$env:HALO_KERNEL_PROBES = "1"
$env:GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM = "1"
$probe = ".\build\bin\test-backend-ops.exe"
& $probe test -b Vulkan0 -p 'type_res=(i32|f16),.*n_group=2'
& $probe test -b Vulkan0 -o FLASH_ATTN_EXT -p 'n_cells=32768,.*nb=2,n_slices=(32|64|128),'
& $probe test -b Vulkan0 -o MUL_MAT -p 'type_a=q8_0,'
```

## Vulkan command submissions

Compare the [two submission patches](submit-transitions/README.md) when a narrow matrix multiply precedes a much wider one. Start from a fresh gather tree for each patch. The test uses synchronized pairs and includes equal-width controls. Run `python -IB submit-transitions/packet.py` from this directory to verify the recorded graph times, routes, correctness counts and sensor coverage without starting a server.

## Vulkan RoPE rounding

[Check the generated rotation](rope-rounding/README.md) if the exact normalization and RoPE test fails. Compare both contraction orders, confirm the unfused output and time the two exact routes. Then [measure phase drift](rope-phase/README.md) against a binary64 reference at three positions.

## Compiler experiments

The [shader compiler comparison](codegen/README.md) covers generated epilogues. It has its own source patches, results and offline checks. It is separate from the 15 runs above and from the Windows release candidate.

## Pooled key experiments

| Start from | Change to test | Measured effect |
| --- | --- | --- |
| Packed Q5_1 rows | [Gather and score directly](gather/README.md) | 1,750.650 → 267.965 µs for the graph |
| Three or four queries | [Reuse a key across four scoring heads](gather-heads/README.md) | 6.45% to 9.88% less graph time across both orders. Check two queries separately. |
| Mixed query counts | [Keep the original loop for two queries](gather-heads-34/README.md) | All eight eligible layouts improved in both orders. Six controls kept the same route. |
| Ungrouped row expansion | [Rank each pick once](rank-once/README.md) | At 8 to 32 rows, 14 list and mask graphs used less time in both orders. Smaller decode batches keep the original route. |
| Full table with shared and separate histories | [Check 4,194,304 backing rows](gather-full-table/README.md) | Includes 45 comparisons. At 135,168 cells per lane, three and four shared queries improved in both orders. Two shared queries varied. |
| Shared physical rows | [Check row IDs on every replay](gather-reuse/README.md) | Three balanced graphs saved 10.77% to 17.59% on smaller tables. Both guards exclude 4,194,304 backing rows. |
| 256 prompt queries | [Reuse one F32 key tile](spans/README.md) | At 262,144 keys four spans cut the full graph time by 39.92% to 42.37%. |
| Lower bound for tile reuse | [Compare 128 through 262,144 keys](spans/range/README.md) | Four spans cost 50% to 64% more at 128 keys and saved about 9% at 4,096. |
| CPU input preparation | [Read pool ends in place](pool-end/README.md) | With one query per sequence the CPU fill took about 26% less time. Short wide cases varied. |
| CPU batch setup and input fill | [Four long histories](pool-integration/README.md) | Compare both orders at widths 1, 2 and 4. Two builds each check 594 recorded batches. The original CPU stages took 22.51% and 24.51% less time at four full histories. Some short cases got slower. |
| Already expanded F32 rows | [Try a smaller workgroup](indexer/README.md) | 666.185 → 761.055 µs for scoring alone |

Each row measures a different operation or shape. Compare each candidate only with its own control. Follow each directory's patch order and prerequisites. Each directory has a standalone `verify.py`, a build recipe, raw data and telemetry.

The [crossover sweep](gather/README.md) adds 140 timings on already expanded keys. The [layout checks](gather-guard/README.md) test whole-block addressing and fallback across three libraries. Include the guard in a server build. The [pooled decode test](pooled-decode/README.md) follows the selected rows through attention. Its 44 timings compare balanced and uneven histories. The separate [wide prompt experiment](prefill/README.md) compares eight and sixteen queries per tile in 108 timings. At the largest batch it can slow down scoring. The [masked top-k experiment](topk-masked/README.md) checks what happens after scoring. It helped separate visibility ranges and cost time on dense rows. The [CPU comparison](compact/README.md) covers 96 paired samples across 12 cache layouts without running a GPU workload. See the [seven-patch recipe](../README.md#build-the-guarded-gather-and-cpu-changes) to combine the guarded shader with the host change.
