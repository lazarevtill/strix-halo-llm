---
layout: guide
order: 20
section: Measure
platform: Windows and file comparisons
title: "Browse the benchmark charts"
description: "Find a graph by task, read its main result and follow the evidence behind each comparison."
keywords: "chart explorer performance data visual guide download CSV JSON GPU Vulkan cache CPU scheduler charts controls infographics Windows Linux platform backend evidence operating system"
---

# Browse the benchmark charts

Choose a chart to see the two measurements side by side. Each finding links to the test conditions, including the cases where the change made things slower.

[Download CSV](assets/charts/data.csv) · [Download JSON](assets/charts/data.json) · [How to measure TPS](BENCHMARKS.md#calculate-tps)

## Choose a chart

The graphs compare input sizes, operations or numerical checks. **None predicts server TPS.** In paired runs, AB means the control ran first and BA means it ran second.

## Platform labels

**Windows · Vulkan** covers graphics operations, compiler work and numerical checks. **Windows · CPU** covers host timings. **Windows · CPU replay** counts decisions or positions without measuring GPU time. **Platform independent** counts file bytes. It makes no claim about speed on either OS.

The [Linux launcher is a draft](PLATFORMS.md#linux). This collection has no Linux inference measurements.

## How to read the bars

Read each pair left to right in the table, or top to bottom in the graph. Dark bars show the control and red bars show the candidate. Red identifies the series, regardless of which one wins.

| Goal | How to read the change |
| --- | --- |
| **Lower is better** | A negative change means less time, less repeated input or fewer errors. A time ratio below 100% beats the baseline. |
| **Higher is better** | A positive change in the matching prefix means more input can potentially be reused. |
| **Trade-off** | Smaller batches can help a waiting worker reply earlier while the larger job waits longer. Compare both delays. |

The change is relative to the control. A tie at zero has no meaningful percentage. The chart marks it unchanged and the CSV leaves the percentage blank. Match the input and check accuracy before treating a time saving as a win.

## Choosing a build

- [Rows per expert](assets/charts/expert-rows.svg) · *Windows · Vulkan* · Automatic dispatch helped most at 4 to 16 rows per expert. Both settings use the same fallback at 256. **Lower is better** · The same expert operation finishes sooner. [Finding](RESULTS.md#windows-vulkan-measurements)
- [First-use work in the test](assets/charts/compiler.svg) · *Windows · Vulkan* · Reusing shader output cut compilation time. Driver pipeline creation changed little. **Lower is better** · The shader or pipeline is ready sooner. [Finding](RESULTS.md#reuse-shader-compiler-output)
- [Time for two graphs](assets/charts/submit-pair.svg) · *Windows · Vulkan* · Narrow graphs followed by wide ones finished sooner in both orders. **Lower is better** · Both graphs finish in less total time. [Finding](RESULTS.md#when-graph-width-changes)
- [First graph in the pair](assets/charts/submit-first.svg) · *Windows · Vulkan* · The first graph in a faster pair sometimes took longer. **Lower is better** · The first graph finishes sooner, even in a pair. [Finding](RESULTS.md#check-the-first-graph-separately)
- [Four-way residual mix](assets/charts/residual-mix.svg) · *Windows · Vulkan* · The fused graph helped at widths one through four. At eight, the order mattered. **Lower is better** · The four streams combine in less time. [Finding](CONTROLS.md#a-shorter-graph-for-small-batches)

## Sharing work across agents

- [Pi snapshot planning](assets/charts/pi-planning.svg) · *Windows · CPU* · Planning the same file groups took less CPU time in the client. **Lower is better** · The client spends less time preparing jobs. [Finding](RESULTS.md#time-spent-planning-pi-jobs)
- [Distinct file prefixes](assets/charts/file-prefixes.svg) · *Platform independent* · Grouping helped related snapshots. Four different inputs tied. **Lower is better** · Fewer distinct bytes mean less duplicate input. [Finding](RESULTS.md#four-workers-with-different-files)
- [Shared start after two edits](assets/charts/edit-prefix.svg) · *Platform independent* · Put the later edit first when identical text extends farther into that file. **Higher is better** · A longer identical start allows more reuse. [Finding](RESULTS.md#two-versions-of-an-edited-file)
- [Text after the first change](assets/charts/snapshot-history.svg) · *Platform independent* · The same ordering helped one repository and slightly hurt another. **Lower is better** · Fewer bytes fall outside the shared start. [Finding](RESULTS.md#file-order-across-edits)
- [Three edited snapshots](assets/charts/edits-three.svg) · *Platform independent* · Aligning similar file versions cut the most duplicate text in the Vulkan sources. **Lower is better** · Three workers repeat less file content. [Finding](RESULTS.md#ordering-edited-files-across-workers)
- [Four edited snapshots](assets/charts/edits-four.svg) · *Platform independent* · All five code groups needed fewer distinct bytes after alignment. **Lower is better** · Four workers repeat less file content. [Finding](RESULTS.md#ordering-edited-files-across-workers)
- [Four consecutive revisions](assets/charts/four-snapshots.svg) · *Platform independent* · Pairing helped Vulkan sources most. Server code tied. **Lower is better** · The four revisions repeat less file content. [Finding](RESULTS.md#pairing-four-consecutive-revisions)

## Keeping other requests moving

- [Rows before the helper can reply](assets/charts/helper-batches.svg) · *Windows · CPU replay* · Letting a helper finish a small batch delays work on the large request. **Trade-off** · Fewer rows favor the helper over the long job. [Finding](SCHEDULING.md#when-a-helper-gets-the-first-row-but-still-waits)
- [Mean remaining input](assets/charts/slot-selection.svg) · *Windows · CPU replay* · A restorable checkpoint can beat a longer match on another slot. **Lower is better** · Fewer input positions remain to process. [Finding](RESULTS.md#picking-an-idle-slot)
- [Total gap on return](assets/charts/checkpoint-gaps.svg) · *Windows · CPU replay* · Spreading checkpoints reduced the total gap on return. Some branches still lost. **Lower is better** · Less input must be replayed after a branch. [Finding](RESULTS.md#returning-from-a-side-branch)
- [About 33K cache cells](assets/charts/pooled-short.svg) · *Windows · Vulkan* · Gathering selected rows saved time at all four short layouts. **Lower is better** · The same short cache lookup finishes sooner. [Finding](RESULTS.md#one-long-history-alongside-short-requests)
- [One million cache cells](assets/charts/pooled-long.svg) · *Windows · Vulkan* · A short request can still face the cost of scanning a long neighbor. **Lower is better** · The same long cache lookup finishes sooner. [Finding](RESULTS.md#one-long-history-alongside-short-requests)

## Managing the cache on the CPU

- [CPU work per cache step](assets/charts/host-bookkeeping.svg) · *Windows · CPU* · Compact tracking reduced the CPU time for each cache step. **Lower is better** · The CPU spends less time managing each step. [Finding](RESULTS.md#cpu-work-per-cache-step)
- [CPU time by batch and state](assets/charts/inline-marks.svg) · *Windows · CPU* · More inline space helped fresh prefill. Fresh decode stayed level. **Lower is better** · Below 100% beats the 16-mark CPU time. [Finding](RESULTS.md#when-16-inline-marks-run-out)
- [CPU input fill at limit 80](assets/charts/pool-end.svg) · *Windows · CPU* · Reading positions in place avoided a copy across full histories. **Lower is better** · The CPU fills the same input buffer sooner. [Finding](RESULTS.md#skip-a-copy-of-pool-positions)
- [CPU stages at four full histories](assets/charts/pool-integration.svg) · *Windows · CPU* · The integrated four-history path saved time in both orders. **Lower is better** · The same four histories take less CPU time. [Finding](RESULTS.md#four-histories-through-the-cache)
- [Copy a dense index](assets/charts/clone-dense.svg) · *Windows · CPU* · An index copy lost at every size above the smallest dense case. **Lower is better** · The CPU copies the same dense index faster. [Finding](CONTROLS.md#copying-a-cache-index)
- [Copy scattered entries](assets/charts/clone-scatter.svg) · *Windows · CPU* · The largest scattered index favored copying. The middle case depended on how pairs were summarized. **Lower is better** · The CPU copies the same scattered entries faster. [Finding](CONTROLS.md#copying-a-cache-index)
- [Release dense entries](assets/charts/release-dense.svg) · *Windows · CPU* · Both sides ran the same cleanup after different copies. **Lower is better** · The CPU frees the same dense entries sooner. [Finding](CONTROLS.md#releasing-the-copied-index)
- [Release scattered entries](assets/charts/release-scatter.svg) · *Windows · CPU* · The prior copy changed how much time the same cleanup took. **Lower is better** · The CPU frees the same scattered entries sooner. [Finding](CONTROLS.md#releasing-the-copied-index)

## Reading and scoring fewer rows

- [List and mask for 16 queries](assets/charts/row-selection.svg) · *Windows · Vulkan* · Pairing rows removed most of the long scan for 16 queries. **Lower is better** · The list and mask are ready sooner. [Finding](RESULTS.md#paired-row-selection)
- [Attention over 32,768 cells](assets/charts/kv-reads.svg) · *Windows · Vulkan* · Reading the selected cache rows directly helped at all three slice counts. **Lower is better** · Attention reads the same cache rows faster. [Finding](RESULTS.md#direct-reads-from-the-kv-cache)
- [Gather and score two queries](assets/charts/direct-gather.svg) · *Windows · Vulkan* · Combining gather and scoring helped more as the key table grew. **Lower is better** · Reading and scoring the same keys takes less time. [Finding](RESULTS.md#gather-and-score-in-one-pass)
- [Scoring two queries](assets/charts/short-indexer.svg) · *Windows · Vulkan* · A smaller tile helped short key tables and lost at larger sizes. **Lower is better** · The same two queries finish scoring sooner. [Finding](RESULTS.md#when-a-smaller-tile-loses)
- [Two queries on expanded keys](assets/charts/tile-crossover.svg) · *Windows · Vulkan* · Two positions per tile won through 65,536 keys and lost at 81,920. **Lower is better** · The same two queries finish scoring sooner. [Finding](RESULTS.md#where-the-result-changes)
- [Prompt scoring at 32,768 keys](assets/charts/prefill-32768.svg) · *Windows · Vulkan* · An eight-query tile helped smaller batches but lost at 256 queries. **Lower is better** · The same prompt batch finishes scoring sooner. [Finding](RESULTS.md#prompt-scoring-at-larger-batch-sizes)
- [Prompt scoring at 262,144 keys](assets/charts/prefill-262144.svg) · *Windows · Vulkan* · The benefit shrank as query count increased. **Lower is better** · The same prompt batch finishes scoring sooner. [Finding](RESULTS.md#prompt-scoring-at-larger-batch-sizes)
- [Reusing a Vulkan key tile](assets/charts/spans.svg) · *Windows · Vulkan* · Reusing a tile saved work in each 256-query graph. **Lower is better** · The same set of keys takes less time to score. [Finding](RESULTS.md#reuse-a-tile-across-32-queries)
- [Smaller key tables](assets/charts/span-range.svg) · *Windows · Vulkan* · Very small tables lost. Both orders favored four spans at 4,096 keys. **Lower is better** · A fixed batch scores the key table sooner. [Finding](RESULTS.md#when-smaller-key-tables-lose)

## Sharing reads across queries

- [Two queries in one graph](assets/charts/gather-two.svg) · *Windows · Vulkan* · Sharing a key across heads had no reliable win at two queries. **Lower is better** · The same two queries finish scoring sooner. [Finding](RESULTS.md#when-four-scoring-heads-benefit)
- [Three or four queries](assets/charts/gather-wide.svg) · *Windows · Vulkan* · All six wider layouts finished sooner with shared keys. **Lower is better** · The same wider batch finishes scoring sooner. [Finding](RESULTS.md#when-four-scoring-heads-benefit)
- [Graph time by query count](assets/charts/gather-guarded.svg) · *Windows · Vulkan* · Restricting the change kept the two-query route intact. **Lower is better** · Below 100% means less time than the original. [Finding](RESULTS.md#keep-the-two-query-path-unchanged)
- [Repeated rows in a graph](assets/charts/gather-reuse.svg) · *Windows · Vulkan* · Identical row IDs let related queries share scoring work. **Lower is better** · Below 100% means less time than the baseline. [Finding](RESULTS.md#when-can-agents-share-a-score)
- [4,194,304 backing rows](assets/charts/gather-full-table.svg) · *Windows · Vulkan* · Separate histories paid for checking IDs without sharing enough work. **Lower is better** · Below 100% means less time than the tiled path. [Finding](RESULTS.md#sharing-rows-in-a-full-table)
- [Select 512 of 262,144 scores](assets/charts/masked-selection.svg) · *Windows · Vulkan* · A visibility check helped separate spans and added cost to dense rows. **Lower is better** · Choosing the same 512 scores takes less time. [Finding](RESULTS.md#selecting-scores-with-independent-histories)
- [Time to expand selected rows](assets/charts/rank-once.svg) · *Windows · Vulkan* · Computing each rank once saved time for four ungrouped cases. **Lower is better** · The same selected rows are ready sooner. [Finding](RESULTS.md#rank-each-pick-once)
- [Per-lane top-512 selection](assets/charts/register-pack.svg) · *Windows · Vulkan* · The isolated selector gained more than the whole graph. **Lower is better** · The same selection or graph takes less time. [Finding](RESULTS.md#when-faster-selection-changes-the-whole-graph)

## Grouping expert launches

- [One expert grid, first pass](assets/charts/grid-first.svg) · *Windows · Vulkan* · Run order reversed the result at widths four and eight. **Lower is better** · The selected experts finish the same work sooner. [Finding](CONTROLS.md#why-repeating-a-grid-matters)
- [One expert grid, repeat](assets/charts/grid-repeat.svg) · *Windows · Vulkan* · A second pass favored one grid at widths two through eight. **Lower is better** · The repeated expert calculation takes less time. [Finding](CONTROLS.md#why-repeating-a-grid-matters)
- [One grid, shared inputs](assets/charts/grid-shared.svg) · *Windows · Vulkan* · Shared activations gave a different result in each order above width one. **Lower is better** · Experts process the shared input in less time. [Finding](CONTROLS.md#why-repeating-a-grid-matters)
- [Direct float inputs](assets/charts/direct-input.svg) · *Windows · Vulkan* · Direct floating-point inputs cost more at width eight in both orders. **Lower is better** · The same expert products take less time. [Finding](CONTROLS.md#why-repeating-a-grid-matters)
- [Paired short grids](assets/charts/paired-short.svg) · *Windows · Vulkan* · Small changes were similar to variation on the unchanged path. **Lower is better** · Below 100% means less time per short grid. [Finding](CONTROLS.md#compare-adjacent-runs)
- [Paired shared inputs](assets/charts/paired-shared.svg) · *Windows · Vulkan* · The shared-input route took longer at width eight. **Lower is better** · Below 100% means less time for the same input. [Finding](CONTROLS.md#compare-adjacent-runs)
- [Paired wide grids](assets/charts/paired-long.svg) · *Windows · Vulkan* · The grouped route won 15 of 16 pairs at width 64. **Lower is better** · Below 100% means less time per wide grid. [Finding](CONTROLS.md#compare-adjacent-runs)
- [Paired repeated experts](assets/charts/paired-hot.svg) · *Windows · Vulkan* · Repeated expert IDs produced a mix of small gains and losses. **Lower is better** · Below 100% means faster repeat calculations. [Finding](CONTROLS.md#compare-adjacent-runs)

## Checking numerical changes

- [Masked output changes](assets/charts/hidden-values.svg) · *Windows · Vulkan* · A hidden value changed some original outputs. Grouping removed the effect in this fixture. **Lower is better** · Fewer checks find an effect from a hidden row. [Finding](CONTROLS.md#what-a-hidden-value-can-change)
- [Small attention graphs](assets/charts/attention-short.svg) · *Windows · Vulkan* · Even the fully visible control changed direction between orders. **Lower is better** · The same short attention step finishes sooner. [Finding](CONTROLS.md#when-masking-costs-more)
- [Causal attention at 64 queries](assets/charts/attention-causal.svg) · *Windows · Vulkan* · The largest causal layout took over twice as long in both orders. **Lower is better** · The same 64 queries take less time to process. [Finding](CONTROLS.md#when-masking-costs-more)
- [Warm rotary graph time](assets/charts/rope-rounding.svg) · *Windows · Vulkan* · Corrected rounding helped at 64 dimensions. Full-width timings changed direction. **Lower is better** · The same rotation takes less time to compute. [Finding](RESULTS.md#vulkan-rope-rounding)
- [Error at position 1,048,000](assets/charts/rope-phase.svg) · *Windows · Vulkan* · Reducing large angles and retaining the remainder reduced rotation error. **Lower is better** · Less error means a closer match to the reference. [Finding](RESULTS.md#rotary-error-at-large-positions)
