---
layout: guide
order: 15
section: Reference
platform: Shared method
title: "How a request uses the server"
description: "Trace one turn through tokenization, prefill, decoding and tool use."
keywords: "glossary tokens TTFT KV context prefill decode speculative microbatch"
---

# How a request uses the server

A client sends instructions, conversation history, tool descriptions and a new message. The server selects a slot, checks for a reusable prefix, processes any new input and generates output. A tool call may return control to the client, which executes the tool and submits another request.

![A request moves through submission, a cache match, prefill and decode. A tool result starts another turn.](assets/diagrams/request.svg)

| Term | Meaning |
| --- | --- |
| Token | A unit produced by the tokenizer. Formatting and tool schemas also consume tokens. |
| Context window | The maximum combined input and generated output of one request. |
| Slot | Server state for an active or previously processed request. A client can use different slots on successive calls. |
| Unified KV cache | Shared storage for attention keys and values. The total position count is separate from the per-request limit. |
| Checkpoint | A saved state used to resume processing from a useful point in a prompt. It consumes memory. |
| Prefill | Processing prompt tokens that need evaluation before generation. |
| Decode | Generating successive output tokens. |
| Logical batch | The group of tokens the scheduler submits together. |
| Physical microbatch | The smaller group the backend processes in one step. |
| Mixed batch | Generation tokens from active streams combined with input work from joining requests. |
| Quantization | Reduced precision for stored weights or cache data. The two formats can be chosen separately. |
| Speculative decoding | A proposal mechanism suggests tokens and the target verifies them. MTP means multi-token prediction. |
| Mixture of experts | A routing mechanism chooses a subset of expert networks for each token. |

## Why a fast stream can still feel slow

Queueing and prefill delay the first token. Reasoning and tools can delay visible prose further. When a long prompt joins, active streams can pause while the server processes it. Measure first visible output and gaps as well as tokens per second.

A repeat request can use fewer computation steps while occupying the same amount of context. For example, changing the first instruction can invalidate a long shared prefix even if the ending stays the same.

## Two agents with similar inputs

![With instructions and matching files first, the two requests can share a start. Putting different roles first separates the histories immediately.](assets/diagrams/prefix.svg)

Within a trusted workspace, place identical instructions and unchanged files in the same order. A matching start can reuse saved work. Keep the full current contents of changed files. Never let a similar request stand in for the current result.

## Three different budgets

1. **Request budget.** Leave room for the reply and later tool results.
2. **Server budget.** Check the number of slots, total cache allocation and per-slot limit.
3. **Physical memory.** Include weights, caches, temporary buffers, other applications and operating system headroom. On unified memory hardware the GPU and CPU share physical RAM.

See [concurrency](MULTI-USER.md), [performance tuning](GOING-FASTER.md) and [measurement](BENCHMARKS.md).

## Visual index

Request and timing examples are platform independent. The checkpoint and handoff diagrams illustrate Windows CPU replays. The [chart index](CHARTS.md) labels every measurement by platform and scope.

| What you see | Where to look |
| --- | --- |
| Two agents read similar files | [Shared start](#two-agents-with-similar-inputs) |
| A request seems warm but starts over | [Checkpoint positions](RESULTS.md#picking-an-idle-slot) |
| A request is waiting for another slot | [Prefix handoff](RESULTS.md#why-a-shared-prefix-could-stall) |
| A busy server feels slow | [Overlapping streams](BENCHMARKS.md#calculate-tps) |
| Choose a server platform | [Setup and checks](PLATFORMS.md) · [Windows and Linux plan](ROADMAP.md#windows-and-linux-site-plan) |
| A faster operation looks promising | [Benchmark charts](CHARTS.md) |
