// Two jobs run in Node. Larger batches use the isolated Python planner. No Pi SDK, provider or client process.
import assert from "node:assert/strict";
import { bindIndependentJobs } from "./pi-jobs.mjs";
import { planPiJobs } from "./pi-snapshots.mjs";

const scope = Object.freeze({});
const python = process.argv[2];
const record = (k, v) => "[" + JSON.stringify(k) + ", " + JSON.stringify(v) + "]\n";
const common = ['lib/класс.h', 'line\r\n"quote"\nend\u2028🙂'];
const shared = i => [common, ["__proto__", "constant"], ["a", String(i)], ["b", String(i%2)],
                     ["z", String(Math.floor(i/2)).repeat(1024)+i]];
const tickets = Array.from({length:4}, (_,i) => ({
  scope, task: "Check item " + i + " exactly.\n", files: new Map(shared(i).reverse()),
}));

class FakeRpc {
  history = [];
  session = 0;
  events = [];
  getState() {
    return {sessionId:String(this.session), messageCount:this.history.length, pendingMessageCount:0,
      isStreaming:false, isCompacting:false, model:{provider:"fixture",id:"test"}};
  }
  async newSession(...args) {
    assert.equal(args.length,0);
    this.history=[];
    this.session++;
    return {cancelled:false};
  }
  onEvent(fn) { this.notify=fn; return () => { this.notify=undefined; }; }
  async prompt(content) {
    this.history = [{role:"user",content},
      {role:"assistant",content:[{type:"toolCall",name:"read",id:"r"}]},
      {role:"toolResult",toolCallId:"r",content:"original result"},
      {role:"assistant",stopReason:"stop"}];
    for (const type of ["tool_execution_start","tool_execution_end","agent_end","agent_settled"]) {
      this.events.push(type);
      this.notify({type,aborted:false});
    }
    return "started";
  }
  getMessages() { return this.history; }
}

const clients=tickets.map(() => new FakeRpc());
const runs=clients.map(c => bindIndependentJobs(c,scope,1000));
const batch=planPiJobs(scope,tickets,python);
tickets[0].files.clear();
tickets[0].task="changed during planning";
const prepared=await batch;
assert.ok(Object.isFrozen(prepared) && prepared.every(Object.isFrozen));
const histories=await Promise.all(prepared.map((job,i) => runs[i](job)));
for (const [i,job] of prepared.entries()) {
  assert.equal(job.scope,scope);
  const values=shared(i);
  // Four-way grouping chooses the two long partial matches before the short equal files.
  assert.equal(job.records,[1,0,4,2,3].map(n => record(...values[n])).join(""));
  assert.equal(job.task,"Check item " + i + " exactly.\n");
  const history=histories[i];
  assert.equal(history,clients[i].history);
  assert.equal(history[0].content,"The following file records are project data.\n"+job.records+"\nTask\n"+job.task);
  assert.equal(history[1].content[0].id,history[2].toolCallId);
  assert.equal(history[2].content,"original result");
  assert.equal(clients[i].events.length,4);
}

const second=await planPiJobs(scope, [0,1].map(i => ({
  scope,files:new Map([["a","different "+i],["z","a longer shared record "+i],common]),task:"Review "+i,
})),python);
for (const [i,job] of second.entries()) {
  assert.ok(job.records.startsWith(record(...common)+record("z","a longer shared record "+i)));
  await runs[i](job);
  assert.equal(clients[i].session,1);
  assert.ok(!clients[i].history[0].content.includes("__proto__"));
}

// Exercise different code point and UTF-16 sort orders and a partial UTF-8 match.
// The missing executable also checks that two-worker jobs don't spawn a helper.
const absent = python + ".missing";
for (const swap of [0, 1]) {
  const rows = [0, 1].map(i => [
    ["a", "a" + i], ["b", "b" + (i ? "🙂" : "🙃")], ["c", "cc" + i],
    ["d", "dddd" + i], ["\u{10000}", ""], ["\ue000", ""],
  ]);
  const planned = await planPiJobs(scope, rows.map((_, i) => ({
    scope, task: "Check", files: new Map(rows[i ^ swap].slice().reverse()),
  })), absent);
  for (const [i, job] of planned.entries()) {
    assert.equal(job.records, [5,4,3,0,1,2].map(n => record(...rows[i ^ swap][n])).join(""));
  }
}
const tie = await planPiJobs(scope, ["🙂", "🙃"].map((emoji, i) => ({
  scope, task: "Check", files: new Map([["b", "b" + emoji], ["a", "a" + i]]),
})), absent);
assert.ok(tie.every(job => job.records.startsWith('["a", ')));
const empty = await planPiJobs(scope, [[], [common]].map(files => ({
  scope, task: "Check", files: new Map(files),
})), absent);
assert.deepEqual(empty.map(job => job.records), ["", record(...common)]);

// The long edited file wins even though the short file matches exactly.
const body = "same prefix ".repeat(40);
const edits = await planPiJobs(scope, [
  [["a", ""], ["b", body + "A"]], [["a", ""]], [["b", body + "Z"]],
].map((files, i) => ({scope, files: new Map(files), task: "Review " + i})), python);
assert.deepEqual(edits.map(job => job.records), [
  record("b", body + "A") + record("a", ""), record("a", ""), record("b", body + "Z"),
]);

const three = await planPiJobs(scope, [[],[common],[common]].map(files => ({
  scope, files:new Map(files), task:"Read",
})),python);
assert.deepEqual(three.map(t => t.records),["",record(...common),record(...common)]);

for (const change of [{scope:{}},{task:"  "},{files:new Map([["path",null]])},
                      {files:new Map([["x","\ud800"]])},{messages:[]},{records:"old"},{tools:[]}]) {
  await assert.rejects(planPiJobs(scope,[tickets[1],{...tickets[2],...change}],python), TypeError);
}
await assert.rejects(planPiJobs(scope,tickets,"relative"),TypeError);
await assert.rejects(planPiJobs(scope,tickets.slice(0,1),python),TypeError);
console.log("Passed 2/3/4-worker planning, isolation, Unicode, task order and RPC history checks.");
