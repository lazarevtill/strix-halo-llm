---
layout: guide
order: 5
section: Serve
platform: Shared method
title: "Reuse the prompt cache across coding turns"
description: "Keep file prefixes stable across edits, check token reuse and distinguish KV memory from host snapshots."
keywords: "align_edits edited snapshots exact prefix order split_four four snapshots pairings advance_snapshot align_pair group_related file ordering repeated edits repository history cache_prompt prefix hit miss cached_tokens cache_n checkpoints --cache-ram --no-cache-idle-slots q5_1 q8_0 q4_1 -ctk -ctv KV cache quantization --cache-disk --checkpoint-min-step -sps f_keep LCP prefix sharing donor cross-agent similar prompts shared files split_snapshots TurboQuant Hadamard FP8"
---

# Reuse the prompt cache across coding turns

Start with a follow-up that uses a tool result. If it stalls before the first token, check how much of the prompt the server had to read again. If the server runs out of memory, [size the KV payload](#size-the-kv-payload-from-the-startup-log) before changing precision.

## Run a three-turn comparison

1. Create a disposable `sample.py` containing `def add_one(n): return n + 1`. Give the client a fixed system instruction and one read-only tool restricted to that file. Ask it to read `sample.py` exactly once and report the function name. Keep the file contents out of the request. Check the tool name and path. A direct answer, duplicate read or different path fails the tool test. Save the input size, newly processed tokens and time to first output.
2. Repeat the same initial request on the same worker. If supported, use `cache_prompt: true` for both requests. Validate the second call independently. Compare the server's `timings.cache_n` or the gateway's `usage.prompt_tokens_details.cached_tokens`. Record missing fields as unknown.
3. Continue the second request. Append its original assistant tool call, then the file contents in the tool result with the **same call ID**. Ask what `add_one(7)` returns without reading again. Keep the tool schema. Require the name `add_one`, the result `8` and no additional read. Record new tokens and elapsed time.

For a control, repeat the sequence with a changing timestamp near the start of the prompt. Restore the stable version and repeat. A drop followed by recovery points to an unstable prefix.

Read [how a short request can displace a long idle history](BUILD.md#when-the-scheduler-preserves-a-long-history) and [why a shared prefix could stall](RESULTS.md#why-a-shared-prefix-could-stall). The scheduler patch changes slot selection and handoff. It adds no persistent storage.

For performance measurements, collect [telemetry](GPU-MONITORING.md) for all phases. A first request can already hit a warm prefix. Record cache state instead of assuming it.

## Preserve the prefix

| Symptom | Change | Check |
| --- | --- | --- |
| Every request reprocesses the repository | Put stable instructions and tool definitions first. Append volatile context last. | Compare serialized prefixes privately |
| Follow-ups miss only through the gateway | Keep the same worker and inspect whether the gateway forwards extra fields | Compare direct and gateway usage counters |
| Reuse drops after a tool call | Preserve tool order, IDs and message roles. Keep formatting deterministic. | Check which turn first diverges |
| Reuse disappears after competing work | Test two sessions with distinct markers and no slot pinning | Check evictions, routing and checkpoint restoration |

For Bifrost installations that require explicit passthrough, the tested provider used the header `x-bf-passthrough-extra-params: true`. Confirm gateway policy first. In OpenCode v1, model options carry extra settings. In v2, the model body carries them. Only forward fields supported by the intended route.

## Keep the tool schema on a final reply

When an application has all required results, it can ask for a final answer with the original tool list and `tool_choice="none"`. Removing the definitions can change the beginning of the rendered prompt, which makes the rest of the conversation expensive to replay. The choice field can also change the template. Check actual token reuse on your route.

```python
# messages already contains the assistant's original tool call.
messages.append({"role": "tool", "tool_call_id": call.id, "content": result_text})
reply = client.chat.completions.create(
    model=route, messages=messages, tools=tools, tool_choice="none"
)
```

Send one result per call ID in the original sequence. Use the same schema and tool order. Only use this setting for a step that must return text. Keep tool selection available if the agent could still need a file, test or follow-up action. Reject any unexpected call without executing it. The [API guide](https://developers.openai.com/api/docs/guides/function-calling/) explains the choice modes.

[Compare final replies](BENCHMARKS.md#compare-final-replies) with and without the definitions. Check tool results and answer accuracy before considering a latency improvement.

## Share unchanged files across different agent tasks

Choose the layout that matches what you know at dispatch time. Run these examples from the repository root.

| Available inputs | Helper | What it keeps together |
| --- | --- | --- |
| Several workers with overlapping files | [`group_related=True`](#group-related-workers-in-one-project) | Identical records within each subgroup |
| Exactly two versions known in advance | [`align_pair=True`](#put-the-later-edit-first) | The longest matching start of the changed records |
| Three or four edited versions | [`align_edits=True`](#order-edited-files-for-three-or-four-workers) | Identical files and shared text inside changed records |
| Four versions, pairing baseline | [`split_four`](#pair-four-related-revisions) | A longer shared start within edited files when possible |
| One new revision at a time | [`advance_snapshot`](#carry-file-order-across-edits) | Unchanged files in their previous relative order |

Two workers can review different versions of a project. For example, a test writer and a reviewer can share six headers while each sees a different `limits.h`. If that header comes first, the first changed token can end reuse for the rest of the prompt.

The [snapshot helper](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/shared_context.py) separates identical files from the rest. It sorts only an unordered file mapping and emits one JSON pair per line. Use it in a dispatcher that already holds the authorized snapshots.

```python
from scripts.shared_context import split_snapshots

shared, tails = split_snapshots([
    {"limits.h": "const int cap = 8;", "api.h": "void run();"},
    {"api.h": "void run();", "limits.h": "const int cap = 12;"},
])
tasks = ["Test the cap.", "Review the new cap."]
prompts = [shared + tail + task for tail, task in zip(tails, tasks)]
```

Each request still contains the complete files for its worker. A removed file stays absent, and each changed file appears once with its current content. Unchanged files form a common prefix even when their input order differs. This helps only if enough earlier tokens, the template and the underlying worker match. A recurrent cache may also need a checkpoint before the split.

- Use a single authorized project and trust boundary. Never give a worker files outside its own permissions.
- Keep system instructions and compatible tool schemas stable. Preserve ordered chat history, tool IDs and tool results. Never reorder a transcript to force a hit.
- Put the role-specific question after the files when the task allows it. Send the full prompt on each request. The runtime determines which exact tokens it can reuse.
- Test two and four overlapping requests. Move one changed file from the front to the middle and then to the end. Compare fresh tokens, elapsed time, copy events and exact answers against an uncached run. A response containing another worker's value fails the check.

The helper runs locally with Python 3 and has no network or storage dependencies. Run `python scripts/test_shared_context.py` from the repository root. It does not alter client applications or enable persistent prompt caching.

### Group related workers in one project

Use `group_related=True` when different groups of workers share different files. Suppose the first and third share one version of a library, and the second and fourth share another. Start each pair with its version of the library, then append the worker's own edits. Only do this for an **unordered set of files** inside one authorization boundary.

```python
from scripts.shared_context import split_snapshots

files = [
    {"a.h": str(i), "lib.h": str(i % 2) * 8192}
    for i in range(4)
]
common, tails = split_snapshots(files, group_related=True)
assert common == ""
assert len(set(tails)) == 4
```

With up to four workers, the helper checks every way to group them. Each group starts with its identical filename and content pairs. Every split saves another copy of those shared records. The helper picks the grouping with the fewest distinct UTF-8 bytes across complete record prefixes. A tie with filename order keeps that order.

For larger batches it tries the most widely shared records first and keeps that order only if it saves bytes. Omit `group_related` for filename order within the common prefix and each worker’s remaining files.

Every worker still receives its full current snapshot. A shared prefix can avoid repeated processing on a compatible server. It cannot reduce upload size. Similar wording alone is insufficient. Preserve the order of tool calls, chat history, ranked evidence and anything else where sequence carries meaning.

See [the four-worker comparison](RESULTS.md#four-workers-with-different-files), including the case where a small shared note breaks a longer prefix. For background, compare [how vLLM links cache blocks](https://docs.vllm.ai/en/latest/design/prefix_caching/) with [SGLang's prefix-aware scheduling](https://arxiv.org/html/2312.07104v2). These are separate implementations. Check token counts and actual cache hits on your own server.

### Put the later edit first

Use `align_pair=True` to put the two most closely matching records right after the identical files. The helper compares the start of each record. Even if every file changed, the versions can share a long initial sequence. This requires both snapshots in advance and assumes that file order carries no meaning.

```python
from scripts.shared_context import split_snapshots

before = {"a.h": "limit = 3", "z.h": "unchanged line\n" * 100 + "id = 1"}
after = {"a.h": "limit = 5", "z.h": "unchanged line\n" * 100 + "id = 2"}
common, tails = split_snapshots([before, after], align_pair=True)
first, second = [common + tail for tail in tails]
assert first.startswith('["z.h"') and second.startswith('["z.h"')
```

Send each worker only its own complete snapshot. Keep the system instructions and tools stable, and append the individual question after the files. Use a separate scope for each owner and permission set.

The helper keeps identical files first. It then picks the pair of remaining JSON records with the longest common start. Matching stops at the first different character. The original order wins if it ties for best. This option accepts exactly two snapshots and leaves both file contents intact.

An existing cached message keeps its original order. To measure a new layout, run the original task, its revision and the original again. Include the first request in the cost. Check the changed values, the tool arguments, time to first useful output and fresh input tokens for all three requests. [Compare the byte counts](RESULTS.md#two-versions-of-an-edited-file) before measuring on your server.

### Order edited files for three or four workers

Put the common source before the ticket ID, scratch path and individual question. A single different token at the top can force each worker to process the same code again. Keep instructions, tool permissions and tool definitions intact.

Use `align_edits=True` for two to four complete, unordered file sets from **one authorized project and user**. The Pi dispatcher uses this rule for three and four jobs. It handles two jobs in Node.js.

```python
import json
from scripts.shared_context import split_snapshots

body = "def retry():\n    return "
files = [
    {"a.txt": "ok", "task.py": body + "3"},
    {"a.txt": "ok"},
    {"task.py": body + "5"},
]
common, tails = split_snapshots(files, align_edits=True)
for snapshot, tail in zip(files, tails, strict=True):
    rows = (common + tail).split("\n")[:-1]
    assert dict(map(json.loads, rows)) == snapshot
assert tails[0].startswith('["task.py"')
```

Here the two versions of `task.py` share more text than the entire `a.txt` record. Starting with the changed file lets workers one and three share that text. Worker two receives only its own file.

The planner counts each distinct text prefix once, in UTF-8 bytes through the last complete character. It keeps whole files intact. Use the original order when it carries meaning. Never pool different users' files or substitute an answer from a similar prompt.

[See the three- and four-worker replay](RESULTS.md#ordering-edited-files-across-workers). To check the effect on a running server, reverse the order of the two layouts. For each layout send a parent task, the siblings together and a follow-up to the parent. Count newly processed prompt tokens and time to the last correct tool call. Check the parent again after the workers finish.

### Pair four related revisions

To reproduce the previous four-worker baseline, use `split_four`. It tries the three possible pairings. For new work, [order the edits together](#order-edited-files-for-three-or-four-workers).

```python
from scripts.four_snapshots import split_four

files = [
    {"a.py": f"task = {i}", "lib.py": "# shared code\n" * 100 + f"version = {i}"}
    for i in range(4)
]
common, tails = split_four(files)
prompts = [common + tail + f"\nReview task {i}." for i, tail in enumerate(tails)]
assert len(prompts) == 4 and all(f"version = {i}" in p for i, p in enumerate(prompts))
```

Send each prompt to its original worker. The helper keeps whole-file grouping unless a pairing strictly reduces distinct prefix bytes. It can reorder files but never substitutes a previous edit or reuses an answer. It keeps no state between calls.

For Pi, [plan two to four independent jobs](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/pi/SNAPSHOTS.md) before calling the workers. Two jobs run the file planner directly in Node.js. Three or four use an isolated Python helper. The dispatcher verifies that each file still belongs to its original job. It leaves tools, transcripts and follow-up requests to Pi. For a structured reply, [give the exact field order](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/pi/SNAPSHOTS.md#reject-incomplete-work) and check each answer against the right revision.

The extra comparisons cost CPU time. Across [204 groups of four revisions](RESULTS.md#pairing-four-consecutive-revisions), 143 tied. Avoid delaying an independent request to wait for a fourth job. Measure first-token time and verify the answer against the current edit.

### Carry file order across edits

Use `advance_snapshot` to keep unchanged files in their previous order across coding turns. For an unordered file set, moving edited files to the end can preserve a longer prefix. New names follow in sorted order. Each request still carries the complete current snapshot.

```python
from scripts.shared_context import advance_snapshot

state = {}
state, first = advance_snapshot(state, {"a.py": "n = 1", "lib.py": "return_value = 7"})
state, second = advance_snapshot(state, {"a.py": "n = 2", "lib.py": "return_value = 7"})
state, third = advance_snapshot(state, {"a.py": "n = 3", "lib.py": "return_value = 7"})
assert second.split("\n")[0] == third.split("\n")[0]
assert "n = 2" not in third
```

Use one in-memory state per authorized workspace and reset it on any access change. It contains the current file contents. Pass the returned block after a stable system message and tools, before turn-specific instructions. Leave ordered chat, patch sequences and tool results intact. Keep retrieved text separate from trusted instructions.

The first edit can shorten a useful prefix. Repeated edits to the same few files are a better fit. [Compare both histories and the regressions](RESULTS.md#file-order-across-edits). Test cached tokens, response time and correctness on your own requests before adopting it.

### Keep new files after the stable source

If a worker keeps the same target and reads more references on each turn, start with the target. Pass the **entire current set** to `advance_snapshot` each time. It appends new names even if they sort before files already sent.

```python
from scripts.shared_context import advance_snapshot

files = {"worker.py": "def run(): return 1"}
state, first = advance_snapshot({}, files)
state, second = advance_snapshot(state, {**files, "api.py": "VERSION = 3"})
assert second.startswith(first)
```

Put the new question after the file block. To ask for an exact edit, quote the current line again beside the question if helpful. Include that extra text in the cost. Test retrieval separately by removing the quote.

Why order matters here is visible in the [server's checkpoint rules](https://github.com/ggml-org/llama.cpp/blob/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c/tools/server/server-context.cpp#L4872-L4956). On a path that needs a checkpoint to rewind, a large target repeated **after** a growing list can move the first change before both end checkpoints. An unchanged prefix can still require a long replay. Compare the restored position and new token count on the next turn. Check the edit itself too.

### Check what the server actually sees

For a local llama.cpp server with the template endpoints enabled, send a synthetic chat body to `POST /apply-template`. Pass its `prompt` string to `POST /tokenize` as `content`, with `parse_special` true and `add_special` false. Compare the returned token IDs from the beginning and stop at the first difference. Keep all prompts and token IDs private.

Try the same request twice, a different final question, a changed file, a tool permutation and a changed reasoning setting. Change one variable per pair. On the tested template, moving the edited file later preserved most of the prefix. Reordering tools or changing the reasoning setting caused much earlier divergence. A gateway or different client can render another sequence, so check the actual request on that path too.

That shared token count is an upper bound. A reusable checkpoint, compatible slot and matching runtime state are also required. Check the server's fresh-token count and any prefix-copy events before reporting reuse. If the tool result or role is truncated, recover the turn before appending it to a shared history.

## Measure reuse without hiding misses

For each completed request, record the formatted prompt length, newly evaluated tokens, time to first token and a correctness check. Pair server events by slot **and task**. A slot can serve several tasks. Count a repeated `cached n_tokens` line only once per prompt. Keep cancellations and missing counters separate.

- **Token reuse** = `1 − sum(newly evaluated tokens) / sum(prompt tokens)`. A few very long warm sessions can dominate this number.
- **Typical request** = median of `1 − newly evaluated tokens / prompt tokens` for nonempty prompts. Also count full replays by prompt length. Check that the two counters use the same token accounting before dividing.
- **User impact** = compare first-token latency, longest stream pause and total completion time for warm, cold and interrupted turns. [Decode TPS](BENCHMARKS.md#calculate-tps) alone misses most of the cost of rereading a repository.

A slot selected by longest common prefix (LCP) can still process the entire prompt. Check for `restored context checkpoint` or `forcing full prompt re-processing` before calling it a hit.

If two idle slots match the same text, compare the checkpoints **in both slots** before blaming expiry. The winner can have only checkpoints after the split. A sibling can still hold one just before it. For a clean test, record the matched length, restored position, slot, new tokens and first-token delay. Then ask each worker to resume its own branch. [See the slot comparison and a two-turn loss](RESULTS.md#picking-an-idle-slot).

For concurrent workers, record three intervals separately. All requests can be open while only one slot reads the shared input. For each worker record the send time, the first and last nonempty output event, the first and last tool-argument fragment and completion. For each interval, overlap across **all** workers is `max(0, earliest_end − latest_start)`. If a worker has fewer than two events, report the stream overlap as unknown. HTTP headers, heartbeats and empty role deltas do not count as output. Gateway buffering can bunch events together. Use server-side token timings to measure decode speed.

## Size the KV payload from the startup log

Read all `llama_kv_cache: size =` lines for one startup. Add the K and V MiB from each distinct pool, including any key-only index. Each line's total already includes K and V. Count the positions once when the pools cover the same tokens. Keep recurrent state, checkpoints, weights, compute buffers and host snapshots separate. On an APU they all compete for physical RAM.

For pools that grow with the full context, divide their combined bytes by allocated positions. Multiply by the [target position count](MULTI-USER.md) and divide by `1,073,741,824` for GiB. Size bounded sliding windows separately. Check the next startup log for padding and changes in layout.

| Cache type | Bytes per 32 values | Relative to F16 |
| --- | ---: | ---: |
| `f16`, `bf16` | 64 | 100% |
| `q8_0` | 34 | 53.125% |
| `f8_e4m3` | 32 | 50% |
| `q5_1` | 24 | 37.5% |
| `q5_0` | 22 | 34.375% |
| `q4_1` | 20 | 31.25% |
| `q4_0` | 18 | 28.125% |

For a fixed layout with aligned rows, scale K and V separately by `new block bytes / old block bytes`. For example, if V alone occupies 12 GiB in `q5_1`, switching V to `q4_1` gives `12 × 20 / 24 = 10 GiB`. K stays unchanged. A smaller allocation does not predict a higher token rate.

Start with a higher-precision control at a length that fits. Hold `-ctk` fixed and change only `-ctv`. Check that Flash Attention stays on and that the backend accepts both types. Some layouts also use `-ctk` for [index keys](https://github.com/ggml-org/llama.cpp/blob/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c/src/llama-kv-cache-msa.cpp). Test changes to K separately. Compare retrieval near the beginning, middle and end, exact tool arguments and follow-up answers. Discard a faster setting if those regress.

See the [block definitions](https://github.com/ggml-org/llama.cpp/blob/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c/ggml/src/ggml-common.h) and [KV allocation and rotation](https://github.com/ggml-org/llama.cpp/blob/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c/src/llama-kv-cache.cpp). Eligible quantized heads can already use Hadamard rotation. Check `n_rot_k` and `n_rot_v` before changing environment variables.

## Keep two or four coding sessions warm

The following details apply to the [Halo Fair build](BUILD.md) at its pinned [server revision](https://github.com/ggml-org/llama.cpp/blob/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c/tools/server/server-context.cpp). Check the startup log on other versions.

| What happened | What to check next |
| --- | --- |
| A short job displaced a long session | Compare `f_sim_best` with `f_keep`. The first divides the prefix by the new prompt length. The second divides it by the old length. A short prompt can score highly and discard most of the old history. |
| The server chose the least recently used slot | `-sps 0.10` requires a common prefix **above** 10% of the new prompt for similarity selection. Zero disables this selection. Lower the threshold only if the logs show a useful prefix just below it. |
| Similarity is high but processing starts at zero | Some recurrent states must roll back to a compatible checkpoint. Compare the first changed position with the oldest usable checkpoint. Extra checkpoints help only if a suitable one was created and then discarded. |
| Two agents read the same files at once | Check for `prompt sharing between slots is enabled` and a subsequent `copying the first` event. The [scheduler](https://github.com/ggml-org/llama.cpp/blob/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c/tools/server/server-slot-sched.cpp) requires a compatible busy slot with at least [256 extra shareable tokens](https://github.com/ggml-org/llama.cpp/blob/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c/tools/server/server-slot-sched.h) beyond the receiver's own prefix. |
| A request waits for a donor | Match each wait to a copy, fallback or cancellation. Test staggered arrivals and diverging follow-ups under a deadline. Track [upstream issue 36108](https://github.com/ggml-org/llama.cpp/issues/36108) and the [proposed fix](https://github.com/ggml-org/llama.cpp/pull/36160). |

Test the same two independent sessions twice. First alternate turns. Then overlap them with a long identical prefix and different final instructions. Repeat with four sessions, add an unrelated short job, then resume the first session. Use separate private markers to check isolation. A copy between slots, a warm follow-up in one slot and a saved prompt restored from RAM are three different events.

After a side branch, compare the first changed token with the newest compatible checkpoint **at or before** that position. Repeat a short detour and a long one. Check the number of older entries that survive each. The [retention replay](RESULTS.md#returning-from-a-side-branch) shows why a different eviction rule can help long reviews and hurt short ones. The separate refresh patch only addresses replacement of a position already in a full list.

## Diagnose a cache-reuse flag that appears to do nothing

Ordinary prefix reuse and `--cache-reuse N` exercise different paths. The flag sets a minimum chunk length for attempting KV shifting. It depends on prompt caching and support for shifting in the active context.

In this build, loading a multimodal projector disables chunk shifting even for a text request. Where shifting works, enabling `--cache-reuse` or `--context-shift` disables sharing from a busy slot. A bounded sliding window can also prevent sharing. Compare the startup messages before interpreting a timing change.

First repeat an identical prompt. Then insert a small edit before a large unchanged block and repeat with the same worker. Compare the number of newly evaluated tokens with the flag absent and with a threshold smaller than that unchanged block. Inspect the server log for an unsupported shift or a disabled cache. A hit on the identical prompt alone cannot show that chunk shifting worked.

If the backend cannot shift this state, restore the control. Keep stable prefixes and append changes as later turns. See the [upstream cache options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md).

## Choose what to keep in memory

| Goal | Control | Trade-off |
| --- | --- | --- |
| Keep the current sessions resident | `--cache-ram 0 --no-cache-idle-slots` | Removes the secondary prompt store. Prefixes and checkpoints can still work in resident slots. A displaced history may need a full replay. |
| Resume after an edit | `--ctx-checkpoints` and `--checkpoint-min-step` | Count is per slot. Spacing does not force a save every N tokens. User boundaries and the prompt tail matter. Multiply logged checkpoint size by count and slots for a rough unshared budget. |
| Resume after other sessions take over | Try bounded `--cache-ram N` in MiB with `--no-cache-idle-slots` first | The whole saved state including checkpoints must fit. Look for `exceeds cache size limit`. A tiny budget can skip the long sessions that matter most. |
| Reclaim idle cells in unified KV | `--cache-idle-slots` with a RAM prompt store | Saving and clearing idle slots trades resident hits for copies and restores. Measure the next turn. |
| Keep evicted snapshots on disk | Experimental `--cache-disk` with RAM caching and a disk limit | Only entries admitted to the host cache can spill. Treat saved state as sensitive and use private storage. Measure write stalls and restore time. |
| Handle a full shared pool | `--kv-unified-preempt` | An eligible request can be paused and recomputed. Check stream gaps. Budget independent full windows if they must fit together. |

Lowering `-ub` can reduce scratch memory while the KV payload stays the same. `--no-kv-offload` changes placement and can change compute costs. `--kv-offload-dir` targets supported sparse layers on Linux and macOS. It cannot extend a Windows KV pool.

### Check the build before copying a tuning recipe

- [Upstream change 35898](https://github.com/ggml-org/llama.cpp/pull/35898) saves an outgoing conversation when histories share a long prefix and then diverge. It needs the host prompt store.
- [Vulkan FP8 index support](https://github.com/ggml-org/llama.cpp/pull/35945) expands format support. FP8 still takes more bytes per value than `q5_1`. Verify the index path separately from ordinary attention.
- [Full sliding-window state restoration](https://github.com/ggml-org/llama.cpp/pull/34469) concerns `--swa-full` and saved slots. Enabling a full window can cost memory. [Disk-backed expert weights](https://github.com/ggml-org/llama.cpp/pull/33248) address a different allocation.
- TurboQuant formats from forks require compatible kernels. Verify the [accepted cache types](https://github.com/ggml-org/llama.cpp/blob/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c/common/arg.cpp) and run correctness checks before comparing speed.

Keep the client's history even on a warm server. A cached token still occupies part of the request window. See [client setup](CLIENTS.md), [concurrent testing](SCHEDULING.md) and [upstream server options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md).
