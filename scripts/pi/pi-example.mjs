// Run only with one trusted batch in an already authorized Pi environment.
import { json } from "node:stream/consumers";
import { fileURLToPath } from "node:url";
import { bindIndependentJobs } from "./pi-jobs.mjs";

export async function runExample(client, jobs, onResult) {
  if (!Array.isArray(jobs) || jobs.length === 0 || typeof onResult !== "function" ||
      !jobs.every(job => typeof job?.task === "string" && job.task.trim() &&
        (job.records === undefined || typeof job.records === "string") &&
        Object.keys(job).every(k => k === "task" || k === "records"))) {
    throw new TypeError("Expected one authorized batch of plain tasks");
  }
  const scope = Object.freeze({});
  try {
    await client.start();
    const run = bindIndependentJobs(client, scope, 120_000);
    for (const { task, records } of jobs) {
      const messages = await run({ scope, task, records });
      await onResult(messages);
    }
  } finally {
    await client.stop();
  }
}

if (import.meta.main) {
  if (process.argv.length !== 3 || process.argv[2] !== "--run" || process.stdin.isTTY) {
    console.error("Supply a trusted JSON array on stdin and opt in with --run.");
    process.exitCode = 2;
  } else {
    try {
      const jobs = await json(process.stdin);
      const { RpcClient } = await import("@earendil-works/pi-coding-agent");
      const cliPath = fileURLToPath(import.meta.resolve("@earendil-works/pi-coding-agent/rpc-entry"));
      const client = new RpcClient({
        cliPath,
        args: ["--no-session", "--no-tools", "--no-mcp", "--no-extensions", "--no-approve",
          "--no-context-files", "--no-skills", "--no-prompt-templates", "--no-themes"],
      });
      await runExample(client, jobs, messages => {
        if (!messages.at(-1).content.some(c => c.type === "text" && c.text.trim())) {
          throw new Error("Missing answer");
        }
      });
      console.log(JSON.stringify({ completed: jobs.length }));
    } catch {
      console.error("Pi batch stopped. Review local diagnostics before retrying.");
      process.exitCode = 1;
    }
  }
}
