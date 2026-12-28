---
layout: guide
order: 16
section: Reference
title: "What the experiments established"
description: "Review the engineering decisions, the controls behind them and the limits of the evidence."
keywords: "results findings experiments history decisions measured validation checks speed accuracy long context recall"
---

# What the experiments established

The experiments started with single-stream speed. Coding clients changed the question. Large tool results, repeated prefixes and a second user's prompt can dominate the time until a task finishes. These are the decisions worth carrying to another host.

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

A [fixed-corpus fidelity comparison](BENCHMARKS.md#compare-quantization-fidelity-on-a-fixed-corpus) measures how closely a candidate reproduces reference probabilities on the scored text. A coding evaluation asks whether the client produced a correct solution. Keep both questions visible. A close distribution match cannot replace an independent test suite.

## Decide whether to adopt a change

Keep a baseline, a single changed variable and a rollback command. Compare the slowest client and completed tasks at the same input sizes. Check latency, memory, correctness and failures together. A gain that disappears with a second client belongs in a single-user profile only.

Individual results and runtime settings stay in private records. The [benchmark protocol](BENCHMARKS.md) gives the definitions needed to make your own comparison. See the [remaining validation work](ROADMAP.md).
