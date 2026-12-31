# Vulkan indexer tests on Radeon 8060S

These experiments measure GPU scoring of pooled keys and a complete synthetic gather-and-score graph. A pooled key can represent several context positions. Times are microseconds per invocation, including the graph submission overhead for the gather tests. They do not measure a server, a complete decoding step or tokens per second.

Run `python verify.py` with Python 3.10 or later. The checker prints the arithmetic mean of the recorded per-pass times for each arm and their relative change. A negative percentage means less time. Use `python verify.py --base PATH` to also check the baseline patches under `PATH`. This requires no GPU.

## Reproduce the build

Start with [the pinned upstream source](https://github.com/ggml-org/llama.cpp/tree/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c) in a fresh working tree with LF line endings. Apply the following files in order. This experiment includes its own short-query changes. Skip any earlier experimental indexer and fixture patches.

1. `01-base.patch`
2. `02-fair.patch`
3. `experimental/03-prefix.patch`
4. `experimental/04-vulkan.patch`
5. This folder’s `indexer.patch`
6. This folder’s `fixture.patch`

Use `git apply --check` before each `git apply`. The first four checksums are under `source.baseline_sha256` in `runs.json`. The last two and the CSV checksums are under `sha256`. Text digests normalize CRLF to LF. Binary checksums identify the tested files. Build the Vulkan backend and `test-backend-ops` in a fresh build tree because both the shader generator and the device layout changed.

## Run matched cases

Use a new process for each row of `runs.json` and apply its exact `env` dictionary. Both arms use the same executable and Vulkan library. Run `test-backend-ops MODE -b Vulkan0 -o OP`, substituting `test` or `perf` and the operation below. The `base` arm leaves tuning switches unset. The `short` arm enables the change being measured.

| Probe | Operation | Scope |
| --- | --- | --- |
| `gather` | `INDEXER_GATHER` | The complete graph gathers selected Q5_1 rows, reshapes the keys, fills head weights and scores queries. The candidate reads compressed rows directly. |
| `cross` | `LIGHTNING_INDEXER` | The scorer starts with already gathered F32 keys. The trial setting `GGML_VK_INDEXER_SMALL=all` measures short-query tiles across the crossover range. |
| `guard` | `LIGHTNING_INDEXER` | The setting `GGML_VK_INDEXER_SMALL=1` restricts the small tiles to 8,192–32,768 pooled keys. |

The available probes and their execution order are recorded in `runs.json`. For the gather fixture, the performance harness executes the entire graph once per timed iteration. Repeating just the final node would leave out the earlier operations and could prevent fusion. The scorer-only fixtures batch repeated operations. Compare times within a probe. Eight queries use the ordinary shader and give a control for run-to-run drift.

## Check correctness and telemetry

Each gather correctness pass compares 23 cases against the CPU. Tests cover nonaligned tails, scrambled indices, a strided cache view, fully masked queries, larger batches, shared fill values and externally observed intermediates. Mode 1 uses small binary fractions and requires exact results. Other cases retain the numerical tolerance check. `output_u64` is a repeatable fingerprint of the synthetic GPU scores. The checker compares fingerprints across arms. It cannot prove bit equality for arbitrary inputs.

Keep `adlx.csv` and `memory.csv` with the measurements. Timestamps cover the complete pass, including samples outside its start and end. The `overlap` field records whether the benchmark detected concurrent service requests or other run violations. ADLX reports the whole adapter. `other_gpu_entries` counts distinct background application names seen by the Windows collector. Their names are omitted and this count cannot measure their load. Blanks indicate missing counters. The verifier checks return codes, timestamp ordering, sample counts and coverage. Repeat with reversed order to assess drift before drawing conclusions about a speedup.
