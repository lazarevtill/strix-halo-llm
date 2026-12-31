// Protocol tests only. No Pi installation, child process, provider or files required.
import assert from "node:assert/strict";
import { bindIndependentJobs } from "./pi-jobs.mjs";
import { runExample } from "./pi-example.mjs";

class FakeRpc {
  listeners = new Set();
  requests = [];
  messages = [];
  session = 1;
  resets = 0;
  disposition = "started";
  state = {};
  started = 0;
  stopped = 0;
  async start() { this.started++; }
  async stop() { this.stopped++; }
  onEvent(listener) {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }
  emit(event) {
    for (const listener of this.listeners) listener(event);
  }
  async getState() {
    return {
      sessionId: String(this.session), messageCount: this.messages.length,
      isStreaming: false, isCompacting: false, pendingMessageCount: 0,
      model: { provider: "fixture", id: "fixture" }, ...this.state,
    };
  }
  async newSession(...args) {
    assert.equal(args.length, 0);
    this.resets++;
    this.session++;
    this.messages = [];
    this.changeAfterReset?.();
    return { cancelled: false };
  }
  async getMessages() {
    return this.messages;
  }
  async prompt(text) {
    this.requests.push(text);
    if (this.disposition !== "started") return this.disposition;
    this.messages = [
      { role: "user", content: text },
      { role: "assistant", content: [{ type: "toolCall", name: "read", id: "read-one" }], stopReason: "toolUse" },
      { role: "toolResult", toolName: "read", toolCallId: "read-one", isError: false },
      { role: "assistant", content: [{ type: "text", text: "finished" }], stopReason: "stop" },
    ];
    this.emit({ type: "tool_execution_start" });
    this.emit({ type: "tool_execution_end" });
    this.emit({ type: "agent_end" });
    if (!this.hold) this.emit({ type: "agent_settled", aborted: this.aborted ?? false });
    return "started";
  }
}

const scope = Object.freeze({});
const common = '["src/api.h", "void run();"]\n';
const first = { scope, records: common + '["old.h", "removed later"]\n', task: "Check ordering." };
const second = { scope, records: common + '["limit.h", "int cap = 7;"]\n', task: "Check the boundary." };

{
  const rpc = new FakeRpc();
  const observed = [];
  rpc.onEvent(event => observed.push(event.type));
  const run = bindIndependentJobs(rpc, scope, 1000);
  assert.throws(() => bindIndependentJobs(rpc, {}, 1000));
  await assert.rejects(run({ ...first, scope: {} }), /unavailable/);
  assert.equal(rpc.requests.length, 0);
  const a = await run(first);
  await assert.rejects(run({ ...second, scope: {} }), /unavailable/);
  await assert.rejects(run({ ...second, records: [second.records] }), /plain task/);
  assert.equal(rpc.resets, 0);
  assert.equal(rpc.requests.length, 1);
  const b = await run(second);
  assert.equal(rpc.resets, 1);
  assert.equal(rpc.listeners.size, 1);
  assert.deepEqual(observed, Array(2).fill([
    "tool_execution_start", "tool_execution_end", "agent_end", "agent_settled",
  ]).flat());
  assert.deepEqual(b.map(message => message.role), ["user", "assistant", "toolResult", "assistant"]);
  assert.equal(b[1].content[0].id, b[2].toolCallId);
  assert.equal(b[1].content[0].name, b[2].toolName);
  assert.equal(b[2].isError, false);
  assert.ok(a[0].content.includes("old.h"));
  assert.ok(!b[0].content.includes("old.h") && !b[0].content.includes(first.task));
  assert.ok(b[0].content.includes(second.records) && b[0].content.endsWith(second.task));
  const pos = a[0].content.indexOf(common) + common.length;
  assert.equal(a[0].content.slice(0, pos), b[0].content.slice(0, pos));
}

{
  const rpc = new FakeRpc();
  rpc.hold = true;
  const run = bindIndependentJobs(rpc, scope, 1000);
  const pending = run(first);
  await Promise.resolve();
  assert.equal(rpc.requests.length, 1);
  await assert.rejects(run(second), /unavailable/);
  assert.equal(rpc.resets, 0);
  rpc.emit({ type: "agent_settled", aborted: false });
  await pending;
  assert.equal(rpc.listeners.size, 0);
}

