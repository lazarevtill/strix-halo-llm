# Vulkan pooled-row guard checks

This addendum checks when the gather-and-score fusion can replace a standard row gather. Keep it beside [the original experiment](../gather/README.md). Run `python verify.py` with Python 3.10 or later for an offline check. Pass `--base PATH` to also verify the four baseline patches beneath that directory.

## What changed

The standard Vulkan row gather expresses both row pitch and the descriptor-relative source offset in complete Q5_1 blocks of 24 bytes. The fused shader addresses 32-bit words. At a pitch of 188 bytes those addresses diverge because the standard gather truncates the stride to seven blocks, or 168 bytes. The guard requires both values to be multiples of the block size. It also checks positive row and index counts, the device's dispatch limit and the descriptor range. Existing restrictions on the first stride, tensor shape, aliases, extra consumers and output visibility remain in force.

## Observed results

| Run | Fixture | Vulkan backend | CPU comparisons passed | Logged fused query widths |
| --- | --- | --- | ---: | --- |
| original-off | Original | Previous library with fusion unset | 23 | None |
| stride-control | Extra layouts | Four-patch baseline | 10 | None |
| stride-previous | Extra layouts | Previous library with fusion enabled | 10 | 1, 2, 3 |
| stride-candidate | Extra layouts | Guarded library with fusion enabled | 10 | 1, 2 |
| original-candidate | Original | Guarded library with fusion enabled | 23 | 1, 2, 3, 4 |
| pitch-control | Mode 5 only | Four-patch baseline | 1 | None |
| pitch-previous | Mode 5 only | Previous library with fusion enabled | 1 | 3 |
| pitch-candidate | Mode 5 only | Guarded library with fusion enabled | 1 | None |

All ten extra output fingerprints matched across the three libraries. All 23 original fingerprints matched the archived reference. The checker compares the reference rows and telemetry against `gather-test-base01` in the sibling packet. That reference is counted once across experiments. A fingerprint match is evidence for the tested output, with numerical comparisons to the CPU and a separate fingerprint check. It cannot establish bit equality for all inputs.

**Why isolate the pitch case?** The trace logs each query width once per thread. Seven cases use width 3. We replayed mode 5 alone in a fresh process for each library. Only the previous library logged a fused dispatch. The guarded library kept the ordinary gather. All three outputs matched each other, the original mode 5 row and the CPU reference. The fixture deliberately duplicates row 6 at both byte addresses so the CPU and stock Vulkan paths agree. The dispatch trace supplies the evidence that the guard changed the route.

| Mode | Input or dependency |
| ---: | --- |
| 0 | Ordinary contiguous gather, two queries |
| 2 | Extra consumer of the filled weights |
| 3 | Filled weights exposed as an output |
| 4 | Gathered rows exposed as an output |
| 5 | Row pitch of 188 bytes, alternating IDs 0 and 6 |
| 6 | Nonzero ID view offset and repeated IDs, one query |
| 7 | Pitched mask view, four queries |
| 8 | In-place fill |
| 9 | Reshaped keys exposed as an output |
| 10 | Extra consumer of gathered rows |

Mode 7 includes a view that can break the four-operation pattern. Neither experimental library logged width 4 in the extra suite. The original suite still reached width 4 with the guard. Invalid IDs were excluded because the stock shader assumes valid input. The dispatch and range limits were reviewed in code without allocating maximum-size buffers.

## Reproduce

1. Use the pinned upstream commit and the four baseline patches from [the build instructions](../gather/README.md#reproduce-the-build). Save a copy of that Vulkan library as the control.
2. Apply [indexer.patch](../gather/indexer.patch) and [fixture.patch](../gather/fixture.patch). Build in a fresh directory. This produces the previous backend and original fixture. Keep both.
3. Apply [gather-guard.patch](gather-guard.patch) and [gather-guard-fixture.patch](gather-guard-fixture.patch) in that order. Build the backend and expanded test program. The patch order, checksums and replayed source trees are in [runs.json](runs.json). The recorded Windows builds reused unchanged object files. A separate host-side optimization in the server was outside this test executable and is unnecessary for replay.
4. For each archived row, start a new process using its exact environment in `runs.json`. Run `test-backend-ops test -b Vulkan0 -o INDEXER_GATHER`. Use the original fixture for `original-off` and the same expanded fixture for all other rows. `HALO_GATHER_STRIDE=1` selects the ten extra cases. Unset it for the original suite. The four-patch control ignores the fusion switch.
5. For the three isolated pitch runs keep `HALO_GATHER_STRIDE=1` and append `-p mode=5` to the command. Require one passing case per process. Check the width trace as well as the output.

[Checks](checks.csv), [ADLX samples](adlx.csv) and [Windows samples](memory.csv) retain the test timestamps and counts through their run identifiers. All eight short runs had a single in-window reading per collector at the two-second sampling cadence. The other samples bracket those windows. Each recorded background count was nine. ADLX measures the entire adapter. These correctness observations cannot establish power, utilization or speed changes. Blank counters mean unavailable readings.
