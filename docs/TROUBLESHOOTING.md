---
layout: guide
order: 3
section: Start
platform: Shared method
title: "Troubleshoot a failed request"
description: "Locate the first failure across the client, gateway, server and memory allocator."
keywords: "Invalid URL 128k SET_ROWS stream timeout 503 error OpenCode OOM"
---

# Troubleshoot a failed request

Record the UTC time, client version, request stage and sanitized status. Start with the [local health and slot checks](https://github.com/lazarevtill/strix-halo-llm/blob/main/README.md#check-a-running-server-in-powershell). Keep keys, route names, prompts and raw logs private.

## Client and gateway

| Symptom | First check | Next action |
| --- | --- | --- |
| OpenCode reports `Invalid URL` | Compare `opencode --version` with the provider block | Use `provider` and `options` on v1, or `providers` and `settings` on v2. Include the full HTTPS base ending in `/v1`. |
| Managed service port already in use | Check the owner of the OpenCode background service | In v2.6.7 use `opencode debug config --standalone` to inspect the profile separately. |
| Separate config appears ignored | Inspect the effective provider and model in a private terminal | Set an absolute `OPENCODE_CONFIG` path. Check the project and session choice. Try the plain route before variants. |
| Model listing succeeds but generation fails | Compare a small completion with a tool-enabled request | Check the full route, adapter and request authorization. Correlate gateway and engine times. |
| Client shows 128K | Compare the direct slot limit, gateway response and local setting | If the gateway omits context, enter `1048576` in the matching client field. Reopen the session. |
| Stream stops during a long prompt | Check whether processed token counts still rise | Compare client, gateway and proxy deadlines. A cancellation log alone cannot identify the cause. |
| Follow-up repeats work | Compare prompt prefixes, tool order and cached-token counts | Keep stable content first. Check for worker changes, restarts and eviction. |

See [client setup](CLIENTS.md) for the version matrix. Client parsing errors can occur before the server receives a request.

## Server and memory

- **Four slots but insufficient total capacity.** Check the full cache allocation and the per-slot cap [separately](MULTI-USER.md#verify-both-layers).
- **Large allocation or `SET_ROWS` failure.** Compare the largest tensor with the device buffer limit. Inspect available RAM, committed memory and other allocations before trying a different cache format.
- **Streams pause when a user joins.** Compare the longest gap between streamed tokens with the new request's time to first token. See [mixed batching](SCHEDULING.md).
- **Low Windows GPU utilization.** Inspect fresh ADLX samples, return codes and token progress. Missing readings cannot establish idle hardware.
- **Probe stops early.** Keep partial logs and process records. Diagnose the interruption and coordinate a quiet window before repeating the test.

## Recovery

For an engine regression, record the build revision, failing operation and sanitized reproduction steps. Before restoring the previous binary, flags and environment, verify ownership and drain requests. Recheck direct health, slot limits, routing and a normal client turn.

See [monitoring](GPU-MONITORING.md) and [what can be shared](PUBLISHING.md).

## One more place to look

If the client reports a connection error but local health succeeds, check that the client can reach that listening address. Loopback refers to the machine running the client. Keep a raw inference port private. Use an authenticated gateway for remote users.
