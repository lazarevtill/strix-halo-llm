// Run against two clean, trusted copies of the public scripts. See SNAPSHOTS.md.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync } from "node:fs";
import { isAbsolute, resolve, sep } from "node:path";
import { pathToFileURL } from "node:url";

const [python, before, after] = process.argv.slice(2);
assert(python && isAbsolute(python) && before && after, "Expected absolute Python path and two scripts directories");
const hash = s => createHash("sha256").update(s).digest("hex");

function load(dir, digest) {
  const names = readdirSync(dir, { recursive: true }).map(p => p.split(sep).join("/"))
    .filter(p => /\.(py|mjs|js|ps1|md)$/.test(p)).sort();
  const files = names.map(path => ["scripts/" + path, readFileSync(resolve(dir, path), "utf8")]);
  assert.equal(hash(JSON.stringify(files)), digest, "Expected clean pinned script bytes. Check revision and line endings.");
  return files;
}
const scripts = [
  load(before, "ee0ccf0275b1c6c449c5c79d3759d5f9495f324ed6ed2ae0f5f20a54a83db290"),
  load(after, "ea183d4a91dac9346cdb4f601b2a234d0d416630883d7ad3e29d95bafac5eae4"),
];
const [old, plan] = await Promise.all([before, after].map(async dir =>
  (await import(pathToFileURL(resolve(dir, "pi/pi-snapshots.mjs")))).planPiJobs));
const scope = Object.freeze({});
const pi = scripts.map(files => files.filter(([path]) => path.startsWith("scripts/pi/")));

async function knownPairs(scope, jobs, python) {
  const [a, b] = await Promise.all([[0, 3], [1, 2]].map(ix => plan(scope, ix.map(i => jobs[i]), python)));
  return [a[0], b[0], b[1], a[1]];
}

const cases = [
  ["module", pi.map(files => files.filter(([path]) => path.endsWith("/pi-snapshots.mjs")))],
  ["package", pi],
  ["scripts", scripts],
  ["every-file-edit", [0, 1].map(i => scripts[1].map(([path, s]) => [path, s + "\n" + i]))],
  ["two-folders", [["a/", 0], ["b/", 0], ["b/", 1], ["a/", 1]].map(([dir, i]) =>
    pi[i].map(([path, s]) => [dir + path, s]))],
].map(([name, files]) => ({
  name, jobs: files.map((entries, i) => ({ scope, task: "Ticket " + i, files: new Map(entries) })),
  variants: files.length === 2 ? [old, plan] : [plan, knownPairs],
}));

console.log("input,round,first,python_ms,node_ms");
for (let round = -1; round < 24; ++round) {
  for (let t = 0; t < cases.length; ++t) {
    const { name, jobs, variants } = cases[(Math.floor((round + 2) / 2) + t) % cases.length];
    const order = (round + t) & 1 ? [1, 0] : [0, 1];
    const times = [], results = [];
    for (const arm of order) {
      const run = variants[arm];
      const start = performance.now();
      const output = await run(scope, jobs, python);
      times[arm] = performance.now() - start;
      assert.equal(output.length, jobs.length);
      results[arm] = output.map(({ scope: owner, records, task }, i) => {
        assert(owner === scope && task === jobs[i].task);
        return hash(records);
      });
    }
    assert.deepEqual(results[0], results[1]);
    if (round >= 0) console.log([name, round, order[0], ...times.map(v => v.toFixed(6))].join(","));
  }
}
