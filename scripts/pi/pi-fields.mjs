// Opt in only for tickets whose four values are known to the host.
export const fieldTemplate =
  "\nOutput template (replace each placeholder with its value and omit the angle brackets):\n" +
  "<lowercase_identifier> <TEST_LABEL> <RETRY_LIMIT> <BUILD_ID>";

// Keep this closure with the authorized ticket. Send only the template to the worker.
export function expectPiFields({ identifier, testLabel, retryLimit, buildId }) {
  const decimal = n => (Number.isSafeInteger(n) && n >= 0) || (typeof n === "string" && /^[0-9]+$/.test(n));
  if (typeof identifier !== "string" || !/^[a-z_][a-z_0-9]*$/.test(identifier) ||
      typeof testLabel !== "string" || !/^[A-Za-z0-9_.-]+$/.test(testLabel) ||
      !decimal(retryLimit) || !decimal(buildId)) {
    throw new TypeError("Invalid expected ticket fields");
  }
  const expected = [identifier, testLabel, retryLimit, buildId].join(" ");

  // Throw so Promise.allSettled reports a rejected job. Tool and revision checks stay with the host.
  return function verifyReply(messages) {
    const last = Array.isArray(messages) && messages.at(-1);
    const parts = last?.content;
    if (last?.role === "assistant" && last.stopReason === "stop" && Array.isArray(parts)) {
      let text = "";
      for (const part of parts) {
        if (part?.type === "thinking") continue;
        if (part?.type !== "text" || typeof part.text !== "string") {
          throw new Error("Unexpected Pi reply block");
        }
        text += part.text;
      }
      if (text.trim() === expected) return;
    }
    throw new Error("Incomplete or incorrect Pi reply");
  };
}
