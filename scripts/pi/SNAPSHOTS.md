# Prepare independent Pi jobs from the same project

Use `planPiJobs` when two to four workers have independent questions about complete, unordered file snapshots. The caller supplies current file contents. Authorize the entire batch for one user, project and permission set before planning. Use a different scope object and separate worker profiles for each trust boundary.

From the repository root, test with Node.js 22.19 or later and a trusted local Python 3.10+ interpreter. This runs the real planner on synthetic files and uses fake Pi workers.

```sh
node scripts/pi/pi-snapshots.test.mjs "$(python3 -c 'import sys; print(sys.executable)')"
```

```powershell
node .\scripts\pi\pi-snapshots.test.mjs (python -c "import sys; print(sys.executable)")
```

## Connect an existing dispatcher

Use one exclusive [Pi worker](README.md) per job. Keep the approved provider, policy, tools and auxiliary requests. Bind the workers once. Give each an empty, temporary session with no session file. The example assumes an existing owner object `scope`, already-started clients and the host's own authorization and verification functions.

```js
import { bindIndependentJobs } from "./scripts/pi/pi-jobs.mjs";
import { planPiJobs } from "./scripts/pi/pi-snapshots.mjs";

const runs = clients.map(client => bindIndependentJobs(client, scope, turnTimeoutMs));

async function dispatch(tickets) {
  if (tickets.length !== runs.length) throw new Error("Worker count changed");
  const jobs = tickets.map(({ scope, files, task }) => ({ scope, files, task }));
  const planned = await planPiJobs(scope, jobs, pythonExecutable);
  // The owner checks that permissions and the workspace are still current.
  await verifyDispatch(scope, tickets, planned);
  return Promise.allSettled(planned.map(async (job, i) => {
    const transcript = await runs[i](job);
    return verifyResult(tickets[i], transcript);
  }));
}
```

Each authorized ticket supplies its original scope object, a `Map` of file names to complete strings, and a nonempty task. Keep the ticket list and worker order fixed. Use an empty map for a native read with no inline files. Only calling the worker sends a prompt. The host owns deadlines, progress and side effects. Check every settled result, including the tool name, call ID, path, result and answer. Retire a worker on an uncertain outcome. Never retry a whole group automatically.

## What changes

One isolated Python process per batch orders the file records. Supply the absolute path of a trusted interpreter from the host. Never let a ticket choose the executable or worker. File data travels through a local pipe. Only per-worker indices come back. Each index must appear exactly once in its own snapshot. The adapter builds each worker's JSON lines from that worker's original strings, keeps its task last and returns the jobs in caller order. The planner receives no questions, credentials or transcripts.

Two jobs use `align_pair`, three use `group_related` and four use [`split_four`](../four_snapshots.py). Planning leaves message roles, tool schemas and follow-up requests to Pi. Use the ordinary session for follow-ups or order-sensitive work. Rebuild snapshots after edits. A change of workspace or authorization requires a new scope and workers.

Measure planning time, fresh input tokens, first useful tool response and completion time against the same jobs in filename order. Rotate the order and verify changed facts. A longer textual prefix may still miss because of template formatting, placement or checkpoint retention. Count the local planning process in end-to-end time.

## Reject incomplete work

An assistant can stop normally after omitting a requested field. Compare each value with the current files, including small edits near the start of a shared header. Verify the allowed tool sequence at execution time. If a task permits one read, block any repeat before it executes. Keep failures in the report and leave elapsed time out of the comparison when either group fails.
