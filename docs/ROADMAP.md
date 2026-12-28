---
layout: guide
order: 17
section: Reference
title: "Open validation questions"
description: "Identify what still needs proof before adopting a change."
keywords: "roadmap validation testing recall evidence 1m concurrency"
---

# Open validation questions

Use the [experiment index](RESULTS.md) to check which questions the existing evidence answers. The table lists proposed checks and the evidence each one requires.

| Open question | Next experiment | Evidence needed |
| --- | --- | --- |
| Does recall hold as four contexts approach their limits? | Stage independent sessions at increasing depth. Reserve room for output. | Actual token counts after templating, markers from each session, absence of cross-session answers, host and device headroom |
| How does mixed batching behave under normal traffic? | Repeat two- and four-client arrivals with equivalent payloads and fresh caches. | Per-stream pauses, first visible output, aggregate wall time, interference and error counts |
| Are generated fixes dependable? | Run reviewed regression cases in an isolated sandbox. | Per-task outcomes, timeouts, fixed denominators and independent reference checks |
| Where do long requests stop? | Correlate cancellation times with gateway and client deadlines. | Stage-specific timestamps, continuation and cache reuse on the next request |
| Are the draft ports ready? | Validate [Linux](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/linux/README.md) and [macOS](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/macos/README.md) separately on target hardware. | Driver and backend detection, memory accounting, dry-run argument checks and live validation |

Before expensive work, coordinate the window, verify ownership and confirm telemetry coverage. If a run stops, preserve it and diagnose the cause. See the [benchmark checklist](BENCHMARKS.md) and [privacy rules](PUBLISHING.md).