for (const change of [
  rpc => { rpc.state.pendingMessageCount = 1; },
  rpc => { rpc.state.isCompacting = true; },
  rpc => { rpc.state.isStreaming = true; },
  rpc => { rpc.state.sessionFile = "persistent"; },
  rpc => { rpc.state.model = { provider: "changed", id: "fixture" }; },
  rpc => { rpc.state.model = { provider: "fixture", id: "changed" }; },
  rpc => { rpc.messages.push({ role: "user" }); },
  rpc => { rpc.session++; },
  rpc => { rpc.newSession = async () => ({ cancelled: true }); },
  rpc => { rpc.changeAfterReset = () => rpc.session--; },
  rpc => { rpc.changeAfterReset = () => rpc.messages.push({ role: "user" }); },
  rpc => { rpc.changeAfterReset = () => { rpc.state.thinkingLevel = "changed"; }; },
  rpc => { rpc.changeAfterReset = () => { rpc.state.sessionFile = "saved"; }; },
  rpc => { rpc.changeAfterReset = () => { rpc.state.pendingMessageCount = 1; }; },
]) {
  const rpc = new FakeRpc();
  const run = bindIndependentJobs(rpc, scope, 1000);
  await run(first);
  change(rpc);
  await assert.rejects(run(second), /Retire/);
  await assert.rejects(run(second), /unavailable/);
  assert.equal(rpc.requests.length, 1);
}

// A normal stop cannot compensate for a session or profile change during the turn.
for (const change of [
  rpc => { rpc.session++; },
  rpc => { rpc.state.isStreaming = true; },
  rpc => { rpc.state.thinkingLevel = "changed"; },
  rpc => { rpc.state.messageCount = rpc.messages.length + 1; },
]) {
  const rpc = new FakeRpc();
  rpc.onEvent(event => {
    if (event.type === "agent_settled") change(rpc);
  });
  const run = bindIndependentJobs(rpc, scope, 1000);
  await assert.rejects(run(first), /Retire/);
  await assert.rejects(run(second), /unavailable/);
  assert.equal(rpc.requests.length, 1);
  assert.equal(rpc.listeners.size, 1);
}

for (const change of [
  rpc => { rpc.disposition = "handled"; },
  rpc => { rpc.disposition = "queued"; },
  rpc => { rpc.aborted = true; },
  rpc => { rpc.onEvent = () => { throw new Error("fixture diagnostic"); }; },
  rpc => { rpc.getMessages = async () => []; },
  rpc => { rpc.state.sessionId = 123; },
  rpc => { rpc.messages.push({ role: "user" }); },
  rpc => { rpc.hold = true; },
]) {
  const rpc = new FakeRpc();
  change(rpc);
  const run = bindIndependentJobs(rpc, scope, rpc.hold ? 5 : 1000);
  await assert.rejects(run(first), error => /Retire/.test(error.message) && !error.message.includes("diagnostic"));
  await assert.rejects(run(second), /unavailable/);
  assert.equal(rpc.listeners.size, 0);
}
// A settled transport can still hold a failed, incomplete or missing final response.
for (const reason of ["length", "aborted", "error", "deferred", "pending", "toolUse", undefined, null]) {
  const rpc = new FakeRpc();
  rpc.getMessages = async () => {
    const last = rpc.messages.at(-1);
    if (reason === null) last.role = "toolResult";
    else last.stopReason = reason;
    return rpc.messages;
  };
  const run = bindIndependentJobs(rpc, scope, 1000);
  await assert.rejects(run(first), /Retire/);
  await assert.rejects(run(second), /unavailable/);
  assert.equal(rpc.requests.length, 1);
}

{
  // Retry recovered before settlement. Preserve earlier errors in the returned history.
  const rpc = new FakeRpc();
  rpc.hold = true;
  const run = bindIndependentJobs(rpc, scope, 1000);
  const pending = run(first);
  await Promise.resolve();
  rpc.messages.splice(1, 0, { role: "assistant", stopReason: "error" });
  rpc.emit({ type: "agent_end", willRetry: false });
  rpc.emit({ type: "agent_settled", aborted: false });
  const result = await pending;
  assert.equal(result[1].stopReason, "error");
  assert.equal(result.at(-1).stopReason, "stop");
}

{
  const jobs = [first, second].map(({ records, task }) => ({ records, task }));
  const rpc = new FakeRpc();
  for (const invalid of [[], [first], [jobs[0], { task: "" }], [{ task: "x", args: [] }]]) {
    await assert.rejects(runExample(rpc, invalid, () => {}), /authorized batch/);
  }
  assert.equal(rpc.started, 0);
  const batches = [];
  await runExample(rpc, jobs, messages => batches.push(messages));
  assert.equal(batches.length, 2);
  assert.deepEqual([rpc.started, rpc.resets, rpc.stopped], [1, 1, 1]);
  const failed = new FakeRpc();
  await assert.rejects(runExample(failed, jobs, () => { throw new Error("unverified"); }), /unverified/);
  assert.deepEqual([failed.requests.length, failed.stopped], [1, 1]);
}
console.log("Pi job boundary checks passed.");
