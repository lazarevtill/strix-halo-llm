---
layout: guide
order: 17
section: Reference
platform: Windows and Linux
title: "Open validation questions"
description: "Identify what still needs proof before adopting a change."
keywords: "Windows Linux site redesign install validation Vulkan platform roadmap testing recall evidence 1m concurrency"
---

# Open validation questions

## Windows and Linux site plan

**Windows has a published Vulkan package. Linux has a [draft launcher](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/linux/README.md).** The Linux route will stay marked as a draft until a clean install, a complete API turn and a rollback have passed on the target hardware.

![The planned site has separate Windows and Linux setup guides. Both lead to shared API, agent, cache and measurement guides. Results keep their platform label.](assets/diagrams/platforms.svg)

### Choose the task first

[Choose a platform and evaluation](PLATFORMS.md) now links to each launcher and offline scorer. These are the remaining design choices for native Linux support.

| On the home page | Windows | Linux |
| --- | --- | --- |
| Set up a host | [Current install guide](INSTALL.md) and Windows package | Draft status and prerequisites first. Add a release link after validation. |
| Connect to an API | Use the [client guide](CLIENTS.md) from either operating system. | The same API instructions apply when the server is already running. |
| Measure a host | ADLX and Windows memory counters | Separate instructions for supported Linux counters. Show gaps and unavailable sensors explicitly. |
| Compare builds | Show Windows, backend, driver and workload on each measurement. | Keep Linux results separate until the input, calculation and timing scope match. |

### Preserve the paths readers use

1. **Keep existing links.** Preserve the Windows URLs, chart names and heading fragments. Put Linux installation, service management and rollback under a Linux section. Use an explicit platform link and keep the chosen platform in the URL. A reader may administer a different OS from the one in their browser.
2. **Share explanations.** Keep one calculator, one glossary and one set of cache, client and timing recipes. Mark each command block with its platform and shell. On mobile, put the platform label above the command and keep it visible when copying.
3. **Label evidence.** Distinguish the server OS from the client OS. Tag a comparison with backend, driver, build, workload, metric, unit and evidence type. Hide unsupported comparisons. Never fill a missing Linux measurement with a Windows value.
4. **Keep search useful.** Include platform and support status in guide metadata, search results, the Markdown index and agent links. Give every setup guide a canonical URL. Keep raw links and chart downloads usable without scripts.

### Release checklist

- Verify the Linux package and its source revision. Record distribution, kernel, driver and detected backend. Check install, stop, restart, permissions and rollback on a clean host.
- Verify one API tool call and a follow-up, then distinguish two and four simultaneous streams from queued work. Check independent input markers and memory accounting before making any capacity claim.
- Check old bookmarks, chart links, keyboard focus, a narrow phone and a desktop. Verify the sitemap, search index, Markdown bundle and structured data against the published pages.
- Change the status from draft only after the relevant checks pass. Keep a link to the previous working package.

## Questions still open

Use the [experiment index](RESULTS.md) to check which questions the existing evidence answers. The table lists proposed checks and the evidence each one requires.

| Open question | Next experiment | Evidence needed |
| --- | --- | --- |
| Does recall hold as four contexts approach their limits? | Stage independent sessions at increasing depth. Reserve room for output. | Actual token counts after templating, markers from each session, absence of cross-session answers, host and device headroom |
| How does mixed batching behave under normal traffic? | Repeat two- and four-client arrivals with equivalent payloads and fresh caches. | Per-stream pauses, first visible output, aggregate wall time, interference and error counts |
| Are generated fixes dependable? | Run reviewed regression cases in an isolated sandbox. | Per-task outcomes, timeouts, fixed denominators and independent reference checks |
| Where do long requests stop? | Correlate cancellation times with gateway and client deadlines. | Stage-specific timestamps, continuation and cache reuse on the next request |
| Are the draft ports ready? | Validate [Linux](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/linux/README.md) and [macOS](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/macos/README.md) separately on target hardware. | Driver and backend detection, memory accounting, dry-run argument checks and live validation |

Before expensive work, coordinate the window, verify ownership and confirm telemetry coverage. If a run stops, preserve it and diagnose the cause. See the [benchmark checklist](BENCHMARKS.md) and [privacy rules](PUBLISHING.md).
