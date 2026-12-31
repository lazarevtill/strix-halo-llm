# Compact pool bookkeeping on the CPU

An opt-in experiment for short batches with many resident cache cells. It changes how the host lists fresh pooled keys and chooses unused rows for padding. It leaves the tensors and GPU kernels unchanged.

## What the experiment measures

Each timed step creates a fresh batch state over an existing layout, updates the layout, builds the set of fresh pools, fills the graph inputs and releases the state. The two implementations run in the same process. The host tensors are allocated before timing. The mock cache contains four sequence slots, one query per active slot and a pooling ratio of four.

Each entry below is the median of eight samples. Each sample averages eight steps. The first implementation alternates between samples. Every row uses one stream of 4,194,304 cells, with 131,073 resident rows in each idle slot.

| Active slots | Resident rows per active slot | Control (us/step) | Compact (us/step) |
| ---: | ---: | ---: | ---: |
| 1 | 8,193 | 2,003.9 | 9.9 |
| 2 | 8,193 | 1,989.3 | 16.9 |
| 2 | 131,073 | 2,289.9 | 226.7 |
| 4 | 131,073 | 2,607.0 | 518.4 |

[All 96 paired samples](timings.csv) cover 12 shapes including four independent streams, a smaller allocation and a pool boundary. [Metadata](metadata.json) records the compiler, input checksums, seed, UTC intervals, sampled free memory and test results.

These are synthetic CPU timings. There is no device, inference, networking or disk cache in the loop. The benchmark keeps the sequence contents fixed between timed steps and uses a fresh batch allocation every time. Reused batch state, prompt processing, allocator behavior and concurrent work can change the savings. Validate end-to-end latency separately before deployment.

## How the change works

- Keep up to 16 fresh representatives inline. Deduplicate by global cell and sort by pool to preserve scatter order. On the seventeenth unique representative, migrate the marks to the original dense arrays.
- Maintain a 64-bit occupancy set per sequence as pools are appended or trimmed. When padding is needed, combine the sets for stream zero and pick the same first free global rows as the control. Small caches and insufficient free rows use the original full scan.
- Skip an idle sequence only when no unprocessed mark belongs to it and no padding scan is needed. Active masks and pool indices are still written in full.

The [patch](compact.patch) is independent of the Vulkan changes. Set `GGML_KPOOL_COMPACT=1` before process startup to enable it in a patched build. Unset the variable and restart to use the dense path. Keep the previous binary for an exact rollback.

## Check or reproduce

Use Python 3.10+ and Git. Run these commands from this directory and replace `../llama.cpp` with the checkout location. The upstream reference is [fa786e7e](https://github.com/ggml-org/llama.cpp/commit/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c). Its relevant source is identical to the four-patch control after line-ending normalization.

```text
python verify.py
python verify.py --source "../llama.cpp"
python verify.py --source "../llama.cpp" --run
```

The first command checks archived samples and prints medians. The second applies the patch in a temporary directory and verifies both source hashes. The third needs a Visual Studio 2022 x64 Developer Command Prompt with MSVC and the Windows SDK. It compiles the actual layout and input functions twice, runs both switch settings, then prints fresh samples. The checkout and archived samples stay untouched.

The harness wraps those functions in small stand-ins for the sequence index, batch and tensor storage. Half masks encode only zero and negative infinity. The checks compare all eight output buffers, cardinalities, guard bytes, row bounds and representative uniqueness. They also recompute occupancy independently. Both switch settings passed 9,574 checks, including 564 interrupted preparations replayed before clearing stale markers. Other cases exercise generation wrap, sequence copies and swaps, snapshot restores, truncation, shared owners, independent streams, repeated positions, 16/17-mark boundaries and fully occupied low cells. The harness models interruption and restoration through metadata changes. It does not exercise serialized state I/O or network cancellation.

The archived timing run preceded adding the randomized check entry point. The timed functions and cases were unchanged. A separate smoke run verified the packaged command and both check counts. Runtime source and patches follow the [upstream license](https://github.com/ggml-org/llama.cpp/blob/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c/LICENSE).
