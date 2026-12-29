---
layout: guide
order: 9
section: Tune
title: "Choose the next speed experiment"
description: "Pick one controlled comparison for a slow first reply, uneven streams or high memory use."
keywords: "speed tps tokens per second throughput latency slow prompt performance"
---

# Choose the next speed experiment

Start with a [verified allocation](MULTI-USER.md) and save a private baseline. Keep inputs, sampler, engine, driver and hardware fixed except for the variable under test.

| Symptom | Observe first | Controlled comparison |
| --- | --- | --- |
| Slow first reply | Queue delay, prompt tokens processed and prefill rate | Same prefix cold, then repeated |
| Long pauses when another user joins | Gap between emitted tokens and newcomer latency | Same arrivals at two mixed-batch caps |
| Good total throughput, one slow user | Slowest request and common decode interval | Two clients, then four with the same work per client |
| Slow tool follow-ups | Reused prefix length and requests per completed workflow | Stable tool order versus changed prefix |
| Memory pressure after several turns | Checkpoint count, working set, available RAM and paging | Same histories with one checkpoint change |
| Speculation regresses | Draft acceptance, verification cost and memory | Baseline, then one compatible proposal method |
| Faster output with weaker answers | Completeness, recall and execution outcomes | Identical prompts and reference checks with fixed denominators |

## Decide whether to keep a change

1. Record an isolated baseline and confirm [telemetry coverage](GPU-MONITORING.md).
2. Test cold and warm requests separately. Repeat each case and retain slow or incomplete runs.
3. Run both simultaneous and staggered requests. Flag unrelated traffic. List any differences in input depth and generated length.
4. Compare the user's completion time, the worst affected stream and the quality check. Include time spent waiting for tools.
5. Keep a rollback build and its flags together. Reject changes that fail required behavior or exhaust headroom.

See [profile decisions](OPTIMIZATION.md), [measurement definitions](BENCHMARKS.md) and [experiment decisions](RESULTS.md).
