import { execFile } from "node:child_process";
import { isAbsolute } from "node:path";
import { fileURLToPath } from "node:url";

const helper = fileURLToPath(new URL("./snapshot-order.py", import.meta.url));
const text = value => typeof value === "string" && value.isWellFormed();

function orderFiles(python, snapshots) {
  return new Promise((resolve, reject) => {
    const fail = () => reject(new Error("Snapshot planner failed before dispatch"));
    const child = execFile(python, ["-IBS", helper], {
      cwd: fileURLToPath(new URL(".", import.meta.url)),
      env: process.platform === "win32" ? { SystemRoot: process.env.SystemRoot } : {},
      timeout: 15000, windowsHide: true, shell: false,
    }, (error, stdout) => {
      if (error) return fail();
      try { resolve(JSON.parse(stdout)); } catch { fail(); }
    });
    if (!child.stdin) return fail();
    child.stdin.on("error", fail);
    child.stdin.end(JSON.stringify(snapshots));
  });
}

// Only for *new* jobs in one already-authorized scope. No client calls or sessions.
export async function planPiJobs(scope, jobs, python) {
  if (!scope || typeof scope !== "object" || !Array.isArray(jobs) || ![2, 3, 4].includes(jobs.length) ||
      !isAbsolute(python)) throw new TypeError("Expected a trusted scope, two to four jobs and an absolute Python path");

  // Copy all inputs before yielding. The helper receives only file pairs.
  const frozen = Array.from(jobs, job => {
    if (job?.scope !== scope || !text(job.task) || !job.task.trim() || !(job.files instanceof Map) ||
        Object.keys(job).some(k => !["scope", "task", "files"].includes(k))) {
      throw new TypeError("Expected authorized jobs with only scope, task and files");
    }
    const files = [...Map.prototype.entries.call(job.files)];
    if (!files.every(([path, body]) => text(path) && path && text(body))) {
      throw new TypeError("Expected named UTF-8 files");
    }
    return { task: job.task, files };
  });
  const orders = await orderFiles(python, frozen.map(job => job.files));
  if (!Array.isArray(orders) || orders.length !== frozen.length) throw new Error("Invalid job count");
  return Object.freeze(frozen.map(({ task, files }, i) => {
    const order = orders[i];
    if (!Array.isArray(order) || order.length !== files.length || new Set(order).size !== files.length ||
        !order.every(n => Number.isSafeInteger(n) && n >= 0 && n < files.length)) {
      throw new Error("Invalid file permutation");
    }
    const records = order.map(n => {
      const [path, body] = files[n];
      return "[" + JSON.stringify(path) + ", " + JSON.stringify(body) + "]\n";
    }).join("");
    return Object.freeze({ scope, records, task });
  }));
}
