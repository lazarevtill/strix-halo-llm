# Where Vulkan key reuse starts to help

At 128 keys, processing four spans per workgroup added **50% to 64%** to a 256-query gather and score graph. At 4,096 keys it saved about **9%** in each direction. At 262,144 keys it saved **38% to 40%**. Keep the experimental 8,192-key minimum while testing a full application. These measurements cover one synthetic graph on a Radeon 8060S.

[Small tables](small/results.md) · [Extended tables](extended/results.md) · [Build and sampling records](runs.json) · [Parent experiment](../README.md)

## Choosing the lower bound

| Pooled keys | Evidence for 256 queries |
| ---: | --- |
| 128 | The original averaged 53.78 µs. Two spans took 69.79 µs and four took 84.34 µs. |
| 256 to 3,072 | The order changed with the size and sometimes with the direction of the sweep. At 1,024 keys both candidates were slower twice. |
| 4,096 to 32,768 | Both candidates beat their matching controls at every sampled size in both directions. The better span count varied. |
| 131,072 and 262,144 | Four spans won each comparison. Check the extended sweep for timings and control drift. |

A workgroup reuses 64 keys for more rows. That saves repeated loads and leaves fewer groups to schedule. The timings locate a trade-off on one adapter. They cannot identify its cause or establish a universal crossover. The 128-query controls retained the ordinary scorer and still varied by as much as 7.08%. There are only two process observations per setting. A small difference can be noise.

## Replay the evidence

Run `python -IB verify.py` here with Python 3.10 or newer. Keep the neighboring benchmark directories together. The checker verifies file digests, the settings for each process, dispatch, output fingerprints, timings, sensor statuses, sample gaps and both tables. To also replay the patches in memory against the sources below, use `python -IB verify.py --backend <server-tree> --tests <test-tree>` before applying this directory's changes.

1. Prepare a server source tree with [build.cmd gather prepare](../../../README.md). Check for tree `08b7996bf08dd9c0659f13f6bd2cb6e2636df612`. In a separate checkout, complete [steps 1 and 2 of the parent experiment](../README.md#reproduce-from-source), including its fixture. That checkout supplies the test driver.
2. For the extended sweep, apply [scorer.patch](scorer.patch) to the server tree. Use `git apply --check` before each patch. For the small sweep make a separate copy with the same patch, then apply [small-guard.patch](small-guard.patch) to that backend and [small-cases.patch](small-cases.patch) to a copy of the test tree. **The 128-key threshold is only for this test.**
3. Follow the [Vulkan build steps](../../gather/README.md#reproduce-the-build). Rebuild embedded shaders and all backend translation units. Pair each test executable with its matching server libraries. Keep this pair fixed throughout its sweep. Check the loaded libraries and adapter before starting.
4. Follow the [GPU monitoring procedure](../../../../../../../docs/GPU-MONITORING.md) before warmup through process exit. Choose the intended adapter. In each sweep start a fresh process with the exact `env` for each entry in [runs.json](runs.json). Begin with a clean environment. Leave `GGML_VK_INDEXER_PREFILL` absent, including for controls. A value of `0` blocks the path.
5. Use `test-backend-ops test -b Vulkan0 -o INDEXER_GATHER` for the six diagnostic entries. Check the CPU comparisons and GPU output fingerprints for the ordinary scorer, two spans and four spans on both sets of shapes. Use `test-backend-ops perf -b Vulkan0 -o INDEXER_GATHER` for the six timing entries, with tracing off. The order is unset, 2, 4, 4, 2, unset. The harness times each complete graph for at least one second after warmup.

The optional `GGML_VK_INDEXER_SPAN_WITNESS=1` records the first matching command in each size bucket per host thread. It can confirm that a path was recorded. Completion and speed need separate checks. Leave it unset for timing.

## What the samples cover

The [small](small/checks.csv) and [extended](extended/checks.csv) sets passed 69 and 39 CPU comparisons respectively. GPU fingerprints matched across settings for each case. The [78 small](small/timings.csv) and [24 extended](extended/timings.csv) timings include controls. Each sweep uses its own backend and fixture. Compare within a sweep.

Across 24 processes, 79 of 138 ADLX samples and 79 of 124 Windows samples fell inside the measured windows. Timing windows contained 60 samples from each collector. Some short checks contained only one. The five adapter sensors returned success and device timestamps advanced. Seven other application names were present. Adapter activity includes other workloads.

Each directory includes `adlx.csv` and `memory.csv`. Times in µs use process start as zero. ADLX device milliseconds use the first device reading. Blank cells mark unavailable Windows process CPU time in 16 samples and process GPU counters in 56. Keep these values unknown. Absolute timestamps and identifying process data stay in the local capture.
