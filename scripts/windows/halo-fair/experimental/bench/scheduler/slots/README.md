# Which idle slot can restore the work?

Choose a slot using the exact token prefix and the checkpoints available **before the split**. An early checkpoint can save more work than a longer match. Measure the next request to the displaced slot as well.

These two CPU replays extract code from [the pinned upstream revision](https://github.com/ggml-org/llama.cpp/tree/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c/tools/server). No server, weights, Vulkan or prompt data are needed. See the [comparison chart](https://strix.lazarev.cloud/RESULTS.html#picking-an-idle-slot).

## Reproduce

From a fresh copy of `scripts/windows/halo-fair`, run `build.cmd gather prepare` once to fetch the pinned tree. Use a Visual Studio x64 developer command prompt with Python 3.10 or newer. Start with empty output paths. These commands read the original committed files even when the working tree contains patches.

```bat
mkdir slot-raw\tools\server
git -C src show HEAD:tools/server/server-slot-sched.cpp > slot-raw\tools\server\server-slot-sched.cpp
git -C src show HEAD:tools/server/server-context.cpp > slot-raw\tools\server\server-context.cpp
set "SLOTS=experimental\bench\scheduler\slots"
python -IB %SLOTS%\replay.py generate slot-raw .
cl /nologo /std:c++17 /EHsc /O2 /W3 /utf-8 /D_CRT_SECURE_NO_WARNINGS probe.cpp
set "LLAMA_HALO_REUSE_IDLE="
probe.exe 0 > off.csv
python -IB %SLOTS%\replay.py check off.csv 0
set "LLAMA_HALO_REUSE_IDLE=1"
probe.exe 1 > on.csv
set "LLAMA_HALO_REUSE_IDLE="
python -IB %SLOTS%\replay.py check on.csv 1
python -IB %SLOTS%\tail.py slot-raw tail.cpp
cl /nologo /std:c++17 /EHsc /O2 /W4 /WX /utf-8 tail.cpp
tail.exe > tail.csv
python -IB %SLOTS%\tail.py tail.csv
```

Run one command at a time and stop on any error. Keep assertions enabled. The two generated C++ fixtures and CSV outputs are local to the build folder. The selector generator also writes a candidate `server-slot-sched.cpp` beside the fixture so you can inspect the change. It leaves `src` alone. Existing release binaries ignore the new variable.

## Compare slots

The harness uses the original selection, free-slot and reuse functions. It supplies synthetic state summaries for plain text at consecutive positions. Each prompt asks for 65,536 input positions. Ten states per idle slot include an empty restore range, a complete append, early and late checkpoints, ties, and an ineligible short match. Permuting them gives 100, 1,000 and 10,000 choices. The candidate keeps the original similarity cutoff and uses raw prefix length to break restoration ties. The ordinary choice stands unless a better checkpoint can rescue a complete miss or save more additional positions than the suffix it displaces.

Only the exact string `1` enables the experiment, read once per process. It requires exact rollback, a cached completion or infill task, no requested slot, no parent or child, no shared-token override, no chunk shifting, no media and no adapter changes. Every slot must be idle. The separate host prompt cache must be absent. Stateless requests are excluded. A separate set of controls checks paused or occupied slots, disabled selection, slot wrapping, prompt-store decisions and input ending exactly at the match.

In [on.csv](on.csv), `initial` is the sum of remaining positions with ordinary selection. Subtract `total` to get the candidate total. Divide by `cases` to compare means. Of the improved cases, `tied` counts equal-length prefix matches. The final column, `maximum`, counts the total that could be saved if only this turn mattered. It comes from an independent calculation that checks every selection. It makes no estimate of time per position.

A two-turn check catches a cost that the single-turn chart misses. The first input matches two slots on 45,056 positions. Choosing B restores 44,032 instead of 43,776. The next input extends B's original 49,152 positions. If the first request replaced B, only 44,032 remain reusable. The loss across both turns is 4,864 positions. The guarded trial sticks with A here.

## Move a checkpoint

The second fixture extracts batch boundaries and pruning rules. It tries one extra save before the normal end checkpoints when capacity allows. It never splits a batch for the extra save. Across 2,322 synthetic returns per capacity, it helped 0 with three entries, 246 with four and 618 with eight.

In a follow-up test with four entries, the new save at 56,320 displaces one at 32,768 after another turn. Returning to position 40,000 then loses the whole 32,768-position checkpoint. That is why the extra save is confined to the fixture.

## Cancel a donor while another worker is waiting

A worker can hold a useful prefix from its previous job while it waits for a new one. A third worker may need the old prefix. In that case, the third worker must take its copy before the middle worker replaces it. If the first worker disappears, the others should resume from their own state or a still-valid copy.

Use a prepared serving checkout with [the prefix patch](../../../03-prefix.patch). From the build folder in the same developer command prompt, use these fresh paths.

```bat
python -IB %SLOTS%\waiting.py src waiting.cpp
cl /nologo /std:c++17 /EHsc /O2 /W4 /WX /utf-8 waiting.cpp
waiting.exe > waiting.log
python -IB %SLOTS%\waiting.py waiting.log
```

The generator checks the source of `start_waiting_slots` and inserts that exact loop into a four-slot CPU fixture. It tests all 24 slot orders with two task-ID orders and 19 scenarios, including a cancelled worker, a reused slot, an adapter change, a lost prefix and a delayed copy. The fourth worker is independent. The fixture expects 912 passes. It simulates prefix storage with short strings. Test real cache transfer and cancellation separately before deployment.

## Before using either result

Generate and test the source in this isolated replay first. A production server must also handle active donors that change while a sibling waits. See [the separate prefix patch](../../../03-prefix.patch) and test cancellation before allowing simultaneous callers. Check for a real rewind requirement. A live state that can be trimmed directly may need no checkpoint. Keep the prompt store, adapters, context limit, worker count and cache policy fixed. Test on a single authorized workspace. Compare the actual restore point, freshly processed tokens, first output, task correctness and both branches after they diverge. Include mixed arrivals and memory pressure. A shorter replay in the fixture does not prove a faster service.
