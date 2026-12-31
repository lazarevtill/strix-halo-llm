# CPU pool bookkeeping with 16 or 80 inline marks

The [compact implementation](../compact/) normally stores 16 fresh pool representatives inline. The [one-line patch](compact80.patch) raises that limit to 80. On this synthetic CPU workload the wider array reduced the median time of a fresh prefill step by **36.5% to 39.7%** across four alignments. One-token-per-slot decode changed by less than 1% in each grouped median. The experiment measures only host bookkeeping and input generation. It cannot establish a change in server throughput or latency.

## Results

Each entry is the median of `100 * (1 - us80 / us16)` over all pairs in that group. Positive values mean less CPU time at 80. Columns give the per-slot length modulo four. Each shape contributes eight pairs.

| Work | Pairs per column | 0 | 1 | 2 | 3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Prefill, fresh step | 40 | 37.15% | 38.51% | 39.72% | 36.47% |
| Prefill, retained | 40 | 14.09% | 13.27% | 15.14% | 17.46% |
| Mixed, fresh step | 16 | 35.61% | 35.04% | 39.13% | 36.12% |
| Mixed, retained | 16 | 15.06% | 14.27% | 15.13% | 17.35% |
| Decode, fresh step | 32 | -0.15% | 0.67% | 0.30% | -0.22% |
| Decode, retained | 32 | 0.39% | 0.30% | 0.45% | -0.30% |

Absolute times also moved. For two slots and 256 prefill tokens, median fresh steps took 6.912 and 4.364 ms at residue 0 for the 16 and 80 limits respectively. At residue 2 those medians were 8.254 and 5.280 ms. Each mode ran in one process window. Timing noise and changes over time can affect comparisons across windows. The paired ratios compare work inside one window. [All 1,056 pairs](timings.csv) include separate fill-only timings and regressions.

## Why a larger array helps here

With four cells per pool and contiguous suffixes, the 255- and 256-token cases mark 63 to 67 distinct representatives. At 16 the fixture switches to dense tracking, including a 16 MiB generation vector on fresh allocation. At 80 these cases remain inline. Decode marks zero to four representatives, so both variants stay inline. The extra 64 entries cost 1 KiB per state on x64. Longer linear searches and overflow at 81 can cost more on other workloads. The data compare two fixed capacities and leave the choice of an optimal limit open.

- The mock cache uses one stream of 4,194,304 cells. Active slots have equal length `capacity / slots - 4 + residue`. Capacity is 1,048,576 except for the single-slot 8,192 decode and 131,072 prefill controls. Slots represent sequences in one CPU thread.
- Decode submits one token per slot. Prefill splits 256 tokens across one, two or four slots, plus 255 across four. Mixed gives one token to each secondary slot and the remaining tokens to the first. It uses two or four slots. Layout contents stay fixed.
- `fill` writes inputs from prepared state. `step` updates the layout, creates state, writes inputs and destroys state. `reuse` updates the layout and rewrites inputs with retained state. Each uses preallocated outputs and an F16 mask. Output checks run outside timing.
- Each path warms up once per arm. Pair bit 0 reverses arm order and bit 1 swaps output buffers. Times in microseconds are means over four iterations for decode and one for wide batches. Eight pairs share one process and are correlated.
- [Runs and provenance](runs.json) cover 24 whole mode windows. [ADLX](adlx.csv) and [Windows](memory.csv) include 104 and 65 samples respectively, with 28 each inside those windows. Most modes have just one in-window sample per collector. ADLX covers the entire adapter, including other processes. No per-pair power, GPU efficiency or CPU clock conclusions follow. The timed loop uses no GPU, network or model.

## Verify or regenerate

From this directory, use Python 3.10 or later. `python -B verify.py` checks the archived output hashes, exact work and sensor coverage, then reports all nine groups. It uses the sibling [coverage checks](../gather-guard/verify.py). The archive check needs neither a compiler nor a checkout.

For a fresh source fixture, use Git and an unmodified [upstream checkout](https://github.com/ggml-org/llama.cpp/commit/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c). Replace the checkout path below. The generator applies [compact.patch](../compact/compact.patch) and then [compact80.patch](compact80.patch) in temporary storage. It checks both fixture digests and writes only to a new output directory. Runtime code follows the [upstream license](https://github.com/ggml-org/llama.cpp/blob/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c/LICENSE).

```powershell
python -B fixture.py ../llama.cpp work
```

In an x64 Developer PowerShell with the Windows SDK, compile inside each of `work/replay` and `work/paired`. The recorded compiler was MSVC 14.44.35207. Set the switch in the shell used for these checks only.

```powershell
cl.exe /nologo /TP /DWIN32 /D_WINDOWS /EHsc /O2 /Ob2 /DNDEBUG /std:c++17 /MD /utf-8 /bigobj /D_CRT_SECURE_NO_WARNINGS test.cpp /Fe:mask-probe.exe
$env:GGML_KPOOL_COMPACT = '1'
.\mask-probe.exe check
.\mask-probe.exe bounds
$env:GGML_KPOOL_COMPACT = '0'
.\mask-probe.exe off
.\mask-probe.exe bounds
```

Compare all four PASS lines in each build with `checks` in the manifest. Replay compares upstream with 80, paired compares 16 with 80. Each switch setting covers 9,574 original cases, 336 threshold cases, 448 offset cases and 160 mask bounds cases. Checks include generation wrap, reordered inputs and the 79/80/81 boundary.

Only the paired executable supports timing. Set `GGML_KPOOL_COMPACT=1` and supply one mode per invocation, for example `.\mask-probe.exe prefill-r2`. Follow `runs[].mode` for the full order. Record sensors around each full mode if comparing coverage. Each output line contains `M,phase,slots,length,tokens,columns,mask_bytes,0,pair,repeat,us16,us80`. The CSV adds mode and independently derived mark counts. The verifier reconstructs the original lines with LF endings for comparison with each recorded SHA-256.
