---
layout: guide
order: 2
section: Start
platform: Shared method
title: "Connect OpenCode and other coding clients"
description: "Match the provider schema to your client and verify tools through an API gateway."
keywords: "OpenCode v1 v2 Codex Claude Code Bifrost Pi RPC OpenBot Hermes new_session agent_settled prefix reuse session affinity planPiJobs Invalid URL provider providers baseURL reasoning_content OPENCODE_CONFIG IDE API"
---

# Connect OpenCode and other coding clients

Use the tested custom OpenAI-compatible provider from private configuration. A direct local base URL typically ends in `/v1`. Keep the endpoint, full route, credentials and budgets together. Native router discovery can expect another mode. Leave a working single-model server alone.

## Establish the route

1. Check `GET /v1/models` using the same identity as the client. Preserve every slash in the returned route. Keep the response private.
2. Verify a small completion, using the [direct API example](INSTALL.md) as a reference. The list and completion can have different access rules.
3. Check the effective context on the direct server. Gateways such as Bifrost can omit the window in a model listing.
4. Run `opencode --version`. Match the provider block below. Use the plain selector before trying variant suffixes.

## OpenCode configuration

The examples show two checked client formats. The minimum compatible version is unknown. Replace `MODEL_ID` in both places, set your endpoint and resolve credentials privately. These examples assume a **32,768** request window and reserve **8,192** for output.

### OpenCode 1.19.6

```json
{
  "model": "local/MODEL_ID",
  "provider": {
    "local": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "Local Vulkan",
      "options": {
        "baseURL": "http://127.0.0.1:8080/v1",
        "apiKey": "{env:LOCAL_API_KEY}"
      },
      "models": {
        "MODEL_ID": {
          "name": "Local coding",
          "limit": { "context": 32768, "output": 8192 }
        }
      }
    }
  }
}
```

### OpenCode 2.6.7

```json
{
  "model": "local/MODEL_ID",
  "providers": {
    "local": {
      "name": "Local Vulkan",
      "package": "@opencode/ai/providers/openai-compatible",
      "settings": {
        "baseURL": "http://127.0.0.1:8080/v1",
        "apiKey": "{env:LOCAL_API_KEY}"
      },
      "models": {
        "MODEL_ID": {
          "name": "Local coding",
          "capabilities": { "tools": true, "input": ["text"], "output": ["text"] },
          "limit": { "context": 32768, "output": 8192 }
        }
      }
    }
  }
}
```

Use credentials for the intended endpoint only. Check that the installed client resolves the environment reference privately. Keep secrets out of tracked files and diagnostic output. Declare tools only after checking the server template. Preserve the private provider's reasoning mapping if it returns `reasoning_content`.

Save one example in a separate private file. Select its absolute path for this session. Compare the effective provider and base URL with your intended route. Debug configuration can contain secrets.

```powershell
$env:OPENCODE_CONFIG = (Resolve-Path "$HOME\.config\opencode\local.jsonc").Path
opencode run -m "local/MODEL_ID" "Reply with exactly PONG"
```

For a configuration-only check, use `opencode debug config` on v1. On v2.6.7, `opencode debug config --standalone` uses a private OpenCode process. This avoids an occupied managed-service port. Do not terminate an existing service to inspect a profile. Never paste full debug output into a ticket.

A v1 client using a v2 provider block can fail before reaching the gateway. For `Invalid URL`, inspect the selected provider, endpoint path and environment expansion first.

## Match context across clients

| Setting | When the verified window is 1,048,576 |
| --- | --- |
| OpenCode `limit.context` and `limit.output` | `1048576` and `32768` |
| Codex `model_context_window` | `1048576` in the active profile |
| Codex provider `stream_idle_timeout_ms` | `3600000` permits one hour between stream events for long prefill |
| Claude Code `CLAUDE_CODE_MAX_CONTEXT_TOKENS` | `"1048576"` on a compatible Anthropic endpoint |

Check [slot sizing](MULTI-USER.md) first. A longer client idle timeout cannot extend a shorter gateway or proxy deadline. Keep streaming enabled for long prompts.

## Keep the project stable across agent jobs

Keep trusted policy and tool definitions in their original roles. Put the changing ticket, question or patch in the user turn after shared project context. A new thread can reuse an exact input prefix. It still needs its own answer and fresh tool results.

