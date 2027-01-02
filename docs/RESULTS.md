---
layout: guide
order: 16
section: Reference
platform: Windows · Vulkan and CPU
title: "What the experiments established"
description: "Check Halo Fair kernel timings on the Radeon 8060S and the trade-off between stream pauses and first-token delay."
keywords: "idle slot selection restorable checkpoint LLAMA_HALO_REUSE_IDLE align_edits snapshot ordering Vulkan RoPE phase error range reduction logarithmic frequency step FUSION_EXACT_NORM_MUL_ROPE fma rounding generated shader Pi planPiJobs Node.js Python process planning overhead GGML_VK_INDEXER_SPANS Vulkan tile reuse small key tables crossover CPU pool ends position copy split_four four snapshots pairings advance_snapshot file ordering repeated edits repository history GGML_VK_GATHER_HEADS four heads FMA rounding GGML_VK_GROW_SUBMIT GGML_VK_CURRENT_SUBMIT Vulkan command buffers graph replay GGML_VK_TOPK_REGISTER register packing top-512 AMD RDNA3 Vulkan pooled decode POOLED_DECODE concurrent short long shared cache cells masked top-k selection GGML_VK_TOPK_MASKED prefill prompt batch size GGML_VK_INDEXER_PREFILL graph fusion Q5_1 workgroup size LIGHTNING_INDEXER INDEXER_GATHER repeated rows shared storage physical ID reuse backing rows charts align_pair edited headers shared prefix grouped file prefixes agent snapshots shader compiler Halo Fair Vulkan kernel comparison benchmark MUL_MAT_ID latency TTFT results findings experiments history decisions measured validation checks speed accuracy long context recall quantization reference fidelity task success KLD experimental prefix sharing donor slot deadlock Q5_1 direct gather FLASH_ATTN_EXT ggml_internal_top_k_rows paired rows"
---

# What the experiments established

