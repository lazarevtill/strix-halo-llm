# Reusing one Vulkan key tile for 256 queries

Four spans reduced the time of the synthetic gather and score graph by **39.9% to 42.4%** at 131,072 and 262,144 pooled keys. At 32,768 keys the reduction was **10.4% to 12.2%**. The 128-query control stayed on the ordinary scorer and differed by less than 1% in each comparison.

[Both timing directions](results.md) · [Individual runs](timings.csv) · [Correctness and dispatch](checks.csv) · [Source and coverage](runs.json) · [When small tables lose](range/README.md)

These numbers cover a single graph on a Radeon 8060S. They do not measure prompt processing, token generation, queues or application latency. Key counts are table columns. Query counts are rows in one operation. Neither axis counts users or gives a context limit.

## What the patch does

The [earlier prefill experiment](../prefill/README.md) reads packed rows directly. This [scorer patch](spans.patch) keeps the separate gather into F32. The ordinary workgroup stages 64 keys for eight queries. With two or four spans it keeps that tile while lanes process 16 or 32 queries. The head order, weighted rectification, mask addition and score stores stay the same. Out-of-range key lanes still participate in every barrier.

With 262,144 keys and 256 queries the logical payload of F32 key loads falls from 4 GiB to 2 or 1 GiB before caches. Those are counts derived from the shader. The experiment does not measure memory traffic or explain the entire timing change. Fewer, longer-lived workgroups can have different occupancy and register costs.

Selection requires `GGML_VK_INDEXER_SPANS=2` or `4`. Leave `GGML_VK_INDEXER_PREFILL` absent. Even a value of `0` for the latter prevents this route. The guard requires FP16-capable AMD RDNA3 UMA, fusion enabled, the necessary device limits, a single stream, 256 queries, four 128-channel heads, contiguous F32 keys and 8,192 through 1,048,640 key columns. It also checks data types, pitches, buffer ranges, alignment and the destination layout. The measured shapes cover only a subset of the accepted range.

## Audit without a device

Run from this directory using Python 3.10 or later. The verifier uses the sibling [gather guard](../gather-guard/verify.py) and [prefill source manifest](../prefill/runs.json). It checks the patch chain, unchanged shader controls, diagnostic routes, fingerprints, per-process timings and coverage, then recomputes the [table](results.md).

```powershell
python -IB verify.py
python -IB check_dispatch.py --self-test
python -IB lanes.py
```

The last command is an independent scalar check of addressing, pitched weights and masked rows. It does not emulate GPU rounding. The source checker also accepts `--before` and `--after` paths to verify the five affected files in a local tree. It applies the diffs in memory in the appropriate direction.

## Reproduce from source

1. Use the exact [upstream revision](https://github.com/ggml-org/llama.cpp/commit/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c) and follow [prefill steps 1–3](../prefill/README.md#reproduce), including all three fixture patches. Start at its **test tree** `6d4e28c96cb9112b9eec793361f1b12ea0cf6a4d`. The prefill sources are required even though the direct prefill switch stays unset.
2. Apply [spans.patch](spans.patch) and [spans-fixture.patch](spans-fixture.patch). From this directory use a fresh, disposable copy of the tree, substituting its path below.

```powershell
$tree = Resolve-Path ../llama.cpp
python -IB verify.py --before $tree
if ($LASTEXITCODE) { throw "Unexpected fixture" }
foreach ($name in 'spans.patch','spans-fixture.patch') {
    $file = Resolve-Path $name
    git -C $tree apply --check $file
    if ($LASTEXITCODE) { throw "Patch check failed" }
    git -C $tree apply $file
    if ($LASTEXITCODE) { throw "Patch failed" }
}
python -IB verify.py --after $tree
```

3. In a fresh Windows Vulkan build follow the [backend build steps](../gather/README.md#reproduce-the-build). Rebuild embedded shaders and every Vulkan translation unit because the device structure changed. Use the same test executable and libraries for all three settings. The control uses the same candidate build with the selector absent.
4. Use a fresh process per row of `runs.json`, applying its exact `env` to a clean environment. Keep the [monitoring procedure](../../../../../../docs/GPU-MONITORING.md) active throughout. For each arm use `test-backend-ops test -b Vulkan0 -o INDEXER_GATHER` and capture stdout and stderr in separate UTF-8 `out.log` and `err.log` files. Select the intended adapter. First run `HALO_GATHER_SPANS=1` for unset, 2 and 4, then `HALO_GATHER_SPANS=long` for all three. Diagnostics enable `GGML_VK_INDEXER_TRACE=1`. Check both triplets before timing.

```powershell
python -IB check_dispatch.py test0 test2 test4
python -IB check_dispatch.py --long long0 long2 long4
```

5. Remove tracing, set `HALO_GATHER_SPANS=1` and run `test-backend-ops perf -b Vulkan0 -o INDEXER_GATHER` in the order unset, 2, 4, 4, 2, unset. The harness warms up once per shape and times synchronous whole graphs for at least one second. Each reported duration is the mean per graph within that process. The two sweeps are the only repeated process-level observations. Their unset controls differed by up to 3.32%.

## How to interpret the checks

- All three settings passed the CPU backend comparison on 11 regular and two long shapes. Full score-array fingerprints matched across the three GPU settings. A 64-bit fingerprint is a check on the tested arrays, with possible collisions. It does not prove equality on unseen data.
- Per enabled setting, four regular shapes and both long shapes emitted the span trace, nine occurrences each. The pitched case uses 8,193 keys, weight pitch 11 and mask pitch 8,200. Other probes cover a partial tile, finite bias, fully masked rows, scrambled inputs and fallback at other widths, key types, head counts and key counts. Width four emitted the original narrow gather trace. Empty pitch fields mean no span trace. Timing runs have tracing disabled, so their route is inferred from qualification.
- The SPIR-V audit under `build.modules` covers five prior variants and the two new ones. All five original binary hashes match their controls. Each new variant retains 256 lanes, 64 static dot instructions and three static barrier instructions. These counts describe compiled code. Dynamic instruction counts can differ. The audit used `glslc --target-env=vulkan1.2 --target-spv=spv1.5 -O` with the shader include directory and `-DDATA_A_IQ4_NL=1`. FP16 uses `-DFLOAT_TYPE=float16_t -DFLOAT_TYPEV4=f16vec4 -DFLOAT16=1`, plus `-DLI_KEY_SPANS=2` or `4` for each new variant. The ordinary FP32 variant uses `float` and `vec4`. The narrow controls add `-DLI_QUERY_TILE=1`, `2` or `4` to FP16. Validation used `spirv-val --target-env vulkan1.2` and inspection used `spirv-dis`.
- Twelve monitored windows contain 36 of 60 [ADLX readings](adlx.csv) and 33 of 48 [Windows samples](memory.csv). Each timing window had three in-window samples per collector. All five ADLX return codes were zero throughout. Host paging and other GPU allocations were observed. ADLX covers the whole adapter. Sampling spans the process, including setup. It cannot assign power or clocks to one shape.
- In both sensor tables `us` is elapsed microseconds from each run's start. Negative values precede the run. `device_ms` starts at the first ADLX sample. Memory sizes are bytes. The unprefixed allocation counters cover the benchmark process and can be blank when unavailable. The `adapter_` fields sum reported adapter counters. `other_over_100mib` counts other allocation records over 100 MiB. `other_names` in the manifest counts distinct background process names without publishing them. Allocation counts do not identify active compute.
