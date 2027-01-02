# Test short requests during a long prefill

Use this source build if a helper waits behind a large prompt, even when a server slot is free. The [field guide](https://strix.lazarev.cloud/SCHEDULING.html#when-a-helper-gets-the-first-row-but-still-waits) shows why a busy slot may have no processed input.

For a parent that loses its place after a side task, run the [checkpoint retention replay](checkpoints/README.md). It checks the full-list refresh case separately from branch length and requires no GPU.

When two idle slots share text but restore different amounts of state, compare [slot selection and checkpoint placement](slots/README.md) before changing the eviction policy.

## Build

Use a clean copy of `scripts/windows/halo-fair`. Follow the [Windows build prerequisites](https://strix.lazarev.cloud/BUILD.html) and use Python 3.10 or newer. From the build folder in PowerShell, run the following.

```powershell
.\build.cmd serve prepare
if ($LASTEXITCODE) { throw 'Source verification failed' }
.\build.cmd serve
if ($LASTEXITCODE) { throw 'Build or tests failed' }
```

The first command applies the [gather build](../gather-guard/README.md) patches and [serving.patch](serving.patch). It checks Git tree `0a55701fbe13eb5558dc68bf1101a73d53ac09fe`. The second builds and runs the component and CPU scheduler checks. Neither starts inference. Keep the previous server and its settings together for rollback.

[policy.py](policy.py) extracts the actual eligibility, ordering and credit logic from that checkout. It inserts those sections in [a small C++ harness](policy.cpp.in) and checks the generated file's digest before compilation. It refuses to replace a different file. Expect 280 scheduler checks. Input packing, checkpoint positions and cancellation are simulated. The separate server component fixture has 84 tests and 523 assertions. These checks cannot measure GPU time or establish response quality.

## Isolate each change

The new scheduler controls default to zero. Use a new server process for each row. Keep the same executable, continuous batching, four slots, ordinary text, `-b 1024`, `-ub 256` and `LLAMA_HALO_MIXED_BATCH=512`. Set the following environment variables in the server process. The table omits the common `LLAMA_HALO_` prefix.

| Trial | ROTATE_PREFILL | SHORT_BURST | SHORT_HOLD | DECODE_STEPS | DECODE_BACKLOG |
| --- | ---: | ---: | ---: | ---: | ---: |
| Control | 0 | 0 | 0 | 0 | 0 |
| Rotate admission | 1 | 0 | 0 | 0 | 0 |
| Prioritize short inputs | 1 | 7 | 0 | 0 | 0 |
| Leave space open | 1 | 7 | 1 | 0 | 0 |
| Advance existing streams | 1 | 7 | 1 | 4 | 4096 |

Confirm the log reports `rotate prefill`, `short prefill burst`, `short hold enabled` and the mixed cap when enabled. The burst limit is 8. Priority requires rotation. Hold requires a burst. At the burst limit the scheduler gives ordinary work a round. A new arrival, a short tail, an incompatible task or a change of decoder can end the extra turns. A zero backlog with positive steps applies extra turns to mixed batches without the single-prompt restriction. Compare that separately if long tasks can tolerate more delay.

A separate CPU switch, `GGML_KPOOL_COMPACT`, accepts `1` for the earlier 16-mark behavior and `80` to try an enlarged inline limit. The string `16` does **not** activate the smaller limit. Unset the switch for the dense control. Leave this and all Vulkan switches fixed during scheduler comparisons.

If two large prompts keep a helper from streaming, the [additional multi-prompt patch](multi/README.md) tests bounded extra turns. Run `build.cmd multi` in a separate, fresh build folder. Keep it off for the comparisons above.

## Read the result

Begin [telemetry](https://strix.lazarev.cloud/GPU-MONITORING.html) before warmup. Log first generated token, first readable text, completed output at fixed deadlines and the last response. A helper that returns earlier can make the long input slower. Check each side and repeat in reverse order. Keep cold process starts separate. Compare one and two large inputs, staggered arrivals, cancellation, a follow-up on the earlier session and exact output checks. Avoid cross-user reuse of private context.
