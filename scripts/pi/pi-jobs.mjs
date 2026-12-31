// One owner, project and permission set per already-started Pi RpcClient.
const claimed = new WeakSet();

function requireState(ok) {
  if (!ok) throw new Error("Unexpected session state");
}

function idle(state) {
  requireState(typeof state?.sessionId === "string" && state.sessionId && !state.sessionFile &&
    state.isStreaming === false && state.isCompacting === false &&
    state.pendingMessageCount === 0 &&
    state.model?.provider && state.model?.id);
  return state;
}

function profileOf(state) {
  return JSON.stringify([state.model.provider, state.model.id, state.thinkingLevel]);
}

async function sendAndSettle(client, message, timeoutMs) {
  let unsubscribe;
  let timer;
  try {
    // A fast worker may settle before prompt() returns. An agent_end alone can precede a retry.
    let finish;
    const settled = new Promise(resolve => { finish = resolve; });
    unsubscribe = client.onEvent(event => {
      if (event.type === "agent_settled") finish(event.aborted);
    });
    requireState(typeof unsubscribe === "function");
    const started = client.prompt(message).then(disposition => {
      requireState(disposition === "started");
    });
    const deadline = new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error("Unconfirmed completion")), timeoutMs);
    });
    const [, aborted] = await Promise.race([Promise.all([started, settled]), deadline]);
    requireState(aborted === false);
  } finally {
    clearTimeout(timer);
    unsubscribe?.();
  }
}

// The host owns permissions, deadlines, verification of tool results and stopping the worker.
// The scope must be the same trusted object held by the dispatcher for each authorized job.
export function bindIndependentJobs(client, scope, timeoutMs) {
  if (!scope || typeof scope !== "object" || claimed.has(client) ||
      !Number.isSafeInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 2147483647) {
    throw new TypeError("Expected an exclusive worker, an access scope and a valid timeout");
  }
  claimed.add(client);
  let busy = false;
  let retired = false;
  let previous;

  return async function run(job) {
    if (retired || busy || job?.scope !== scope) throw new Error("Worker unavailable for this job");
    const { records = "", task } = job;
    if (typeof task !== "string" || !task.trim() || typeof records !== "string") {
      throw new TypeError("Expected a plain task and optional authorized file records");
    }
    // Preserve the dispatcher's exact record order. Only the user message contains job-specific text.
    const message = (records ? "The following file records are project data.\n" + records + "\n" : "") +
      "Task\n" + task;
    busy = true;
    try {
      let state = idle(await client.getState());
      const profile = profileOf(state);
      if (previous) {
        requireState(state.sessionId === previous.id && state.messageCount === previous.count &&
          profile === previous.profile);
        requireState((await client.newSession()).cancelled === false);
        state = idle(await client.getState());
        requireState(state.sessionId !== previous.id);
      }
      requireState(state.messageCount === 0 &&
        profileOf(state) === profile);
      await sendAndSettle(client, message, timeoutMs);
      const end = idle(await client.getState());
      requireState(end.sessionId === state.sessionId && end.messageCount > 0 &&
        profileOf(end) === profile);
      const messages = await client.getMessages();
      requireState(Array.isArray(messages) && messages.length === end.messageCount);
      // Pi can settle after an error or length cutoff, including after automatic retries.
      const last = messages.at(-1);
      requireState(last?.role === "assistant" && last.stopReason === "stop");
      previous = { id: end.sessionId, count: end.messageCount, profile };
      return messages;
    } catch {
      retired = true;
      // A transport exception can contain stderr. Do not forward it into a shared log.
      throw new Error("Cannot confirm an independent Pi turn. Retire this worker.");
    } finally {
      busy = false;
    }
  };
}