| Client | Keep stable | Check at the next job |
| --- | --- | --- |
| [Pi](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/src/core/system-prompt.ts) | Project directory, tools and system addendum. Pi inserts the addendum before project files. | A changing job ID in the addendum can invalidate the project prefix. Move only job data to the user turn. |
| [OpenBot with Pi](https://github.com/openbot-hub/openbot/blob/48b6f0ffb31427643ed99dec17e3c53e2abcc934/src/backend/pi-client.ts) | The adapter passes developer instructions through an appended system file. | Use a new thread for independent work. Send ticket details in the turn and let the adapter manage Pi. |
| [Hermes](https://github.com/NousResearch/hermes-agent/blob/v1.1.2/agent/system_prompt.py) | Keep the same project profile and let the client manage conversation timestamps. | Resume a session for a dependent follow-up. Use a separate session for independent questions. |
| [Claude Code](https://code.claude.com/docs/en/llm-gateway-protocol) | Version 2.1.181 and later keeps the attribution block stable within a conversation on a custom base URL. | Inspect changes before and after the gateway. Check whether a changing first block explains misses before changing client options. |

### Check a shared prefix with a real edit

Use two independent jobs in the same authorized project. Put stable project notes first and the changing filename, revision and question in the user turn. Keep the original system instructions, permissions and tool definitions intact. Two clients can send identical file text and still produce different token prefixes.

1. Change a return condition and a marker in the second snapshot. Give each job a separate writable workspace.
2. Require a read of the assigned path. Check that the next request contains the matching tool result before grading its answer.
3. Give the output format explicitly, for example `<TEST_LABEL> <lowercase_action>`. Ask the worker to replace both placeholders and omit the angle brackets. Check the entire response, including field order, against the current fixture.
4. Record fresh tokens, time to the first request, first visible output and time to a verified answer. Repeat with the changing line first. Count an incorrect answer as a failure even if the server reported a large cache hit.

For independent reads, compare one turn containing both calls with two separate turns. Check the call IDs, paths and results in each order. An extra read, an early final answer or an incomplete comparison disqualifies a speed claim. Keep unrelated users in separate sessions. A similar question alone never authorizes sharing cached answers.

### Check session routing separately from prompt reuse

Open two independent jobs, then make a follow-up in one of them. At the client and at the backend, record which session fields are present and whether they stayed the same. Keep their values private. Compare the number of overlapping requests, fresh input tokens and time to the first useful result.

| Check | What it tells you |
| --- | --- |
| Both jobs share an ID and the second waits | Check whether the server queues a busy session. Give independent jobs separate sessions. |
| The client sends an ID that the backend never receives | Check which gateway provider handles the route and whether it forwards that field. |
| The backend receives different IDs and processes fewer fresh tokens | Compare the rendered token prefixes. A shared opening can still be reusable within the same authorized project. |
| An edited file produces the old answer | Stop the comparison and verify the read path and the exact tool result. |

[Pi’s OpenAI-compatible client](https://github.com/earendil-works/pi/blob/main/packages/ai/README.md) supports several session header formats. [Bifrost’s OpenCode provider](https://github.com/maximhq/bifrost/blob/310ffd6e4a27231083399c5f206b5ef8265f95e4/core/providers/opencode/utils.go) resolves a session ID for its own upstream requests. Using the OpenCode app with a custom OpenAI-compatible route does not select that provider.

### Reuse a Pi worker without carrying the transcript

For tasks with the same owner, workspace and permissions, use one running job per worker. With [Pi RPC](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/rpc.md), start `pi --mode rpc --no-session` using the intended provider. Read newline-delimited JSON continuously and match command IDs.

1. Send a prompt. When the disposition is `started`, wait for `agent_settled`. An `agent_end` event can precede a retry or compaction. A `handled` prompt may start no run.
2. Verify the final answer and completed tool operations. For the next independent task, send [`new_session`](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/rpc-commands.md#new_session) without a parent. Require success and `cancelled` set to false.
3. Check `get_state` for a new session ID, zero messages, no pending requests and the expected provider. If a reset fails, retire the worker. Run a separate process and profile for each user. Resetting history leaves filesystem permissions unchanged.

Test two tasks that require different file reads. A cache hit is useful only if both tasks retrieve the right file. Check that the second request contains none of the first file's private contents.

Run `node scripts/pi/pi-jobs.test.mjs` from the repository root to check session resets offline. The [Pi RPC example](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/pi) uses one worker per permission scope. Test a file edit between jobs. Require the new value, the expected number of calls and the correct call IDs. A successful HTTP response can still contain a duplicate tool request.

To test a strict caller, put a unique ticket in each task file and ask the worker to read it. Require one line with exactly two words, the ticket and its status. Keep the expected pair in the test harness. Check each field, the exact line and any ticket that belongs to another worker separately. A correct status with an extra explanation still fails an exact parser.

### Count background calls during an edit

Keep automatic titles and other helpers enabled. Capture the time each request starts and ends. Compare peak outstanding API calls with the number of active server slots. A single coding job can submit several calls, and queued calls still add to the user's wait.

If you tune a title limit, hold the coding settings fixed. Check the resulting file bytes, run the project test and read the title. Compare total job time and generated tokens for each client count. A faster title can coincide with a slower edit.

## Reuse a stable Codex setup

For independent tasks under one user and permission set, keep the working directory, project instructions, tool definitions and [Codex home](https://developers.openai.com/codex/config-advanced/) stable. A new temporary path embedded near the start of the prompt can invalidate everything after it. Keep each user's credentials and history separate.

1. Start two fresh threads in a disposable project. Give each a different file and a different value to find. Keep task-specific text after shared instructions.
2. Require a real read in each thread. For the [app server](https://developers.openai.com/codex/app-server/), match both the thread and turn IDs and check the final `turn/completed` status.
3. Compare cached input tokens, time to the first useful tool call and elapsed time to the correct answer. Reverse the order and repeat. A fresh thread can reuse an exact prefix without inheriting a previous answer.

If the provider adds a changing field early, compare the position of the first difference locally. Keep prompts, paths and tool arguments out of public traces. Never combine unrelated users' profiles to improve cache hit rates.

## Verify an actual coding turn

Create a disposable file containing a unique constant. Let the agent read it, explain the value and propose one boundary test. Ask a follow-up without repeating the constant. Check the tool name, file path, returned content and final answer. Repeat in another folder with a different constant. Compare [cache reuse](CACHE.md) and watch for answers crossing sessions.
