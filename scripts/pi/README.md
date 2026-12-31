# Reuse a Pi process for independent coding jobs

Keep one Pi RPC process alive for a developer working in one project with one set of permissions. Give independent tickets fresh sessions. Keep related follow-ups in their existing session. Use separate processes and profiles for parallel work or different users.

For two to four fresh tickets with unordered files, [prepare a batch of snapshots](SNAPSHOTS.md) and bind one worker per ticket.

## Try the checks offline

From the repository root, run `node scripts/pi/pi-jobs.test.mjs`. The tests use a fake client. They exercise session resets, changed files, ordered tool results, overlapping jobs, retries, timeouts and incomplete answers. No Pi installation or connection is needed.

## Connect an existing worker

Start an exclusive `RpcClient` with `--no-session` and your usual approved tools. Authorize each task and file before dispatch. The dispatcher owns the scope object and supplies the same object by identity for each authorized job.

```js
import { bindIndependentJobs } from "./scripts/pi/pi-jobs.mjs";

const run = bindIndependentJobs(client, scope, turnTimeoutMs);
try {
  for (const job of authorizedJobs) {
    const messages = await run({
      scope: job.scope,
      records: job.records,
      task: job.question,
    });
    await verifyResult(job, messages);
  }
} finally {
  await client.stop();
}
```

Keep policy and tools stable. Pass current, authorized file records before the changing question. With [the shared context helper](../shared_context.py), use `common + tails[i]` and rebuild the snapshot after edits. Omit `records` for a native file read. If two complete snapshots are ready together, [put the later edit first](../../docs/CACHE.md#put-the-later-edit-first) to extend the common prefix.

## Check the boundary

- The helper requires an idle, empty session with no session file. Between jobs it calls `newSession()` without a parent. It checks that the reset succeeded, the session ID changed, the message count and queue are empty, and the provider, model ID and thinking level stayed the same.
- It waits for prompt acceptance and `agent_settled`. An earlier `agent_end` can precede a retry. It checks history length and a final assistant `stop`. The caller still verifies each tool name, path, call ID, result and answer.
- Test two files with different labels, then change one and repeat. Require the new value and reject stale or unrelated labels. Measure first useful tool time, total job time and fresh input tokens against a new process. Use the server token counters to confirm a cache hit.
- An extra read can cost another round trip even after a correct tool result. Check the expected call count before accepting an answer.
- The turn timer covers acceptance and settlement. Set a separate deadline for the entire job. Retire the worker after an uncertain turn and inspect side effects before retrying. Resetting a session leaves permissions, extensions and files in place. Replace the process if any trust boundary changes.

## Optional text-only example

[The SDK example](pi-example.mjs) targets `@earendil-works/pi-coding-agent` 1.3.0 and Node.js 22.19 or later. The package must be resolvable from the script. It inherits your environment and can forward diagnostics to stderr. Use an isolated, approved profile and keep diagnostics private.

The following command **sends real requests** with tools and project discovery disabled. Supply a trusted JSON array of objects with a nonempty `task` string and optional `records` string. It checks for nonempty final text and prints only a completion count.

```sh
node scripts/pi/pi-example.mjs --run < jobs.json
```

For PowerShell 7 with UTF-8 output, use `Get-Content -LiteralPath .\jobs.json -Raw -Encoding UTF8 | node .\scripts\pi\pi-example.mjs --run`.
