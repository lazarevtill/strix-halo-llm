---
layout: library
title: Recipe index
description: All public Strix Halo llama.cpp guides for Windows Vulkan, Linux setup and concurrent coding sessions.
permalink: /README.html
---

# Recipe index

For the Windows release candidate, start with [the build guide](BUILD.md#try-the-release-candidate) and [the measured GPU operations](RESULTS.md#experimental-prefix-and-vulkan-results).

Use the [searchable site](https://strix.lazarev.cloud/) for full-text search and the [calculator](https://strix.lazarev.cloud/#planner) for context, tokens per second and reply time. In a checkout, use `git grep -in MTP -- 'docs/*.md'` or open the [agent map](llms.txt).

[Visual index](EXPLAIN.md#visual-index) · [Windows and Linux plan](ROADMAP.md#windows-and-linux-site-plan) · [Chart data](assets/charts/data.csv)

## Start

- [Choose a platform and evaluation](PLATFORMS.md) — Find the Windows release, Linux draft, shared scoring checks and platform-specific measurements.
- [Start a Windows Vulkan server](INSTALL.md) — Download a Windows build, bind to loopback and verify a complete API request.
- [Connect OpenCode and other coding clients](CLIENTS.md) — Match the provider schema to your client and verify tools through an API gateway.
- [Troubleshoot a failed request](TROUBLESHOOTING.md) — Locate the first failure across the client, gateway, server and memory allocator.

## Serve

- [Size the KV cache for concurrent requests](MULTI-USER.md) — Calculate a per-request window and verify what two or four clients can actually use.
- [Reuse the prompt cache across coding turns](CACHE.md) — Keep file prefixes stable across edits, check token reuse and distinguish KV memory from host snapshots.
- [Keep streams moving during large prefills](SCHEDULING.md) — Test simultaneous and staggered arrivals, then bound the amount of prompt work between tokens.

## Tune

- [Tune Vulkan memory and MoE kernels](OPTIMIZATION.md) — Separate allocator limits, physical memory pressure and expert dispatch before changing the engine.
- [Test speculative decoding and MTP](SPECULATION.md) — Compare proposals with ordinary decoding under both single-user and concurrent load.
- [Choose the next speed experiment](GOING-FASTER.md) — Pick one controlled comparison for a slow first reply, uneven streams or high memory use.

## Measure

- [Browse the benchmark charts](CHARTS.md) — Find a graph by task, read its main result and follow the evidence behind each comparison.
- [Benchmark concurrent inference](BENCHMARKS.md) — Measure completed work, first-token delay and simultaneous decode with fixed inputs.
- [Measure Radeon activity with ADLX](GPU-MONITORING.md) — Build the read-only collector and align Windows memory samples with token timings.

## Operate

- [Route requests across hosts](MULTI-BOX.md) — Keep follow-ups on a healthy worker and protect tool calls during failover.
- [Check image and video inputs](IMAGES.md) — Verify media transport, companion files and frame order independently of text.
- [Find engines, logs and storage](LAYOUT.md) — Locate each build, avoid duplicate storage and prepare a rollback without losing raw runs.

## Reference

- [Check the controls behind a speed claim](CONTROLS.md) — See which effects survived a reversed run, which varied under load and which only changed numerical results.
- [Download or build Halo Fair](BUILD.md) — Compare Halo Fair with stock llama.cpp for concurrent coding and sparse MoE prompts. Check the trade-offs before installing.
- [How a request uses the server](EXPLAIN.md) — Trace one turn through tokenization, prefill, decoding and tool use.
- [What the experiments established](RESULTS.md) — Check Halo Fair kernel timings on the Radeon 8060S and the trade-off between stream pauses and first-token delay.
- [Open validation questions](ROADMAP.md) — Identify what still needs proof before adopting a change.
- [Review a public change](PUBLISHING.md) — Keep credentials, model details and evaluation fixtures out of shared material.
