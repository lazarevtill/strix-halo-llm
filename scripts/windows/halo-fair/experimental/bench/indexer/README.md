# Short-query Vulkan indexer experiment

The baseline scores eight query positions per workgroup. This experiment uses one, two or four positions for short batches on an RDNA3-family unified-memory GPU with FP16. It requires four query heads and F32 gathered keys. Three queries use the four-position variant, with a guarded load and store at the tail. Other workloads use the original shader.

| Active queries | Baseline positions | Candidate positions | Candidate invocations per workgroup |
| ---: | ---: | ---: | ---: |
| 1 | 8 | 1 | 64 |
| 2 | 8 | 2 | 128 |
| 3 | 8 | 4 | 256 |
| 4 | 8 | 4 | 256 |
| 8 | 8 | 8 | 256 |

Both versions stage 64 keys per tile. Each valid query uses the same sequence of 32 four-element dots per head, four weighted head scores and the original mask. Smaller groups may hide less memory latency. The additional pipelines may cost time on first use.

## When the smaller tile loses

For two simultaneous queries, the new shader saved 17.135 µs at 32,768 pooled keys and cost 94.870 µs at 262,144 keys. A query is one row of work in this operator. Its count does not identify how many users sent requests. The downloadable release candidate does not include either patch here.

These are arithmetic means of two separate runs per arm. Each cell shows the change in time per call versus the eight-position shader. A minus sign means faster. The eight-query column runs the same shader in both arms and gives a sense of measurement noise.

| Pooled keys | 1 query | 2 queries | 3 queries | 4 queries | 8 queries |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 8,192 | -9.7% | -26.3% | -23.0% | -22.3% | -3.8% |
| 32,768 | -23.6% | -29.9% | -17.9% | -21.4% | -0.3% |
| 131,072 | +5.9% | +14.1% | -2.6% | -4.3% | -0.3% |
| 262,144 | +7.5% | +14.2% | +2.3% | -0.6% | +0.8% |

Run `python verify.py` in this directory with Python 3.10+ to see the times in µs and verify the files offline. [Timing rows](timings.csv) give iteration counts and per-run values. [Checks](checks.csv) record the same 26 passing CPU comparisons for each arm. The [run manifest](runs.json) records the switches, hashes, dispatch widths and time ranges.

On Windows with a Radeon 8060S and driver 32.0.32031.5009, the run order was control, candidate, candidate, control. Both used the same executable and DLLs. All four performance runs together yielded 44 in-window [ADLX readings](adlx.csv) and 37 [Windows memory samples](memory.csv). The two short correctness runs had one of each per arm. No consecutive sensor timestamps repeated. Clocks, power and load cover the whole adapter, including desktop apps. The resident service had no observed requests during these windows. Sensor cadence cannot resolve individual kernel calls.

## Reproduce

Start from the [pinned revision](../../../revision.txt) and apply [the four baseline patches](../../README.md) in order. Set Git's `core.autocrlf` to `false` for this checkout. Check and apply `indexer.patch` and `fixture.patch`. Build the Vulkan backend and `test-backend-ops` in a fresh build tree. The shader variant generator and device struct both changed.

Use the [build recipe](../../../build.cmd) for the compiler options. Keep the test executable beside the new DLLs and start [the collectors](https://strix.lazarev.cloud/GPU-MONITORING.html) before every GPU run. The archived runs used `GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM=1` throughout.

Use a fresh process for each setting. Set `HALO_INDEXER_PROBES=1` and filter with `-b Vulkan0 -o LIGHTNING_INDEXER` in both `test` and `perf` mode. Leave `GGML_VK_INDEXER_SMALL` unset for the control and set it to `1` for the candidate. The candidate can also report the first dispatch at each width with `GGML_VK_INDEXER_TRACE=1`. Check those four lines in the correctness run. Leave tracing off for timing.

The 26 correctness cases include 14 deterministic cases with exact binary inputs, ties, nonaligned tails, broadcast and separate stream masks, and fully masked queries. The remaining cases use the normal CPU comparison, including strided keys and fallback shapes. The 20 perf cases cover 8,192 through 262,144 pooled keys and five batch widths. Width eight is a control. Count keys separately from context tokens.

Keep ADLX and Windows memory telemetry alongside timings and note competing workloads. Compare matched microseconds per call after warmup and repeat with reversed run order. A kernel improvement still needs end-to-end checks of time to first token, generation speed, answer correctness and competing sessions.
