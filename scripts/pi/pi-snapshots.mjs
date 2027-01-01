import { execFile } from "node:child_process";
import { isAbsolute } from "node:path";
import { fileURLToPath } from "node:url";

const helper = fileURLToPath(new URL("./snapshot-order.py", import.meta.url));
const text = value => typeof value === "string" && value.isWellFormed();

const record = ([path, body]) => "[" + JSON.stringify(path) + ", " + JSON.stringify(body) + "]\n";

// Count only complete characters, as in shared_context._align_first_pair.
function sharedBytes(a, b) {
  let i = 0;
  while (i < a.length && a[i] === b[i]) ++i;
  while (i && (a[i] & 0xc0) === 0x80) --i;
  return i;
}

function orderPair(snapshots) {
  const maps = snapshots.map(files => new Map(files));
  const common = [[], []], rest = [[], []];
  snapshots.forEach((files, side) => {
    const sorted = files.map(([path], index) => ({ path: Buffer.from(path), index }));
    // UTF-8 byte order matches Python's code point order, including astral characters.
    sorted.sort((a, b) => Buffer.compare(a.path, b.path));
    for (const { index } of sorted) {
      const [path, body] = files[index];
      if (maps[1 - side].get(path) === body) common[side].push(index);
      else rest[side].push({ side, index, bytes: Buffer.from(record(files[index])) });
    }
  });
  if (rest[0].length && rest[1].length) {
    let best = sharedBytes(rest[0][0].bytes, rest[1][0].bytes);
    let move = [];
    const sorted = rest.flat().sort((a, b) => Buffer.compare(a.bytes, b.bytes));
    for (let i = 1; i < sorted.length; ++i) {
      const a = sorted[i - 1], b = sorted[i];
      if (a.side === b.side) continue;
      const n = sharedBytes(a.bytes, b.bytes);
      if (n > best) {
        best = n;
        move = [a, b];
      }
    }
    for (const row of move) {
      const files = rest[row.side];
      files.splice(files.indexOf(row), 1);
      files.unshift(row);
    }
  }
  return rest.map((rows, i) => common[i].concat(rows.map(r => r.index)));
}

function orderFiles(python, snapshots) {
  if (snapshots.length === 2) return orderPair(snapshots);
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
    const records = order.map(n => record(files[n])).join("");
    return Object.freeze({ scope, records, task });
  }));
}
