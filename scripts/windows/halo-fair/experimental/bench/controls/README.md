# Read the synthetic controls

Run `python -IB verify.py` here to check [the numeric record](runs.json) and the sparse-expert table in [Results](../../../../../../docs/RESULTS.md). This reads files only. The [guide](../../../../../../docs/CONTROLS.md) explains each chart. These measurements describe one Radeon 8060S under Windows Vulkan. They do not measure generated answers.

## Read a record

Each group contains the completed processes in run order. Each process has an arm, a sensor summary in the order given by `sensors`, and one entry per input. Measurements use driver `32.0.32031.5009`. In the source audit, each completed process passed artifact checks, sensor return codes, timestamp freshness and coverage checks. The largest interval gap was 3.579 s. Each timed input had at least two Windows and two ADLX samples. Four to six other processes appeared in adapter accounting. GPU readings cover the whole adapter, including during CPU tests.

`cpu` is the process CPU time divided by elapsed time between the first and last Windows samples for the input. A lower fraction can reflect scheduling or waiting for the device. It does not identify a cause. Raw host logs and other process identities stay local.

| Group | Layout fields, in order | Chart method |
| --- | --- | --- |
| attention-short | Query count, key count, layout code, visible rows | Time per operation in each run order |
| attention-causal | Query count, key count, head dimension, mask code | Time per operation in each run order |
| grid, direct, paired | Weight format code, width, activation rows, ID pitch, access pattern | Per-operation time or adjacent pairs |
| residual-mix | Layout code, width, reduction length, stride, case | Time per operation in each run order |
| clone | Total positions, occupied positions, placement code | Separate medians in milliseconds for copying and releasing |

An AB pair ran the control first. BA ran it second. The chart always puts the control first. Per-operation values retain seven decimals in the record and two in the chart. Only completed blocks enter the figures. Interrupted captures of one direct-input control and one residual candidate lacked complete evidence. The repeat with its own valid coverage supplies that arm.

In paired groups, lane 0 is the control. Lane 1 uses the trial route. Each process has eight adjacent pairs of 550 ms windows for each width. The second process reverses which route goes first and exchanges contexts. Divide each lane 1 time by its paired lane 0 time, then take the median of all 16 ratios. Sensors cover the whole block. They cannot resolve each window.

For index copies, `copy_ms` and `remove_ms` list the scan and clone medians. `change` records the median percentage change of individual copy pairs, which can differ from the change between the two medians. `pairs` counts observations and `faster` counts quicker clones. Only one process completed per placement. The release code was identical in both arms.

The separate `mask` array records a numerical check in the order original, grouped. The three changes to a hidden value were negative zero, minus one half and plus one half. Each entry groups 73 layouts and four seeds. `changed` counts comparisons with at least one differing masked output. `elements` counts individual differences. Timing from the other attention variants cannot establish the speed of this numerical fix.
