---
layout: guide
order: 16
section: Reference
title: "What the experiments established"
description: "Check Halo Fair kernel timings on the Radeon 8060S and the trade-off between stream pauses and first-token delay."
keywords: "Halo Fair Vulkan kernel comparison benchmark MUL_MAT_ID latency TTFT results findings experiments history decisions measured validation checks speed accuracy long context recall quantization reference fidelity task success KLD"
---

# What the experiments established

The [Halo Fair build](BUILD.md#why-use-halo-fair) targets two different delays. The scheduler decides when a streaming client gets another turn. The Vulkan backend decides how fast the GPU can process a particular operation.

## Staggered coding requests

**The existing streams had shorter pauses. The new client waited longer.** In the earlier two-client and four-client trials, a code review prompt arrived while one or three clients were generating. Each test ran twice per setting. Both repetitions at each client count showed this trade-off with the 512-token cap.

The comparison used the longest gap between streamed events across the existing clients and the new client's time to first token. The inputs, arrival schedule and request limits matched. The monitored runs showed no unrelated server requests. The tighter 256-token cap gave inconsistent pauses with two clients.

These were development builds with the same Vulkan row kernel and a physical microbatch of 1,024. The release uses 256. Treat the earlier result as a reason to [repeat the test on the release](SCHEDULING.md#compare-the-same-binary-with-the-cap-off-and-on). A comparison against stock llama.cpp at release settings is still open. Output lengths varied and the timing test did not grade generated code.

## Vulkan kernel comparison

**At eight rows per expert, the operation took 809 µs with automatic dispatch and 1,384 µs with the row kernel disabled.** That is 41.5% less time for this operation in one paired run. Server throughput, first-token latency and answer quality were outside this test.

The [expert-row kernel](OPTIMIZATION.md#experimental-expert-row-dispatch) handles sparse work in 16-row tiles. Larger tiles waste more space when each expert receives very few rows. At higher density, repeatedly loading weights for small tiles can cost more than that saving.

### Windows Vulkan measurements

We used the [published 13733.4.1 binaries](https://github.com/lazarevtill/strix-halo-llm/releases/tag/v13733.4.1) on a Radeon 8060S with driver `32.0.32031.5009`. The only switch changed between timed runs was `GGML_VK_DISABLE_MMID_ROWS`. Both sides used Halo Fair. The test ran synthetic `MUL_MAT_ID` operations with Q4_K weights, F32 activations, 256 experts and 8 selected per input row. No model or prompt was loaded by the test.

| Input rows | Average per expert | Disabled, µs/op | Automatic, µs/op | Time saved |
| ---: | ---: | ---: | ---: | ---: |
| 128 | 4 | 1,368.49 | 777.88 | **43.2%** |
| 256 | 8 | 1,383.87 | 809.47 | **41.5%** |
| 512 | 16 | 1,447.03 | 968.77 | **33.1%** |
| 2,048 | 64 | 2,726.04 | 2,408.28 | 11.7% |
| 8,192 | 256 | 11,647.69 | 10,563.81 | Fallback control |

Each cell is the tool's mean time per operation after warm-up. Time saved equals one minus automatic time divided by disabled time. The final row exceeds the Q4_K dispatch ceiling. Both settings use the ordinary path there, yet the timings differed by 9.3%. Treat the modest difference at 64 rows per expert cautiously. The clearest reason to try the kernel is the sparse end of the table.

**Limits.** We retained one pass per setting, disabled first. Three later passes overlapped live server requests and were excluded. The tool regenerates expert assignments between timed iterations. Both settings passed 108 of 108 separate CPU-reference cases, including partial tiles and dispatch boundaries. Those cases check numerical agreement on selected shapes.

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
