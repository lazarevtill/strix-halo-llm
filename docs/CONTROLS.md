---
layout: guide
order: 21
section: Reference
platform: Windows · Vulkan and CPU
title: "Check the controls behind a speed claim"
description: "See which effects survived a reversed run, which varied under load and which only changed numerical results."
keywords: "Windows Vulkan Radeon 8060S synthetic AB BA attention hard mask grouped grid MoE expert dispatch residual fusion KV index copy release CPU timing controls"
---

# Check the controls behind a speed claim

**Would the same choice win if it ran second?** The residual graph took less time at widths one, two and four in both orders. The expert grid looked faster on a repeat, but the first pass told a different story. Neither result establishes a server speedup.

The tests used synthetic inputs on a Radeon 8060S with Windows Vulkan. Each **AB** row ran the original first. Each **BA** row ran it second. The dark bar always shows the original. The [numeric record and calculation](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/controls) cover 38 completed timing processes. Interrupted processes were excluded. These are experimental changes. For the released build, see [rows per expert](RESULTS.md#windows-vulkan-measurements).

## A shorter graph for small batches

Four streams contribute to a weighted sum. The trial combines the activation, projection and weighted sum in one operation. The packed case took **6% to 27% less time** at widths one through four. At eight, one order took 47% longer and the other took 2% less time.

![The fused residual operation took less time in both orders at widths 1, 2 and 4. The two width 8 comparisons disagreed.](assets/charts/residual-mix.svg)

The ordinary path also rounds differently. The CPU reference check covered mutations, restoration and fallback shapes. One width-eight interval had a process CPU to wall time ratio of 0.935. The timing does not isolate why that run slowed down.

## What a hidden value can change

Changing a row that a query cannot see should leave that query’s output alone. Across 73 layouts and four seeds, **negative zero changed the result in 131 of 292 comparisons**. Minus one half changed the same count. Plus one half left the output alone.

![Negative zero and minus one half each changed 131 masked comparisons on the original path. The grouped path had zero differences in all three sets.](assets/charts/hidden-values.svg)

Grouping queries by the positions they could see removed those differences in the fixture. The separate visible controls stayed unchanged. This result establishes a numerical property for one modified row. The next two timing figures test other shader variants.

## When masking costs more

The short test used 256 keys. The last pair leaves all rows visible. The change went from slightly faster to more than twice as slow even on that control. In one process, CPU time fell to 0.742 seconds per wall second for one block. Keep the magnitude uncertain.

![The short attention comparison was slower in both orders with 251 visible keys. The fully visible control changed direction.](assets/charts/attention-short.svg)

The causal test used 64 queries. KV gives the number of key and value rows. D gives the head dimension. With 2,048 rows and dimension 256, the trial took **591 and 600 µs** against **250 and 278 µs**. The smallest case changed direction.

![At the largest tested layout, causal attention took more than twice as long with the trial shader in both orders.](assets/charts/attention-causal.svg)

Both timing fixtures use neutral values for the hidden tail. Matching those outputs alone would miss the numerical problem above.

## Why repeating a grid matters

The trial schedules eight selected experts across several tokens in one GPU grid. At width one the dispatch stays the same, so this row shows run variation. The first pass disagreed at widths four and eight.

![The first grid comparison changed direction at four and eight. Even the unchanged width-one route moved by 57% in one pair.](assets/charts/grid-first.svg)

The repeat favored grouping at widths two, four and eight in both orders. Looking at this repeat alone would flatter the change.

![The repeat favored the grouped grid in both orders for widths two through eight.](assets/charts/grid-repeat.svg)

Sharing one activation across the selected experts changed the pattern again. Every width above one changed direction.

![At two, four and eight, the shared-input grid took longer in the first order and less time in the second.](assets/charts/grid-shared.svg)

Switching the activation path to direct floating-point inputs was a separate comparison. At width eight, both orders took longer. Inputs were chosen to round-trip through the quantized path. That agreement cannot establish accuracy on arbitrary inputs.

![Direct input took about 13% and 6% longer at width eight. The other widths changed direction.](assets/charts/direct-input.svg)

## Compare adjacent runs

A second method alternated two backend contexts within each process. The chart uses the median of 16 adjacent trial-to-original ratios per width. **100% means equal time.** The first two charts include width one, where the routing stays unchanged.

![The ordinary short grid moved by roughly 2% on the unchanged width-one path, similar to the changes at other widths.](assets/charts/paired-short.svg)

![With a shared input, the width-eight grid took 4.63% longer by the median ratio.](assets/charts/paired-shared.svg)

At width 64, the wide grid was quicker in 15 of 16 pairs. Its median saving was 2.40%. At widths 9 and 32, the two process medians disagreed on direction.

![The wide grid saved between 0.81% and 2.40% by the pooled median across four widths.](assets/charts/paired-long.svg)

When the same experts recurred, width 64 saved 1.28% and width nine cost 3.14%. The results depend on the input layout and timing method.

![With repeated experts, the paired medians rose for widths nine and 32 and fell for widths 16 and 64.](assets/charts/paired-hot.svg)

## Copying a cache index

The CPU tracks which positions belong to each sequence. The trial copied an ordered index and visited occupied positions instead of scanning the entire pool. The pool held 1,048,576 positions. Each layout had one process with alternating pairs. Each bar shows one arm’s median.

![The dense clone helped at 8,192 occupied positions and took longer at every larger size tested.](assets/charts/clone-dense.svg)

![At one million scattered positions, median copy time fell from 159.85 to 119.08 ms. At 131,072 it rose slightly.](assets/charts/clone-scatter.svg)

For 131,072 scattered positions the two medians suggest a 4.4% increase, yet the median **within-pair** change was a 2.3% reduction. Pairing matters when host load drifts. At one million scattered positions, the clone won all 16 pairs.

## Releasing the copied index

The release code stayed identical. These timings start after the copy, so they include the consequences of how the data was arranged. They give no evidence for a different erase algorithm.

![Release times after copying dense entries. The cleanup step used the same code in both cases.](assets/charts/release-dense.svg)

![At one million scattered positions, the same release step took about 200 ms after a scan and 104 ms after a clone.](assets/charts/release-scatter.svg)

Keep the two layouts separate. A single headline percentage would hide the dense copy regression. These CPU tests measured sequence membership. They excluded movement of GPU key and value tensors.

## Evidence limits

All 38 timing processes passed the [telemetry checks](GPU-MONITORING.md). The largest sample gap was 3.579 seconds. Each timed shape had at least two ADLX and two Windows samples. Other applications shared the adapter. The sensor summaries cover full processes, including GPU activity outside the CPU-only work.

The [chart index](CHARTS.md) links each figure to its measurement. Use [the benchmark checklist](BENCHMARKS.md) for first-token delay, overlapping streams and completed tasks.