The [Halo Fair build](BUILD.md#why-use-halo-fair) targets two different delays. The scheduler decides when a streaming client gets another turn. The Vulkan backend decides how fast the GPU can process a particular operation.

## Read the benchmark charts

Find a comparison in the [visual index](CHARTS.md). Download the [CSV](assets/charts/data.csv) or [JSON](assets/charts/data.json) for exact values. The charts start at zero. Shorter bars mean less work, less time or fewer errors. A longer shared prefix is useful. Giving a helper fewer rows can delay the other request. None of these measurements predicts tokens per second.

See [the control runs](CONTROLS.md) for reversed comparisons, mixed results and the masked output check.

| What you want to improve | Measurement | What to check next |
| --- | --- | --- |
| Failed exact rotation checks | [Vulkan RoPE rounding](#vulkan-rope-rounding) | Compare the generated and unfused outputs on your driver |
| A wide graph following a narrow one | [Vulkan submission counts and times](#when-graph-width-changes) | Time both graphs including the return to narrow work |
| Dispatch delay before the first call | [Pi planning time](#time-spent-planning-pi-jobs) | Confirm the pairing and time complete jobs |
| Repeated edits in one workspace | [Unmatched text across two Git histories](#file-order-across-edits) | Response time and correct current files |
| Related agents reading different edits | [Distinct file prefixes](#ordering-edited-files-across-workers) in bytes | First token, fresh tokens and correct tool arguments |
| Selecting a short list from a large cache | [List and mask](#paired-row-selection) in microseconds | How often this operation runs |
| Reading selected cache entries | [Attention](#direct-reads-from-the-kv-cache) in microseconds | Slice count and prompt length |
| Scoring pooled keys | [Fused gather](#gather-and-score-in-one-pass) and [tile size](#when-a-smaller-tile-loses) in microseconds | Graph dispatch, intermediate consumers and table length |
| Adding a third or fourth query | [Four scoring heads](#when-four-scoring-heads-benefit) with shared and separate histories | Two-query slowdowns and exact score bytes |
| Running a lookup beside a long history | [Pooled decode](#one-long-history-alongside-short-requests) in microseconds | Total visible cells and wait for the shorter job |
| Choosing top scores | [Masked top-k selection](#selecting-scores-with-independent-histories) in microseconds | Dense, separate or interleaved visibility |
| Selecting a single row | [Per-lane top-512](#when-faster-selection-changes-the-whole-graph) in microseconds | Connected graph and unchanged controls |
| Loading a large prompt | [Wide query batches](#prompt-scoring-at-larger-batch-sizes) in microseconds | Batch width, key count and cost at 256 queries |
| CPU time preparing each cache step | [Compact bookkeeping](#cpu-work-per-cache-step) in microseconds | Active slots, resident rows and time spent outside the GPU |
| Compiling a shader for first use | [Compiler and pipeline work](#reuse-shader-compiler-output) in milliseconds | End-to-end startup and later calls |

Run `python scripts/benchmark_charts.py --check` to compare the charts with the saved inputs and repeat the offline four-worker test. The [raw Vulkan records](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench) include the slower prototypes and monitoring data.

## Time spent planning Pi jobs

**For two workers reading 116 scripts, median planning time fell from 71.48 ms to 2.55 ms.** The dispatcher now orders each pair in the Node.js process that already holds the files. This saves starting Python and sending the complete snapshots through a pipe. It also puts the ordering work on the Node.js event loop.

![Pi planning on one CPU host. The Python and Node.js medians are 48.98 and 0.06 ms for one file, 71.48 and 2.55 ms for 116 scripts, and 101.76 and 6.39 ms after editing every script.](assets/charts/pi-planning.svg)

| Files per worker | Jobs | Combined bytes | Python median | Node.js median |
| --- | ---: | ---: | ---: | ---: |
| One changed module | 2 | 7,357 | 48.98 ms | 0.06 ms |
| Pi folder | 2 | 81,141 | 50.77 ms | 0.19 ms |
| All 116 scripts | 2 | 1,738,581 | 71.48 ms | 2.55 ms |
| All 116 with different endings | 2 | 1,742,794 | 101.76 ms | 6.39 ms |
| Two folders, 10 files each | 4 | 162,362 | 60.41 ms | 0.32 ms |

**Use the four-job shortcut only when the two pairs are known.** The last row compares automatic grouping against planning two existing pairs separately. Both produced the same records in this test. For an arbitrary set of three or four jobs, keep the full planner so it can compare the available groupings.

Each median covers 48 measurements on one Windows host with Node.js 26.12.1 and Python 3.12. The two runs split launch order evenly. Timing starts with the files in memory and ends when the planner returns. The check verifies the exact serialized bytes for every worker outside the clock. File reads, API calls and generation are outside the measurement. One earlier run overlapped unrelated traffic and is excluded. One accepted run had an extra sample after the process exited. Both accepted runs passed a separate check of the samples inside the process lifetime.

[Repeat the file-only test](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/pi/SNAPSHOTS.md#repeat-the-planning-test) or inspect the [240 paired timings](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/pi/planning.csv). For a real coding task, also time the first useful tool result and the last correct answer.

## Four workers with different files

**In the two-pair fixture, grouping reduced distinct file-prefix bytes by 49.9%.** All four workers still receive exactly the same files as before. This offline test counts the UTF-8 bytes of each complete serialized record once for each distinct preceding path. It measures the opportunity for reuse. Actual cache hits also depend on tokenization, slot state and timing.

![Grouping saves nearly half of distinct record bytes in three examples. Overlapping sets save 14 bytes. Fully distinct files tie.](assets/charts/file-prefixes.svg)

| Four-worker input | Filename order, bytes | Grouped order, bytes |
| --- | ---: | ---: |
| Two pairs, one library version per pair | 32,876 | 16,464 |
| Three share one version, one differs | 32,876 | 16,464 |
| Library first, then edits and a shared note | 16,510 | 16,496 |
| Edits first, then the library and a shared note | 32,918 | 16,492 |
| Every version differs | 32,876 | 32,876 |

A short note shared by three workers can split a pair that shares a much larger library. In the edits-first example, the [previous frequency rule](https://github.com/lazarevtill/strix-halo-llm/blob/92634c7a4d0ae64b44e556efccb27cf297d59ce5/scripts/shared_context.py) produced **24,684 bytes**. Checking every grouping brings that down to **16,492 bytes**. Both versions preserve all four inputs. No inference server runs during this test.

[Try the helper](CACHE.md#group-related-workers-in-one-project) with an unordered snapshot from one authorized project. Then [grade streamed tool arguments](BENCHMARKS.md#check-one-tool-call-per-worker) for all four requests.

### Ordering edited files across workers

**The new ordering reduced distinct prefix bytes in 284 of 413 groups. The other 129 tied.** The three-worker baseline grouped identical files. The four-worker baseline also tried all three pairings. The new planner considers both identical files and matching text inside different versions.

| Workers | Improved | Tied | Previous bytes | New bytes | Reduction |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 134 | 75 | 512,200,333 | 502,178,439 | 1.96% |
| 4 | 150 | 54 | 538,651,879 | 531,038,554 | 1.41% |

![With three workers, the largest saving came from Vulkan code, down from 84,925,924 to 78,628,662 distinct bytes.](assets/charts/edits-three.svg)

![With four workers, all five source groups needed fewer distinct bytes than the pairing baseline.](assets/charts/edits-four.svg)

We replayed [the same two Git histories](#file-order-across-edits) with overlapping groups of consecutive revisions. We skipped unchanged versions within each directory. Two directories had too few revisions. Every worker still received every byte of its own files. The savings count shared starts across serialized inputs. Actual cache hits depend on tokenization, slot state and where the client puts the first differing token.

[Try the planner](CACHE.md#order-edited-files-for-three-or-four-workers) on unordered files. The offline test enumerates every possible file order in 1,750 small cases. It checks that the selected order has the lowest distinct byte count, preserves ownership and survives a change in submission order.

```sh
python scripts/test_four_snapshots.py
python scripts/replay_snapshots.py --edits 3 guide .
python scripts/replay_snapshots.py --edits 4 guide .
python scripts/replay_snapshots.py --edits 3 upstream /path/to/llama.cpp
python scripts/replay_snapshots.py --edits 4 upstream /path/to/llama.cpp
```

Each replay row gives the directory, changed versions, groups, improvements, previous bytes and new bytes.

### Pairing four consecutive revisions

Trying all three pairings saved **1.36%** of distinct prefix bytes over whole-file grouping. Of 204 comparisons, 61 improved and 143 tied. The Vulkan directory accounted for 78% of the savings. The server directory saw no improvement.

![Grouping and pairing tied for server code. Pairing reduced distinct bytes by 5.94% in Vulkan and by less than 1% in each other directory.](assets/charts/four-snapshots.svg)

| Files | Groups of four | Improved | Tied | Bytes saved |
| --- | ---: | ---: | ---: | ---: |
| Field guide repo | 108 | 38 | 70 | 629,240 |
| Server | 8 | 0 | 8 | 0 |
| Vulkan | 16 | 8 | 8 | 5,837,031 |
| Common code | 18 | 5 | 13 | 152,938 |
| Tests | 54 | 10 | 44 | 830,491 |
| **Total** | **204** | **61** | **143** | **7,449,700** |

We used [the same Git histories](#file-order-across-edits), skipped consecutive duplicates within each directory and moved the four-version window forward one change at a time. Windows overlap. Benchmark and Examples had only two versions each.

Each comparison counts the UTF-8 bytes of a shared start once, including matching characters inside a changed record. The [four-worker helper](CACHE.md#pair-four-related-revisions) keeps the original order on a tie or regression. The totals fell from 546,101,579 to 538,651,879 bytes. Each worker still receives all its files. Cache hits and response time require a separate server test.

Run these commands from a full checkout of the public guide. Columns show the number of versions, windows, improvements, grouped bytes and paired bytes.

```sh
python scripts/replay_snapshots.py --four guide .
python scripts/replay_snapshots.py --four upstream /path/to/llama.cpp
```

## Two versions of an edited file

Moving one file can make more of the input reusable. In the largest example below, **5,989 of 6,052 bytes** match from the start when both workers put the same header first. Each still receives its own retry limit and build ID.

![Two edited headers in each snapshot. The common start grows from 75 bytes to 85, 1,561 or 5,989 bytes when the later edit comes first.](assets/charts/edit-prefix.svg)

| Declarations before the build ID | Bytes sent to each worker | Shared bytes by name | Shared bytes with the later edit first |
| ---: | ---: | ---: | ---: |
| 0 | 148 | 75 | 85 |
| 36 | 1,624 | 75 | 1,561 |
| 144 | 6,052 | 75 | 5,989 |

The fixture holds one project note constant and changes both headers. Filename order puts the retry limit near the front. Moving the larger header ahead of it lets the workers share the text up to the changed build ID. The byte count includes JSON formatting and line breaks.

[Try this order](CACHE.md#put-the-later-edit-first) when both snapshots are ready. The chart measures identical UTF-8 text. A server can still replay a long prefix if it lacks a suitable cached state. Measure actual token reuse separately.

## File order across edits

Moving edited files behind unchanged files reduced the unmatched text by **54.3%** across this repository and **26.0%** across six upstream source directories combined. The upstream result depends heavily on the test directory. Of the 106 upstream transitions, 55 improved and 51 got worse. An edit late in a large file can preserve more text if the file stays in place.

![Unmatched bytes fell from 66.0 to 30.2 million in the field guide repo. In upstream common code they rose from 24.45 to 24.76 million.](assets/charts/snapshot-history.svg)

| File set | Snapshots | By filename, bytes | Unchanged first, bytes | Better | Worse |
| --- | ---: | ---: | ---: | ---: | ---: |
| Field guide repo | 111 | 66,049,477 | 30,180,686 | 94 | 14 |
| Upstream server | 11 | 15,613,468 | 14,668,935 | 4 | 6 |
| Upstream Vulkan | 19 | 43,774,828 | 36,630,727 | 10 | 8 |
| Upstream common code | 21 | 24,449,682 | 24,764,754 | 8 | 12 |
| Upstream benchmark | 2 | 206,090 | 216,999 | 0 | 1 |
| Upstream examples | 2 | 697,547 | 697,719 | 0 | 1 |
| Upstream tests | 57 | 145,648,105 | 93,516,237 | 33 | 23 |

Each row starts cold. For each changed snapshot the replay counts UTF-8 bytes after the first difference from its immediate predecessor, including differences inside a file. Ties count in neither outcome column. Both orders send all current files. The chart measures text layout. It cannot predict token boundaries, server eviction, checkpoint availability or time to first token.

[Try the helper](CACHE.md#carry-file-order-across-edits) or [inspect the replay](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/replay_snapshots.py). It walks 116 first-parent revisions ending at [the guide revision](https://github.com/lazarevtill/strix-halo-llm/commit/9ff7f8d2c9de5d2367592e3065099a29edd5643e) and 160 ending at [upstream b13865](https://github.com/ggml-org/llama.cpp/releases/tag/b13865). It reads the listed source and documentation extensions from Git, skipping guide files over 100,000 bytes. Each upstream directory has independent state.

```sh
# Run from the public guide checkout with full history.
python scripts/replay_snapshots.py guide .
python scripts/replay_snapshots.py upstream /path/to/llama.cpp
```

## Returning from a side branch

A reviewer reads a long side branch. When the parent resumes, the server needs a checkpoint at or before the shared prefix. The **gap** is the distance from that checkpoint to the return point. With no checkpoint, the entire prefix counts as a gap.

**Keep the original policy for comparison.** At a four-entry limit, spreading out older checkpoints cut the total gap by 79.7%. It also lost up to 122,880 positions on a short branch. Run a mix of short detours and long reviews before changing the policy.

![Across 576 branches per limit, the four-entry total fell from 28.2 million to 5.7 million positions. Larger lists also reduced the total.](assets/charts/checkpoint-gaps.svg)

| Capacity | Forward better / worse | Spread better / worse | No checkpoint, original → spread |
| ---: | ---: | ---: | ---: |
| 4 | 0 / 120 | 299 / 82 | 312 → 28 |
| 8 | 18 / 168 | 189 / 65 | 96 → 0 |
| 32 | 50 / 144 | 96 / 36 | 0 → 0 |

The CPU test supplies 576 synthetic histories per limit to the extracted C++ retention loop. Forward spaces older entries from the previous checkpoint kept. Spread keeps the latest existing entry when possible and removes the older entry that costs the least over uniformly distributed return points. The chart sums positions across cases. Timing, state compatibility and actual GPU reuse require separate checks.

A separate refresh test exposed an avoidable eviction. A full list can drop its oldest entry before noticing the new checkpoint replaces one already there. [Replay the cases and check the small refresh patch](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/scheduler/checkpoints). It left all 1,728 branch results unchanged and preserved unrelated entries during repeated refreshes.

## Picking an idle slot

Two idle slots match the first 45,056 positions of a request. One has only checkpoints **after** the split. The other can restore position 44,032. If the first slot wins the tie, a request that seemed warm may start at zero.

![Only slot B has a checkpoint before the split at 45,056. Restoring at 44,032 leaves 21,504 positions to process.](assets/diagrams/restore.svg)

**Check the next turn too.** In a different example, moving to another slot saves 256 positions now. The next request needs the branch that move overwrote. It has to repeat 5,120 positions, for a net loss of 4,864.

The trial compares checkpoints when every slot is idle. It switches if the usual choice would start at zero, or if the extra work saved exceeds the suffix the move would replace. This rule protects the branch in the second example. It cannot predict which worker will return.

![Mean positions left in a 65,536-position input fell from 38,434 to 35,252 with two slots and from 31,188 to 24,645 with four.](assets/charts/slot-selection.svg)

| Idle slots | Changed choice helped | Of those, tied on prefix length | Largest saving | Mean left if only this turn mattered |
| --- | ---: | ---: | ---: | ---: |
| 2 | 14 of 100 | 2 | 48,896 | 33,069 |
| 3 | 194 of 1,000 | 17 | 48,896 | 25,513 |
| 4 | 2,154 of 10,000 | 108 | 48,896 | 20,419 |

All amounts are input positions. The CPU replay gives each slot ten synthetic states and weighs every ordered combination equally. The chart compares the original selector with the guarded trial. The last column shows the lower bound on remaining work for this turn among eligible slots. Real workloads have different frequencies, checkpoint costs and memory pressure.

**Would another checkpoint help?** An extra save helped 864 of 6,966 immediate returns in a separate replay. It can evict an older checkpoint. One follow-up request then had to repeat 32,768 positions.

[Run both CPU replays](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/scheduler/slots). The selection change is off by default in the generated source. The extra checkpoint stays in the test. Measure time to first output and the next request to each branch before enabling a change.

## Staggered coding requests

**The existing streams had shorter pauses. The new client waited longer.** In the earlier two-client and four-client trials, a code review prompt arrived while one or three clients were generating. Each test ran twice per setting. Both repetitions at each client count showed this trade-off with the 512-token cap.

The comparison used the longest gap between streamed events across the existing clients and the new client's time to first token. The inputs, arrival schedule and request limits matched. The monitored runs showed no unrelated server requests. The tighter 256-token cap gave inconsistent pauses with two clients.

These were development builds with the same Vulkan row kernel and a physical microbatch of 1,024. The release uses 256. Treat the earlier result as a reason to [repeat the test on the release](SCHEDULING.md#compare-the-same-binary-with-the-cap-off-and-on). A comparison against stock llama.cpp at release settings is still open. Output lengths varied and the timing test did not grade generated code.

## Vulkan kernel comparison

**At eight rows per expert, the operation took 809 µs with automatic dispatch and 1,384 µs with the row kernel disabled.** That is 41.5% less time for this operation in one paired run. Server throughput, first-token latency and answer quality were outside this test.

The [expert-row kernel](OPTIMIZATION.md#experimental-expert-row-dispatch) handles sparse work in 16-row tiles. Larger tiles waste more space when each expert receives very few rows. At higher density, repeatedly loading weights for small tiles can cost more than that saving.

### Windows Vulkan measurements

I used the [published 13733.4.1 binaries](https://github.com/lazarevtill/strix-halo-llm/releases/tag/v13733.4.1) on a Radeon 8060S with driver `32.0.32031.5009`. The only switch changed between timed runs was `GGML_VK_DISABLE_MMID_ROWS`. Both sides used Halo Fair. The test ran synthetic `MUL_MAT_ID` operations with Q4_K weights, F32 activations, 256 experts and 8 selected per input row. No model or prompt was loaded by the test.

| Input rows | Average per expert | Disabled, µs/op | Automatic, µs/op | Time saved |
| ---: | ---: | ---: | ---: | ---: |
| 128 | 4 | 1,368.49 | 777.88 | **43.2%** |
| 256 | 8 | 1,383.87 | 809.47 | **41.5%** |
| 512 | 16 | 1,447.03 | 968.77 | **33.1%** |
| 2,048 | 64 | 2,726.04 | 2,408.28 | 11.7% |
| 8,192 | 256 | 11,647.69 | 10,563.81 | Fallback control |

![At four, eight and sixteen rows per expert, automatic dispatch took 33 to 43 percent less time. The 256-row fallback used the same route in both settings.](assets/charts/expert-rows.svg)

Each cell is the tool's mean time per operation after warm-up. Time saved equals one minus automatic time divided by disabled time. The final row exceeds the Q4_K dispatch ceiling. Both settings use the ordinary path there, yet the timings differed by 9.3%. Treat the modest difference at 64 rows per expert cautiously. The clearest reason to try the kernel is the sparse end of the table.

**Limits.** I retained one pass per setting, disabled first. Three later passes overlapped live server requests and were excluded. The tool regenerates expert assignments between timed iterations. Both settings passed 108 of 108 separate CPU-reference cases, including partial tiles and dispatch boundaries. Those cases check numerical agreement on selected shapes.

**Monitoring.** Both retained passes had 41 valid ADLX samples, no stale pairs and no sensor errors. The Windows sampler captured 42 and 43 samples inside the respective intervals. A resident server, desktop and browser shared the adapter. Slot polling detected no active requests in the retained runs. The [monitoring guide](GPU-MONITORING.md) explains the limits of adapter-wide counters.

### Repeat the operator comparison

Use the ZIP's `bin/test-backend-ops.exe` on an isolated host. Start [ADLX and Windows monitoring](GPU-MONITORING.md#attach-to-an-isolated-run) before each test. Keep the collector running across warm-up and timing. Record the driver, clocks, power, temperature, memory pressure and other work. The following block defines arguments only.

```powershell
$ops = @('-b', 'Vulkan0', '-o', 'MUL_MAT_ID')
$cases = 'type_a=q[456]_K,type_b=f32,.*m=(1|127|129|130|200),n=(1|3|5|9|16|17|21|33|37|70|124|128|132|252|256|260|508|512|516),k=(256|512|768),'
$shapes = 'type_a=q4_K,type_b=f32,n_mats=256,n_used=8,b=0,m=512,n=(128|256|512|2048|8192),k=2048,'
```

1. Open a fresh PowerShell session in the extracted directory. Check for inherited `GGML_VK_*` overrides. Use `GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM=1` in both runs and leave `GGML_VK_FORCE_MMID_ROWS` unset.
2. For automatic dispatch, leave `GGML_VK_DISABLE_MMID_ROWS` unset. For the control, set it to `1`. Start a fresh process for every invocation. A value of `0` still counts as set.
3. With each setting, run `.\bin\test-backend-ops.exe test @ops -p $cases`. Require the selected tests to pass. Check that `Vulkan0` is the intended adapter.
4. Time the disabled setting first and automatic dispatch second with `.\bin\test-backend-ops.exe perf @ops -p $shapes`. Check for five rows and the row-kernel log message only in the automatic run.
5. When a quiet window permits, reverse the order and repeat. Compare the same shapes and keep rejected runs separately. Check [end-to-end coding tasks](BENCHMARKS.md) before recommending a deployment.

## Experimental prefix and Vulkan results

**The slot change addresses stalled requests. The GPU changes target individual operations.** The [experimental overlay](BUILD.md#build-the-experimental-overlay) extends the pinned Halo Fair source. The results below belong to development and experimental builds. The earlier [expert-row comparison](#vulkan-kernel-comparison) used the published 13733.4.1 binaries.

### Why a shared prefix could stall

A slot waiting for a new prefix can still hold its previous conversation. Another request may need that old prefix. If the first slot replaces it too early, the second can wait for tokens that the new request will never produce. An exact-copy split can then prevent the first slot from advancing.

The CPU scheduler regression reproduced the stall. The patch processes dependent requests in reverse assignment order, checks that the donor still owns the same task and validates the prefix before copying. Deferred requests can acquire a slot out of request-ID order. If a usable copy is gone, the receiver continues from its own state.

The separate [four-slot check](BENCHMARKS.md#check-the-experimental-overlay) verified both prefix copies and matched uncached answers. Its timing allowed the old prefix to be copied before replacement. Only the CPU simulation reproduced the exact stall.

![Copy the old prefix from B to C first. Then A can replace the prefix in B. If A disappears, B can resume from its own state.](assets/diagrams/handoff.svg)

The [waiting-loop fixture](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/scheduler/slots#cancel-a-donor-while-another-worker-is-waiting) passed all 912 combinations of 24 slot orders, two task orders and 19 scenarios. It covers cancellation, slot reuse and lost prefixes using short strings. It checks scheduling decisions independently of the cost of copying real cache state.

### Paired row selection

![For 16 queries, paired list and mask work stays under 28 microseconds while the scan reaches 1,031.71 microseconds.](assets/charts/row-selection.svg)

The ordinary grouped path marks candidates and scans the pool. With `GGML_VK_ROWS_PAIR_MIN=8191`, eligible pairs instead sort and compact two lists of 512 selections in shared memory. As the pool grew, the work on those lists stayed nearly constant.

Each cell below gives **microseconds per operation** for `nb=9` and `nb=16`, in that order. The synthetic operation was `ggml_internal_top_k_rows` with `n_group=2`. The two output types use separate rows.

| KV cells | Output | Control, µs | Experimental, µs |
| ---: | --- | ---: | ---: |
| 32,768 | I32 | 24.08 / 24.31 | 12.42 / 12.60 |
| 32,768 | F16 | 30.05 / 30.52 | 13.51 / 13.66 |
| 131,072 | I32 | 84.51 / 89.02 | 12.61 / 12.86 |
| 131,072 | F16 | 107.43 / 109.85 | 13.72 / 13.96 |
| 1,048,576 | I32 | 477.19 / 472.07 | 12.79 / 13.21 |
| 1,048,576 | F16 | 561.49 / 559.64 | 13.73 / 14.18 |

At 1,048,576 cells the operation took **97.2% to 97.6% less time** across the four matched cases. The cell count sets the size of a synthetic tensor. It says nothing about recall or tokens per second in a million-token conversation.

### Direct reads from the KV cache

![Direct cache reads reduce attention time by 54.8, 41.8 and 29.4 percent at 32, 64 and 128 slices.](assets/charts/kv-reads.svg)

Masked padding can make a short row list look expensive enough to justify expanding an entire quantized cache. `GGML_VK_ROWS_DIRECT=1` lets eligible attention operations read the selected rows directly. These `FLASH_ATTN_EXT` cases used Q5_1 keys and values, 32,768 cells, two queries, head size 256, two KV heads, a grouping ratio of eight and a row list of length 4,608.

| Slices | Control, µs/op | Experimental, µs/op | Time saved |
| ---: | ---: | ---: | ---: |
| 32 | 1,074.09 | 485.82 | **54.8%** |
| 64 | 1,664.97 | 968.81 | **41.8%** |
| 128 | 2,814.70 | 1,988.03 | **29.4%** |

The benefit narrowed as slice count rose. The experimental run also covered 131,072 cells. There is no matching control for that size.

### Evidence and limits

- [View the timing rows](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/experimental/bench/timings.csv)
- [Inspect the run settings and sensors](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench)
- [Reproduce the checks](BENCHMARKS.md#check-the-experimental-overlay)

The snapshot spans **162 synthetic timings in 15 runs**, including slower prototypes. It retains 152 ADLX and 134 Windows memory samples. Of those, 105 and 108 fell inside the timed windows respectively. These runs predate the clean release candidate rebuild. Compare using the recorded binary identifiers and rerun on your driver.

- **Checks.** All 523 assertions in 84 server component tests passed. Six Vulkan test runs passed 209 checks in total, including a repeat of six boundary cases. Those checks cover numerical and component behavior. They cannot grade generated code.
- **Method.** Each timing is a mean over the tool's iterations in a single pass, control first. I matched identical shapes from different test builds. The experimental runs enabled all four GPU switches. Traces confirmed the paired and direct paths. These data do not isolate every switch or establish a benefit for tiny tiles or radix selection.
- **Monitoring.** On the Radeon 8060S with Windows driver `32.0.32031.5009`, the paired runs recorded 20 and 6 ADLX samples. The direct runs recorded 4 and 4. Windows recorded 20, 6, 4 and 5 samples inside the same intervals. All four timing runs had complete coverage, no stale pairs and no sensor errors. Slot polling found no overlapping requests. Desktop and browser activity shared the adapter.

For a deployment decision, [repeat the checks with one change at a time](BENCHMARKS.md#check-the-experimental-overlay). A shorter operation only helps when real requests spend enough time in that operation.

## Gather and score in one pass

**Read the compressed rows in the scoring shader.** At 262,144 pooled keys, a two-query graph fell from 1,750.650 to 267.965 µs. That saves about 1.48 ms each time this graph runs. The test includes graph submission. It leaves out the other layers, tokenization and the request queue.

![Two-query gather and scoring time fell by 34% at 8,192 keys and 85% at 262,144 keys.](assets/charts/direct-gather.svg)

| Pooled keys | 2 queries, separate → fused (µs) | 4 queries, separate → fused (µs) |
| ---: | ---: | ---: |
| 8,192 | 83.895 → 55.440 | 87.965 → 66.925 |
| 32,768 | 140.575 → 78.935 | 136.185 → 94.915 |
| 65,536 | 340.540 → 94.270 | 361.980 → 123.860 |
| 131,072 | 922.725 → 168.670 | 931.715 → 235.050 |
| 262,144 | 1,750.650 → 267.965 | 1,757.150 → 415.270 |

The original graph writes a temporary table of expanded keys and reads it back. The candidate looks up selected Q5_1 rows during scoring. It keeps the original graph when another operation needs an intermediate output. At eight queries both arms take the original path. Their timings differed by up to 4.0%.

The [direct gather records](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/gather) include 23 checks per arm and 80 graph timings. All 23 output fingerprints matched. The four performance passes had 40 in-window ADLX and 36 Windows memory samples. The first short correctness pair was repeated because one run fell between sensor readings. Only the complete pair appears in the dataset.

**Use the [layout guard](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/gather-guard) when building the server.** A row pitch or starting offset that splits a 24-byte block can change which bytes the shader reads. The guard keeps these layouts on the original path. All ten extra cases matched across three libraries and the guarded build matched the original 23 fingerprints. A separate three-way replay isolated the 188-byte pitch. Only the previous library fused it. The guarded library correctly kept the standard gather. The timing table predates the guard.

## One long history alongside short requests

**With one long history and one short neighbor, the gather build cut GPU time from 1,847 to 460 µs.** With three short neighbors it took 764 µs, down from 2,038 µs. These are synthetic graph times. They cover row gathering, scoring, selection, packing, indexed attention and synchronization. They exclude other layers, prompt processing and time in the server queue.

![At roughly one million cache cells, elapsed time fell by 80% for one query and 63% for one long query with three short neighbors.](assets/charts/pooled-long.svg)

The long query can see 1,000,415 cache cells. Each additional short query can see about 1,280 of its own cells. The equal-share cases split about one million cells across the whole group. Four queries here do not represent four million cells.

![At roughly 33,000 cells in total, the gather build saved 14.5% to 19.5% across one to four queries.](assets/charts/pooled-short.svg)

The same optimization helped less with shorter histories. To check whether it helps your application, replay a real file review alongside a short lookup and measure [first output and stalls](BENCHMARKS.md#check-whether-a-short-request-can-get-through).

Both builds matched CPU scores and selected rows for all 11 layouts. Attention outputs passed the numerical tolerance check. Each bar averages two processes. We ran the control first and last, with the two candidate runs between them. This compares builds. The [test patch and 44 timings](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/experimental/bench/pooled-decode/README.md) include per-layout monitoring and reproduction steps.

## When a smaller tile loses

![At two queries a smaller tile cut time by 30% at 32,768 keys but cost 14% at both larger sizes.](assets/charts/short-indexer.svg)

A [separate experiment](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/indexer) starts with expanded keys already in memory. Reducing the workgroup from eight positions to two saved 17.135 µs at 32,768 keys. At 262,144 keys it cost 94.870 µs. Keep the original path for large tables unless a matched local test supports the change.

### Where the result changes

![A two-position tile was faster through 65,536 keys. At 81,920 and 98,304 keys it was about 10% slower.](assets/charts/tile-crossover.svg)

With two queries, the smaller tile cut time by 35.4% at 57,344 keys and 20.3% at 65,536. At 81,920 keys it took 10.7% longer. At that same size, three and four queries still benefited. The [140 crossover timings](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/gather) do not establish a single cutoff. All four passes had complete coverage with 76 in-window ADLX and 63 Windows samples. Nine other GPU applications were visible to the collector.

The three GPU charts above use two passes per setting on a Windows Radeon 8060S. The control ran first and last, with the two candidate passes between them. Pooled keys count table entries. Queries count rows of work. Neither axis specifies a context length or a number of users. Check which path ran and measure complete requests before enabling a switch.

## Prompt scoring at larger batch sizes

At 262,144 pooled keys, a tile of eight cut scoring time by **65.4% for eight queries** and **34.1% for 64**. At 256 queries the saving fell to 2.6%. With 32,768 keys, the same 256-query operation took **57.7% longer**. Leave `GGML_VK_INDEXER_PREFILL` unset unless a replay of your batch sizes shows an improvement.

![With 32,768 keys an eight-query tile saved time through 64 queries. At 256 it cost 57.7% more.](assets/charts/prefill-32768.svg)

![With 262,144 keys the time saving fell from 65.4% at eight queries to 2.6% at 256.](assets/charts/prefill-262144.svg)

Each bar averages two runs of one graph. All three paths matched on 29 shapes. The [fixture and full table](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/experimental/bench/prefill/README.md) cover the 16-query tile, a four-query control, 131,072 keys and the sensor records. The results measure the gather and scoring operations. Check end-to-end prompt latency separately.

### Reuse a tile across 32 queries

A different approach helped the 256-query case. One workgroup loads 64 keys and uses them for four groups of eight queries. This keeps the separate gather into F32 and cuts repeated loads in the scorer. At 262,144 keys the whole gather and score graph fell from **23.29 to 13.70 ms**. The reduction was 39.92% in the forward sweep and 42.37% in reverse.

![With four spans the 256-query graph took less time at all three lengths. The 128-query control kept the original route.](assets/charts/spans.svg)

The bars average two processes per setting. With 128 queries the ordinary scorer ran throughout and changed by less than 1% in each comparison. These are pooled keys and rows of one graph. Measure full request latency separately.

To reproduce this path, follow the [four-span patch and dispatch checks](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/spans). Remove `GGML_VK_INDEXER_PREFILL` from the environment, even if set to zero. Compare `GGML_VK_INDEXER_SPANS=4` with the same build and both variables absent. Confirm dispatch in a separate run with tracing enabled.

### When smaller key tables lose

At **128 keys**, four spans took 84.34 µs on average, up from 53.78 µs. At **4,096 keys**, the same change cut time from 287.31 to 261.90 µs. Between those two sizes, the result sometimes changed sign when we reversed the run order.

![For 256 queries, four spans lost at 128 and 1,024 keys and won in both directions at 4,096 keys. Each bar averages two processes.](assets/charts/span-range.svg)

Both span counts saved time at every sampled size from 4,096 keys upward in this test. Keep the experimental 8,192-key minimum for application trials. A separate sweep on the seven-patch backend saved **38.15% and 39.61%** at 262,144 keys with four spans. These reductions apply to one gather and score graph. The 128-query control kept its original path and still varied by up to 7.08%.

The [small and extended sweeps](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/spans/range) include all 108 correctness checks, 102 timings, the test-only guard change and the sensor records for 24 processes.

## Selecting scores with independent histories

Two queries can see the same rows of a cache or entirely different rows. When a 1,024-value tile has fewer than 512 eligible scores, the cutoff for its top 512 entries is already known. The shader skips the histogram rounds and keeps the original ordering for ties. Counting eligible values still takes time.

![With separate spans of 262,144 scores, the extra test saved 45% at two rows and 64% at four. With dense rows it cost about 11%.](assets/charts/masked-selection.svg)

A separate span is one contiguous visible range per query. Two interleaved rows keep exactly half the values per tile, so the shortcut misses. Four interleaved rows keep one quarter and benefit. The number of clients alone cannot predict the outcome.

The [masked top-k experiment](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/experimental/bench/topk-masked/README.md) includes all 56 timings and 80 CPU comparisons. Each bar is the mean of two processes per setting. The original order matched on the 37 cases checked for it. Keep `GGML_VK_TOPK_MASKED` unset until a representative request replay shows a benefit.

## When faster selection changes the whole graph

The GPU picks 512 scores, then uses the winning indices to read values. The experimental shader keeps each candidate in its own lane and writes the winners directly. In two separate driver checks, shared memory per workgroup fell from 8,704 to 512 bytes. That removes two barriers, but selection is only one step in a request.

![The dense selector took 8.3% and 9.4% less time. The long graph saved 1.6% and 2.0%. The short control changed direction and the two-query control stayed within 0.5%.](assets/charts/register-pack.svg)

| Synthetic workload | First pair, off → on | Reverse pair, off → on | Which code ran |
| --- | ---: | ---: | --- |
| Dense selection, 262,144 scores | 126.46 → 115.97 µs | 128.21 → 116.12 µs | New single-row shader when enabled |
| One query, 250,112 keys | 339.23 → 333.83 µs | 339.74 → 333.03 µs | New shader within a larger graph |
| One query, 8,192 keys | 85.22 → 89.54 µs | 88.55 → 86.78 µs | Radix in both runs |
| Two unequal queries, 250,432 keys | 458.07 → 455.98 µs | 459.86 → 460.85 µs | Original selection in both runs |

**Read both controls.** The short graph varied more than the long graph improved. The two-query graph never used the new path. Each row compares two orders on one adapter and driver. The selector and graph use different inputs, so subtracting their times would give a misleading breakdown.

The [patch, 14 runs, correctness checks and sensor readings](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/topk-register) include masked rows, ties and tails. Only this separate source experiment recognizes `GGML_VK_TOPK_REGISTER=1`. Test longer single-query work first and measure the complete request before adopting it.

## Rank each pick once

For 512 selected blocks of four cells each, the regular Vulkan shader computes the same rank for each cell. The experimental shader computes the rank once per pick, then writes all four cells. It replaces nine workgroups with two for each output row.

![Mean graph time in microseconds with the switch off and on. The four ungrouped examples took less time. The grouped control kept the same route.](assets/charts/rank-once.svg)

The horizontal labels give score columns × query rows. Each bar averages two runs. The [patch, probe and all 17 shapes](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/rank-once) show both paired changes. All 14 eligible list and mask graphs took **10.97% to 40.96% less time** across the two run orders. The 256-row grouped control ranged from 2.53% less to 4.21% more time.

Use `GGML_VK_ROWS_RANK_ONCE=1` only in the patched experiment after checking the trace for **8 to 32 ungrouped rows** and the exact layout. Four clients decoding one row each stay on the original shader. The graph starts after selection and ends before attention. Its timing cannot establish application throughput.

## When four scoring heads benefit

**Keep the original route for two queries.** In three long two-query layouts, sharing each key across the four scoring heads increased graph time in both run orders. The fourth layout changed direction. All six layouts with three or four queries took less time in both orders. This is an optional source experiment on Radeon 8060S.

Each head scores the same key against a different query vector. The shader reads the staged key once and updates four accumulators before moving to the next key. Four heads describe work inside a query. The chart labels count queries scheduled together. Each bar is the mean of two process timings. The table gives the range across the two matched comparisons.

![Two-query graphs. Three layouts took longer with the change. The 500,032-row result changed direction between trials.](assets/charts/gather-two.svg)

![Three and four queries. All six layouts took less time with a shared key. At 1,000,064 rows the graph took about 2.36 ms versus 2.56 ms.](assets/charts/gather-wide.svg)

| Queries | Pooled rows | Time with shared key | What to try |
| --- | ---: | ---: | --- |
| 2 | 250,112 to 500,032 | 0.59% less to 2.26% more | Keep the original loop |
| 3 | 250,112 and 750,016 | 7.92% to 9.88% less | Check this width on the target driver |
| 4 | 250,112 to 1,000,064 | 6.45% to 8.51% less | Include a mix of short and long histories |

The count is the total logical rows in one graph. The smaller fixture uses separate histories. The wide fixture maps common prefixes to the same physical rows and keeps suffixes separate. Its largest case uses at most 262,144 physical keys. The graph includes scoring, selection, attention and synchronization. It excludes the rest of the decoder and the API. Use a timed request to measure tokens per second.

### Check the rounding order

The first shader multiplied the sum of four values by one shared weight. That changed 433,833 scores across seven arrays, even though the largest absolute difference was only about 0.00000003. A score change near a tie can change which rows enter the next step.

The corrected shader applies a fused multiply-add to each head in order. All 24 bounded and 14 wide score arrays then matched the original bytes. The [patches, paired runs, telemetry and verifier](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/gather-heads) include the rejected control. The measured patch enables widths two through four with `GGML_VK_GATHER_HEADS=1`. Leave it off for a mixed workload until you test the widths you actually serve.

### Keep the two-query path unchanged

**For mixed workloads, test the [guarded patch](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/gather-heads-34) first.** It shares each key across four scoring heads only when a graph has three or four simultaneous queries and 32,768 to 1,048,640 pooled columns. A server with four slots can still issue a one-query graph. Count the queries that reach the shader.

All eight eligible graphs took less time in both orders. Each original graph is 100% in the chart. Shorter bars mean less time. Each guarded bar averages the two time ratios. This comparison uses a new set of runs, separate from the original two-through-four-query patch above.

![Guarded graph time as a percentage of the original. Savings averaged 3.55% to 9.82% across eight eligible layouts. The largest four-query case took 90.18% of its original time.](assets/charts/gather-guarded.svg)

| Queries | Logical columns | Time saved in the two orders |
| ---: | ---: | ---: |
| 3 | 32,768 | 2.66% and 4.44% |
| 4 | 32,768 | 3.80% and 7.54% |
| 3 | 750,016 | 9.05% and 8.52% |
| 4 | 1,000,064 | 10.88% and 8.75% |

**How much did the controls move?** The other six layouts kept the original loop. Their times varied from 4.93% less to 2.44% more. Treat small changes near the threshold cautiously.

Each setting passed 29 graph checks. All 42 score arrays matched byte for byte. The [timings](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/experimental/bench/gather-heads-34/timings.csv) cover 56 intervals. The four timed processes recorded 184 ADLX and 176 Windows samples during measurement. Other programs used the same adapter. Measure replies through your own API before estimating a change in tokens per second.

### When can agents share a score?

**Check the packed table size first.** The two earlier [row reuse experiments](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/gather-reuse) need more than `floor(rows / 4) + 64` pooled keys. The shader accepts at most 1,048,640. At 4,194,304 backing rows those limits meet, so neither experiment can use the shortcut. Count the rows in the full tensor view, even when a request uses only a fraction of them. For that capacity see [the full-table comparison](#sharing-rows-in-a-full-table).

On smaller tables, two agents can have different suffixes and still refer to the same physical rows in a shared prefix. The probe checks the live row IDs before reusing a score and applies each destination's own mask. Similar wording alone cannot establish that two rows are identical.

![Synthetic graph time relative to baseline. The probe reduced time by 10.77%, 16.45% and 17.59% on equal shared prefixes with two, three and four queries.](assets/charts/gather-reuse.svg)

The chart averages the two run orders. At four equal queries and 1,000,064 keys, graph time fell from 2.39 ms to 1.93 ms in the first pair and from 2.33 ms to 1.96 ms in the reverse pair. The short and uneven two-query cases kept their original routes. The small changes there show run variation.

Separate histories can cost more. In the direct scoring test, four disjoint queries took **2.82% and 4.31% longer** with the probe. The two-query result changed direction between runs. For a mixed workload, check both layouts and measure reply time separately. The [paired data](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/experimental/bench/gather-reuse/summary.csv) cover 32 synthetic comparisons. The [reproduction steps](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/gather-reuse#reproduce-each-variant) include patches, replay checks and sensor records.

### Sharing rows in a full table

A [new experimental patch](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/gather-full-table) checks physical row IDs even with **4,194,304 backing rows**. It can reuse a matching score and still apply each query’s own mask. It checks the current IDs again on replay. A similar question, a common topic or a different file with the same name gives no such guarantee.

![At 135,168 cells per query, matching rows improved three and four shared queries. Two shared queries varied by run order. All separate layouts averaged more time.](assets/charts/gather-full-table.svg)

The chart compares the same tiled kernel with and without row reuse. Each query has a nominal 135,168 cells. Shared histories still have private endings. Separate histories use 64 more active pools in total. Compare the two bars **within each row**. The chart reports graph time, including selection and attention. A key is a logical column, including padding. These counts do not describe a context window.

| Queries | Shared, first order | Shared, reverse order | Separate, first order | Separate, reverse order |
| --- | ---: | ---: | ---: | ---: |
| 2 | 11.74% slower | 1.22% faster | 0.68% slower | 8.34% slower |
| 3 | 9.55% faster | 6.30% faster | 1.42% slower | 0.50% faster |
| 4 | 9.52% faster | 7.67% faster | 0.12% faster | 4.28% slower |

**Start with three or four simultaneous queries that share many physical rows.** In a larger case with four queries and 1,000,064 pooled keys, graph time fell by 15.73% and 16.35%. For two queries or separate histories, keep the original path until a matched test shows a gain.

Against the original kernel, **tiling and row reuse together** cut the four-query graph by 24.17% and 23.21% at 1,000,064 keys. An uneven pair at 250,432 keys took 5.73% and 3.11% longer. Across all 45 comparisons, 24 improved twice, five regressed twice and 16 tied or changed direction. Some shapes repeat.

The [45 comparisons](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/experimental/bench/gather-full-table/summary.csv) include standalone scorer tests. These compare tiling **and** row reuse against the original kernel. With four disjoint queries at 1,000,063 keys, time fell by 12.66% and 9.64%. Turning command replay off still saved 13.82% and 8.74%. Disjoint rows cannot share scores, so that result cannot be attributed to row matching.

Run the [verification and rebuild steps](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/gather-full-table#verify-and-rebuild-on-windows) before adapting the patch. The fixtures use synthetic data. Measure answer quality, first-token latency and total completion time separately before changing a server.

## CPU work per cache step

![Compact bookkeeping cut the median CPU step from 2,290 to 227 microseconds for two active slots and from 2,607 to 518 for four.](assets/charts/host-bookkeeping.svg)

| Active slots | Control (µs) | Compact (µs) | Saved per step (ms) |
| ---: | ---: | ---: | ---: |
| 1 | 2,197.1 | 115.3 | 2.08 |
| 2 | 2,289.9 | 226.7 | 2.06 |
| 4 | 2,607.0 | 518.4 | 2.09 |

The CPU tracks which pooled rows changed and where padding can go. The [compact implementation](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/compact) keeps a short list for small updates and tracks free positions as rows change. It falls back to the original arrays when a batch touches more than 16 distinct representatives.

The chart fixes four slots, 131,073 resident rows per slot and one shared stream of 4,194,304 cells. Each bar is the median of eight samples of eight synthetic steps. Both settings passed 9,574 checks against the reference. The harness uses mock storage and the real host functions. It excludes GPU execution, network delay and model inference. A two-millisecond CPU saving only shortens a request when that work delays the next operation.

### When 16 inline marks run out

A wide input batch can change many pooled rows in one step. The CPU keeps a list of their positions. A 16-entry list overflowed for all the wide batches here, which needed 63 to 67 entries. Fresh state then required a 16 MiB lookup array. A list with 80 entries avoided that allocation. One token per active slot fit either list.

![With 80 marks, fresh prefill takes 61.76% of the CPU time at 16. Fresh mixed batches take 63.84%. Fresh decode takes the same time.](assets/charts/inline-marks.svg)

The chart uses paired ratios. Divide the time at 80 by the time at 16 for each pair, then take the median across four starting alignments. Each bar at 16 equals 100%. A fresh step creates new bookkeeping state. A retained step reuses it. Mixed batches send one token to each helper and the rest to the large input.

| CPU work | Pairs per state | Less time with fresh state | Less time with retained state |
| --- | ---: | ---: | ---: |
| Prefill | 160 | 38.24% | 15.10% |
| Mixed batch | 64 | 36.16% | 15.13% |
| Decode | 128 | 0.00% | 0.30% |

The [fixture, checks and 1,056 timing pairs](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/compact-offsets) include 352 more pairs for input filling alone. Eight pairs share a process. The grouped decode results vary by less than 1% in either direction across alignments. The test excludes GPU work and server requests. Measure the whole request before changing a serving configuration.

### Skip a copy of pool positions

At one query per sequence, the CPU spent **25.98% less time filling inputs** with 80 inline marks. The old code copied the last position of every complete pool into a temporary array. The new code looks up that position only when a search needs it. At 16 marks the reduction was 25.88%. Each figure is the median reduction across 264 paired measurements.

![Four contiguous sequences of 1,048,576 positions took 5,364.50 µs per fill with the copy and 3,360.60 µs reading in place.](assets/charts/pool-end.svg)

The bars show median times from eight pairs per contiguous layout at limit 80. The [patch, fixture and all 1,056 pairs](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/pool-end) also cover shared, reordered and tied positions. At 256 total queries the median saving fell to 10.57% at limit 80 and 6.79% at 16. Of 528 wide pairs, 87 got slower. Run both orders on your layouts. This test excludes GPU work and request handling.

### Four histories through the cache

Does skipping the copy still help after batch setup and cache updates? **With four active sequences at 1,048,576 positions each, the measured CPU stages took 1.15 and 1.28 ms less per batch.** With one short sequence at 8,192, the same change added 4.70 and 13.70 µs. The first comparison used the same linked objects except for the input writer.

![At four full histories, CPU stages took 5.11 and 5.22 ms before the change and 3.96 and 3.94 ms after it. In a separate standalone build the reference varied from 5.26 to 7.96 ms.](assets/charts/pool-integration.svg)

Each row shows the median of eight one-token steps per active sequence. A copies pool ends. B looks them up in place. We reversed the order and repeated the test in a standalone build. The standalone reference varied enough to move the apparent gain from 33.38% to 56.05%. Keep those comparisons separate.

The [C++ probe and build recipe](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/pool-integration) check eight tensors with synthetic positions. Compare [the original timings](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/experimental/bench/pool-integration/results.md) with the [standalone replay](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/halo-fair/experimental/bench/pool-integration/static/results.md). Both exclude GPU computation, network delays and queueing. Use request traces to check how often the writer actually runs before estimating an end-to-end gain.

## When graph width changes

**On the Radeon 8060S, changing the submission budget cut time for a width-1 graph followed by width 64 from 10.81 to 10.12 ms.** The larger graph used 8 submissions instead of 160. With widths 1 and 256 the same policy saved 0.74 ms per pair, while the first graph alone took 0.04 ms longer.

The backend estimates how much work goes into each Vulkan submission from the last graph it recorded. A narrow graph can leave a small budget for a wide one. The [discussion in the halo-box fork](https://github.com/halo-box/strix-llama.cpp/pull/356) motivated two separate patches. **Current** estimates the graph at each recording. **Growth** updates the estimate only for large increases in eligible matrix workloads. Replaying recorded buffers skips that choice.

![Elapsed time for eight pairs of graphs, each tested with its patch off and on. Both orders were faster for transitions from narrow to wide.](assets/charts/submit-pair.svg)

| Growth test | Off | On | Reduction, off first | Reduction, on first |
| --- | ---: | ---: | ---: | ---: |
| 1 → 256 | 20.876 ms | 20.132 ms | +3.77% | +3.36% |
| 1 → 256, no replay | 21.353 ms | 20.484 ms | +3.70% | +4.43% |
| 2 → 256 | 21.127 ms | 20.310 ms | +3.76% | +3.98% |
| 4 → 256 | 21.593 ms | 20.735 ms | +4.05% | +3.90% |
| 1 → 64 | 10.810 ms | 10.116 ms | +6.43% | +6.43% |
| 1 → 1 | 3.237 ms | 3.210 ms | +1.38% | +0.31% |
| 256 → 256 | 37.170 ms | 37.211 ms | -0.24% | +0.02% |

Each pair consists of two synchronized graphs. Each graph chains 160 matrix multiplies. Width counts input columns. The equal-width controls kept the same submission counts in both settings. The mean changed by only 0.11% at width 256 throughout. The 95th percentile went from 37.95 to 39.48 ms in one order and from 37.79 to 39.39 ms in the other. Test tail latency before enabling the patch for sustained batches.

### Check the first graph separately

![First-graph time for seven cases starting with widths one through four. At widths 1, 2 and 4 followed by 256 with replay, the narrow graph took longer on average.](assets/charts/submit-first.svg)

For a coding assistant, measure the pause in the active answer when the next prompt arrives. Keep a change only if the active stream and the new request both meet their latency targets. These graphs isolate submission overhead and GPU execution. They cannot predict server tokens per second or time to a usable answer.

The [patches, timing records and verifier](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/submit-transitions) cover 20,230 timed pairs in 32 timing processes plus 16 CPU-reference runs. Repetitions in one process share caches. The table weights processes equally. Both patches default off and require a separate build. Use `GGML_VK_GROW_SUBMIT` or `GGML_VK_CURRENT_SUBMIT` only with the matching patch.

## Vulkan RoPE rounding

**The two-line shader change fixed three exactness failures.** On a Radeon 8060S with Windows driver `32.0.32031.5009`, the upstream suite went from 171/174 to 174/174. Each build also passed 511 wider cases and skipped the same BF16 to FP16 conversion. The CPU ran all 512.

The generated shader combines two products to rotate a pair of values. Explicitly fusing the first product made every output bit match the unfused GPU reference. Across 18,677,760 values, the original shader differed in 933,918 and the opposite order differed in 3,331,816. The largest absolute difference was just 4.77 × 10⁻⁷. A failed exactness test alone cannot predict answer quality.

![Warm Vulkan graph time in microseconds. Corrected generation wins in both orders at 64 dimensions. All three full-width comparisons reverse direction.](assets/charts/rope-rounding.svg)

The chart compares two correct paths. Each bar averages two runs. With 64 of 256 dimensions rotated, the generated graph took **1.86% to 4.97% less time** than the handwritten graph in both orders. With all 256 dimensions rotated, the winner changed with the order at 1, 4 and 33 token rows.

Use the [patch, raw counts and offline verifier](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/rope-rounding) to check your driver. These are warm graph times. The probe changes the base position to 1,048,000 without allocating a long history. It gives no API token rate. Released binaries are unchanged.

### Rotary error at large positions

Matching the unfused graph answers one question. How close are both outputs to the mathematical rotation? At a base position of **1,048,000**, a sequence of three changes lowered relative RMS error from **1.6374% to 0.5388%** against a binary64 reference.

![Relative RMS error at base 1,048,000 fell as the shader reduced the angle, retained the multiplication remainder and used a logarithmic frequency step. The same rounding-only control appears on each row.](assets/charts/rope-phase.svg)

The first change brings the angle close to zero before computing sine and cosine. The second recovers the rounded part of position times frequency. The last changes the way the CPU and GPU share the frequency calculation. Across 76,800 neighboring steps the largest error in the change of phase fell from 0.10006 to 0.0000005825 radians. Absolute phase error still reached 0.03987 radians.

**The timing result was mixed.** At 33 rows the last variant took 8.83% more time in one direction and 5.90% less in reverse. A large position index needs only a small test vector here. Testing answer quality with long histories requires a separate workload.

The [rotary precision experiment](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/rope-phase) provides the ordered patches, independent reference calculation, 1,152 error records and all 30 measured intervals.

## Reuse shader compiler output

![Shader compilation falls from 1,678.7 to 681.3 milliseconds. Pipeline creation takes 7.2 and 6.1 milliseconds.](assets/charts/compiler.svg)

A [separate source experiment](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/halo-fair/experimental/bench/codegen) ran the same 56 matrix and epilogue cases with three settings. For identical shader inputs, a small RAM cache handled **24 of 44** generated variants. Summed compiler time in the performance passes fell from **1,678.7 to 681.3 ms**. Driver pipeline creation is a separate cost. These measurements cover compiler work. A separate application test is needed to establish any change to token rate.

All three settings passed their CPU-reference checks. The downloadable release candidate does not include this experiment. Use the raw run settings and timings to distinguish startup work from steady-state execution.

## From one stream to four

| Observation | Decision | Recheck on your hardware |
| --- | --- | --- |
| Windows GPU readings disagreed with vendor telemetry | Keep [ADLX and Windows traces](GPU-MONITORING.md) together | Verify clock freshness, other GPU work and return codes |
| The same slot display could describe different total capacities | Check [allocation and request limits](MULTI-USER.md) separately | Read both the startup log and API metadata |
| Larger prompt batches could interrupt active decoding | Bound the work between output tokens in the [mixed scheduler](SCHEDULING.md) | Compare longest pause with the incoming request's delay |
| A speculative path adds verification and state work | Keep [ordinary decoding as the control](SPECULATION.md) | Repeat under concurrent load and after a client exits |
| Follow-ups could spend time rebuilding inputs | Stabilize the [shared prefix](CACHE.md) and limit extra host snapshots | Compare a replay with a real appended turn |
| Cache precision and microbatch size affect different allocations | Test [buffer size and scratch memory](OPTIMIZATION.md) independently | Verify retrieval and tool correctness after each change |
| A client could list routes yet fail on its first turn | Check [provider version and actual tool execution](CLIENTS.md) | Test the route, a file read and a second turn |

## What was checked separately

- **Concurrent requests.** Independent markers, repeat requests, occupied slots and overlapping gateway calls check different aspects of concurrency. Short prompts can exercise all slots without approaching the context ceiling.
- **Long-context retrieval.** A separate deep retrieval exercise cannot establish recall on four simultaneously full windows. Start at modest depths, then increase the real token count after templating.
- **Coding.** Transport completion, correct tool selection and passing generated tests have separate failure modes. Keep all failed and truncated cases in the score.
- **Cold starts.** Changing the binary or restarting a server clears useful state. Preserve the cold measurement and label later repetitions.

## Separate precision from task quality

The [fixed-corpus comparison](BENCHMARKS.md#compare-quantization-fidelity-on-a-fixed-corpus) measured how closely each candidate reproduced the same reference probabilities. It could inform a trade-off between reference fidelity and generation speed on that workload. It left three questions open.

- **Task success.** Did the change improve generated edits, tool selection or retrieval? Test the same independent cases with fixed scoring rules. The earlier cross-model quality ranking remains withdrawn.
- **Cause.** Which change affected fidelity? Comparing two complete quantization recipes cannot isolate the contribution of higher precision in selected tensors. Vary that choice alone to test it.
- **Generalization.** Does the difference persist on other codebases? Repeat the comparison on independent corpora and report each result privately. The original comparison did not establish variation across runs or corpora.

When a candidate has lower mean KLD but slower generation, record both effects. Compare time to a passing test on the intended client workload. Use the [KLD interpretation guide](BENCHMARKS.md#interpret-the-kld-comparison) to check the denominator and the scope of any uncertainty claim.

## Decide whether to adopt a change

Keep a baseline, a single changed variable and a rollback command. Compare the slowest client and completed tasks at the same input sizes. Check latency, memory, correctness and failures together. A gain that disappears with a second client belongs in a single-user profile only.

Per-model results and deployment settings stay in private records. The [benchmark protocol](BENCHMARKS.md) gives the definitions needed to make your own comparison. See the [remaining validation work](ROADMAP.md).
