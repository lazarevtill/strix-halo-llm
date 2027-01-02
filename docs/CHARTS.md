---
layout: guide
order: 20
section: Measure
title: "Browse the benchmark charts"
description: "Find a graph by task, read its main result and follow the evidence behind each comparison."
keywords: "chart explorer performance data visual guide download CSV JSON GPU Vulkan cache CPU scheduler charts controls infographics Windows"
---

# Browse the benchmark charts

Choose a chart to see the two measurements side by side. Each finding links to the test conditions, including the cases where the change made things slower.

[Download CSV](assets/charts/data.csv) · [Download JSON](assets/charts/data.json) · [How to measure TPS](BENCHMARKS.md#calculate-tps)

## Choose a chart

The graphs compare input sizes, operations or numerical checks. **None predicts server TPS.** In paired runs, AB means the control ran first and BA means it ran second.

## Choosing a build

- [Rows per expert](assets/charts/expert-rows.svg) · Automatic dispatch helped most at 4 to 16 rows per expert. Both settings use the same fallback at 256. [Finding](RESULTS.md#windows-vulkan-measurements)
- [First-use work in the test](assets/charts/compiler.svg) · Reusing shader output cut compilation time. Driver pipeline creation changed little. [Finding](RESULTS.md#reuse-shader-compiler-output)
- [Time for two graphs](assets/charts/submit-pair.svg) · Narrow graphs followed by wide ones finished sooner in both orders. [Finding](RESULTS.md#when-graph-width-changes)
- [First graph in the pair](assets/charts/submit-first.svg) · The first graph in a faster pair sometimes took longer. [Finding](RESULTS.md#check-the-first-graph-separately)
- [Four-way residual mix](assets/charts/residual-mix.svg) · The fused graph helped at widths one through four. At eight, the order mattered. [Finding](CONTROLS.md#a-shorter-graph-for-small-batches)

## Sharing work across agents

- [Pi snapshot planning](assets/charts/pi-planning.svg) · Planning the same file groups took less CPU time in the client. [Finding](RESULTS.md#time-spent-planning-pi-jobs)
- [Distinct file prefixes](assets/charts/file-prefixes.svg) · Grouping helped related snapshots. Four different inputs tied. [Finding](RESULTS.md#four-workers-with-different-files)
- [Shared start after two edits](assets/charts/edit-prefix.svg) · Put the later edit first when identical text extends farther into that file. [Finding](RESULTS.md#two-versions-of-an-edited-file)
- [Text after the first change](assets/charts/snapshot-history.svg) · The same ordering helped one repository and slightly hurt another. [Finding](RESULTS.md#file-order-across-edits)
- [Three edited snapshots](assets/charts/edits-three.svg) · Aligning similar file versions cut the most duplicate text in the Vulkan sources. [Finding](RESULTS.md#ordering-edited-files-across-workers)
- [Four edited snapshots](assets/charts/edits-four.svg) · All five code groups needed fewer distinct bytes after alignment. [Finding](RESULTS.md#ordering-edited-files-across-workers)
- [Four consecutive revisions](assets/charts/four-snapshots.svg) · Pairing helped Vulkan sources most. Server code tied. [Finding](RESULTS.md#pairing-four-consecutive-revisions)

## Keeping other requests moving

- [Rows before the helper can reply](assets/charts/helper-batches.svg) · Letting a helper finish a small batch delays work on the large request. [Finding](SCHEDULING.md#when-a-helper-gets-the-first-row-but-still-waits)
- [Mean remaining input](assets/charts/slot-selection.svg) · A restorable checkpoint can beat a longer match on another slot. [Finding](RESULTS.md#picking-an-idle-slot)
- [Total gap on return](assets/charts/checkpoint-gaps.svg) · Spreading checkpoints reduced the total gap on return. Some branches still lost. [Finding](RESULTS.md#returning-from-a-side-branch)
- [About 33K cache cells](assets/charts/pooled-short.svg) · Gathering selected rows saved time at all four short layouts. [Finding](RESULTS.md#one-long-history-alongside-short-requests)
- [One million cache cells](assets/charts/pooled-long.svg) · A short request can still face the cost of scanning a long neighbor. [Finding](RESULTS.md#one-long-history-alongside-short-requests)

## Managing the cache on the CPU

- [CPU work per cache step](assets/charts/host-bookkeeping.svg) · Compact tracking reduced the CPU time for each cache step. [Finding](RESULTS.md#cpu-work-per-cache-step)
- [CPU time by batch and state](assets/charts/inline-marks.svg) · More inline space helped fresh prefill. Fresh decode stayed level. [Finding](RESULTS.md#when-16-inline-marks-run-out)
- [CPU input fill at limit 80](assets/charts/pool-end.svg) · Reading positions in place avoided a copy across full histories. [Finding](RESULTS.md#skip-a-copy-of-pool-positions)
- [CPU stages at four full histories](assets/charts/pool-integration.svg) · The integrated four-history path saved time in both orders. [Finding](RESULTS.md#four-histories-through-the-cache)
- [Copy a dense index](assets/charts/clone-dense.svg) · An index copy lost at every size above the smallest dense case. [Finding](CONTROLS.md#copying-a-cache-index)
- [Copy scattered entries](assets/charts/clone-scatter.svg) · The largest scattered index favored copying. The middle case depended on how pairs were summarized. [Finding](CONTROLS.md#copying-a-cache-index)
- [Release dense entries](assets/charts/release-dense.svg) · Both sides ran the same cleanup after different copies. [Finding](CONTROLS.md#releasing-the-copied-index)
- [Release scattered entries](assets/charts/release-scatter.svg) · The prior copy changed how much time the same cleanup took. [Finding](CONTROLS.md#releasing-the-copied-index)

## Reading and scoring fewer rows

- [List and mask for 16 queries](assets/charts/row-selection.svg) · Pairing rows removed most of the long scan for 16 queries. [Finding](RESULTS.md#paired-row-selection)
- [Attention over 32,768 cells](assets/charts/kv-reads.svg) · Reading the selected cache rows directly helped at all three slice counts. [Finding](RESULTS.md#direct-reads-from-the-kv-cache)
- [Gather and score two queries](assets/charts/direct-gather.svg) · Combining gather and scoring helped more as the key table grew. [Finding](RESULTS.md#gather-and-score-in-one-pass)
- [Scoring two queries](assets/charts/short-indexer.svg) · A smaller tile helped short key tables and lost at larger sizes. [Finding](RESULTS.md#when-a-smaller-tile-loses)
- [Two queries on expanded keys](assets/charts/tile-crossover.svg) · Two positions per tile won through 65,536 keys and lost at 81,920. [Finding](RESULTS.md#where-the-result-changes)
- [Prompt scoring at 32,768 keys](assets/charts/prefill-32768.svg) · An eight-query tile helped smaller batches but lost at 256 queries. [Finding](RESULTS.md#prompt-scoring-at-larger-batch-sizes)
- [Prompt scoring at 262,144 keys](assets/charts/prefill-262144.svg) · The benefit shrank as query count increased. [Finding](RESULTS.md#prompt-scoring-at-larger-batch-sizes)
- [Reusing a Vulkan key tile](assets/charts/spans.svg) · Reusing a tile saved work in each 256-query graph. [Finding](RESULTS.md#reuse-a-tile-across-32-queries)
- [Smaller key tables](assets/charts/span-range.svg) · Very small tables lost. Both orders favored four spans at 4,096 keys. [Finding](RESULTS.md#when-smaller-key-tables-lose)

## Sharing reads across queries

- [Two queries in one graph](assets/charts/gather-two.svg) · Sharing a key across heads had no reliable win at two queries. [Finding](RESULTS.md#when-four-scoring-heads-benefit)
- [Three or four queries](assets/charts/gather-wide.svg) · All six wider layouts finished sooner with shared keys. [Finding](RESULTS.md#when-four-scoring-heads-benefit)
- [Graph time by query count](assets/charts/gather-guarded.svg) · Restricting the change kept the two-query route intact. [Finding](RESULTS.md#keep-the-two-query-path-unchanged)
- [Repeated rows in a graph](assets/charts/gather-reuse.svg) · Identical row IDs let related queries share scoring work. [Finding](RESULTS.md#when-can-agents-share-a-score)
- [4,194,304 backing rows](assets/charts/gather-full-table.svg) · Separate histories paid for checking IDs without sharing enough work. [Finding](RESULTS.md#sharing-rows-in-a-full-table)
- [Select 512 of 262,144 scores](assets/charts/masked-selection.svg) · A visibility check helped separate spans and added cost to dense rows. [Finding](RESULTS.md#selecting-scores-with-independent-histories)
- [Time to expand selected rows](assets/charts/rank-once.svg) · Computing each rank once saved time for four ungrouped cases. [Finding](RESULTS.md#rank-each-pick-once)
- [Per-lane top-512 selection](assets/charts/register-pack.svg) · The isolated selector gained more than the whole graph. [Finding](RESULTS.md#when-faster-selection-changes-the-whole-graph)

## Grouping expert launches

- [One expert grid, first pass](assets/charts/grid-first.svg) · Run order reversed the result at widths four and eight. [Finding](CONTROLS.md#why-repeating-a-grid-matters)
- [One expert grid, repeat](assets/charts/grid-repeat.svg) · A second pass favored one grid at widths two through eight. [Finding](CONTROLS.md#why-repeating-a-grid-matters)
- [One grid, shared inputs](assets/charts/grid-shared.svg) · Shared activations gave a different result in each order above width one. [Finding](CONTROLS.md#why-repeating-a-grid-matters)
- [Direct float inputs](assets/charts/direct-input.svg) · Direct floating-point inputs cost more at width eight in both orders. [Finding](CONTROLS.md#why-repeating-a-grid-matters)
- [Paired short grids](assets/charts/paired-short.svg) · Small changes were similar to variation on the unchanged path. [Finding](CONTROLS.md#compare-adjacent-runs)
- [Paired shared inputs](assets/charts/paired-shared.svg) · The shared-input route took longer at width eight. [Finding](CONTROLS.md#compare-adjacent-runs)
- [Paired wide grids](assets/charts/paired-long.svg) · The grouped route won 15 of 16 pairs at width 64. [Finding](CONTROLS.md#compare-adjacent-runs)
- [Paired repeated experts](assets/charts/paired-hot.svg) · Repeated expert IDs produced a mix of small gains and losses. [Finding](CONTROLS.md#compare-adjacent-runs)

## Checking numerical changes

- [Masked output changes](assets/charts/hidden-values.svg) · A hidden value changed some original outputs. Grouping removed the effect in this fixture. [Finding](CONTROLS.md#what-a-hidden-value-can-change)
- [Small attention graphs](assets/charts/attention-short.svg) · Even the fully visible control changed direction between orders. [Finding](CONTROLS.md#when-masking-costs-more)
- [Causal attention at 64 queries](assets/charts/attention-causal.svg) · The largest causal layout took over twice as long in both orders. [Finding](CONTROLS.md#when-masking-costs-more)
- [Warm rotary graph time](assets/charts/rope-rounding.svg) · Corrected rounding helped at 64 dimensions. Full-width timings changed direction. [Finding](RESULTS.md#vulkan-rope-rounding)
- [Error at position 1,048,000](assets/charts/rope-phase.svg) · Reducing large angles and retaining the remainder reduced rotation error. [Finding](RESULTS.md#rotary-error-at-large-positions)
