---
layout: guide
order: 12
section: Operate
platform: Shared method
title: "Route requests across hosts"
description: "Keep follow-ups on a healthy worker and protect tool calls during failover."
keywords: "routing failover multi host sticky sessions router gateway"
---

# Route requests across hosts

Treat each host as an independent inference endpoint. Adding hosts can increase the number of active requests. It does not automatically combine memory or extend one request's context limit.

## Before routing traffic

1. Check availability, actual cache size, per-request ceiling and slot count on each host. Follow [allocation verification](MULTI-USER.md#verify-both-layers).
2. Confirm that the requested route supports the same tools and input types on each eligible host. Keep the topology and credentials in private configuration.
3. When a single route can select different hosts, advertise a context limit that each eligible host can serve. Account for the largest reply.
4. Prefer the same healthy worker for a follow-up when cache reuse matters. Clients must be able to resend their own history after a worker change.

## Verify failover

Use a disposable session. Record the selected worker, queue delay, prefix reuse, first visible output and completion state. A different worker may need to evaluate the entire prefix. Check the deadline on every hop.

When a streamed response stops, determine whether the client already executed a tool. Replaying a write or external action can duplicate its effect. Reconcile the prior outcome before retrying.

Monitor each host separately. See [benchmarking](BENCHMARKS.md) and [troubleshooting](TROUBLESHOOTING.md).
