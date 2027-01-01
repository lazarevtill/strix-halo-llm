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

For two jobs, `planPiJobs` orders the files inside Node.js. It puts identical records first, then picks the two remaining records with the longest matching start. It compares complete Unicode characters and counts their UTF-8 bytes. It uses the same tie breaker as [the Python helper](../shared_context.py). Every worker still gets every byte of its own files.

Three or four jobs use [`align_edits=True`](../shared_context.py) in one isolated Python process. It minimizes distinct prefix bytes, including matching text before the first edit. The [Git history replay](../../docs/RESULTS.md#ordering-edited-files-across-workers) compares this with grouping whole records or pairing workers. Only file records go in and only local file indices come back. Supply a trusted, absolute Python path for all batch sizes. Only the host chooses the executable.

The adapter checks every index and returns jobs in caller order, with the task last. Pi keeps control of message roles, tools and follow-ups. Use the ordinary session for order-sensitive work. Rebuild snapshots after an edit. A change of workspace or authorization requires a new scope and workers.

### Choose a batch size

- Submit all four together if the dispatcher needs to discover which jobs share files.
- If two independent pairs already have separate queues, plan each pair as soon as both jobs are ready. Check that all four results still go to the original tickets.
- If the second job needs the first job’s result, keep that dependency explicit. Never reuse another worker’s tool result to save a call.

Measure from the start of planning through the last verified answer. Record the time to send the first request, fresh input tokens, generated tokens, the first useful tool result and whether the answer used the current revision. Swap the launch order and repeat. Compare the exact file order when isolating planning time. A longer text match can still miss after tokenization or slot placement.

## Reject incomplete work

If a ticket asks for four facts, put the exact format after the shared files and the ticket. For example, ask the worker to return one line in this form.

```text
Replace each placeholder with its value and omit the angle brackets.
<lowercase_identifier> <TEST_LABEL> <RETRY_LIMIT> <BUILD_ID>
```

Check the field count, order and values against that ticket's current revision. Keep expected answers outside the prompt.

For tickets with a known answer, use the optional [field check](pi-fields.mjs). Prepare the checks from trusted facts before planning. Send only the task and the template. This variant uses the same imports, workers and host checks as the dispatcher above. Have `verifyResult` reject any permission, revision or tool mismatch.

```js
import { fieldTemplate, expectPiFields } from "./scripts/pi/pi-fields.mjs";

async function dispatchChecked(tickets) {
  if (tickets.length !== runs.length) throw new Error("Worker count changed");
  const checks = tickets.map(t => expectPiFields(t.expected));
  const jobs = tickets.map(({ scope, files, task }) => {
    if (typeof task !== "string" || !task.trim()) throw new TypeError("Missing task");
    return { scope, files, task: task + fieldTemplate };
  });
  const planned = await planPiJobs(scope, jobs, pythonExecutable);
  await verifyDispatch(scope, tickets, planned);
  return Promise.allSettled(planned.map(async (job, i) => {
    const transcript = await runs[i](job);
    const result = await verifyResult(tickets[i], transcript);
    checks[i](transcript);
    return result;
  }));
}
```

Each `expected` object needs a lowercase `identifier`, a case-sensitive `testLabel`, a `retryLimit` and a `buildId`. Use decimal strings to preserve leading zeros. The check requires a final assistant message with a normal stop and exactly four values separated by single spaces. It ignores thinking blocks and outer whitespace. A mismatch rejects that job. Run `node scripts/pi/pi-fields.test.mjs` for offline checks.

An assistant can stop normally after omitting a requested field. Compare each value with the current files, including small edits near the start of a shared header. Verify the allowed tool sequence at execution time. If a task permits one read, block any repeat before it executes. Keep failures in the report and leave elapsed time out of the comparison when either group fails.

## Repeat the planning test

Use a trusted full checkout of the [public guide repository](https://github.com/lazarevtill/strix-halo-llm) with both revisions available. The commands below use Git Bash or another POSIX shell. Choose two unused paths in the parent directory. No service, client profile or API key is needed.

```sh
git -c core.autocrlf=false worktree add --detach ../pi-before 482cc3e650f91559f999a11e04a7abe0574bf862
git -c core.autocrlf=false worktree add --detach ../pi-after 6c82a4465147ff1e4caf7250bfd204b8ccf7e6b8
node scripts/pi/replay-planning.mjs "$(python -c 'import sys; print(sys.executable)')" ../pi-before/scripts ../pi-after/scripts
```

The replay checks the UTF-8 contents of the two script trees before loading their planners. Keep the worktrees clean. It warms up each input once, times 24 pairs per input and compares the bytes returned to each worker. Run it twice to match the [timing file](planning.csv), which adds a run number. A `first` value of 0 means the Python path ran first. A value of 1 means Node.js ran first.

The first three inputs use consecutive revisions of a module, the Pi folder and the complete set of 116 script and guide files. One stress case adds a different ending to every file. The final case puts the two Pi versions under two directory names. It compares finding all four jobs’ groups with a caller that already knows the pairs. The timing excludes file reads, verification and network calls. Check the Node.js event loop separately if the dispatcher also serves requests.
