// Offline. No client, network, project files or tool execution.
import assert from "node:assert/strict";
import { fieldTemplate, expectPiFields } from "./pi-fields.mjs";

const current = { identifier: "retry", testLabel: "CASE-Aa19", retryLimit: 5, buildId: "007" };
const answer = "retry CASE-Aa19 5 007";
const text = value => ({ type: "text", text: value });
const transcript = (...content) => [
  { role: "user", content: "Ticket" + fieldTemplate },
  { role: "assistant", stopReason: "stop", content },
];
const verify = expectPiFields(current);
assert.equal(fieldTemplate.split("\n").at(-1), "<lowercase_identifier> <TEST_LABEL> <RETRY_LIMIT> <BUILD_ID>");
for (const v of Object.values(current)) assert.ok(!fieldTemplate.includes(String(v)));
verify(transcript({ type: "thinking", thinking: "hidden" }, text("  retry CASE-Aa19 "), text("5 007\n")));

for (const bad of [
  "retry CASE-Aa19 007", "retry CASE-Aa19 007 5", "retry CASE-Aa19 5 7",
  "retry CASE-Aa19 3 007", "cancel CASE-Aa19 5 007", "retry CASE-aa19 5 007",
  "retry CASE-Aa19 5 008", answer + " extra", answer.replace(" ", "  "),
  answer.replace(" ", "\n"), fieldTemplate, "",
]) {
  assert.throws(() => verify(transcript(text(bad))), /^Error: Incomplete or incorrect Pi reply$/);
}
for (const bad of [
  [], null, transcript({ type: "thinking", thinking: answer }),
  transcript(text(answer), { type: "toolCall" }), transcript(text(7)),
  [...transcript(text(answer)), { role: "assistant", stopReason: "length", content: [text(answer)] }],
  [...transcript(text(answer)), { role: "toolResult", content: [text(answer)] }],
]) assert.throws(() => verify(bad));
for (const change of [
  { identifier: "Retry" }, { testLabel: "BAD LABEL" }, { retryLimit: -1 },
  { buildId: Number.MAX_SAFE_INTEGER + 1 }, { buildId: "" }, { buildId: "1e2" },
]) assert.throws(() => expectPiFields({ ...current, ...change }), TypeError);

// Capture by value before planning. A changed build with the same label requires a fresh check.
current.buildId = "008";
const updated = expectPiFields(current);
const results = await Promise.allSettled([verify, updated].map(async check => check(transcript(text(answer)))));
assert.deepEqual(results.map(v => v.status), ["fulfilled", "rejected"]);
updated(transcript(text("retry CASE-Aa19 5 008")));
console.log("Pi ticket fields passed.");
