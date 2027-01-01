# Which checkpoint survives a side branch?

A coding assistant asks a reviewer to follow a side branch. The next request returns to the original conversation. How far back can the server restart from a checkpoint?

**Keep the current policy as the comparison point.** The two changes that spread checkpoints out produced worse cases as well as wins. The much smaller [refresh patch](replace-first.patch) fixes a different problem. It preserves an unrelated entry when an existing position is refreshed in a full list.

## Reproduce the test

Python 3.10 or later checks all 1,728 archived cases without building anything.

```powershell
python -IB replay.py
```

To regenerate them, start in a clean `scripts/windows/halo-fair` directory using the [build prerequisites](https://strix.lazarev.cloud/BUILD.html). Use an x64 Native Tools command prompt with Python on PATH. Choose new output names if the files already exist.

```bat
call build.cmd serve prepare
set "TEST=experimental\bench\scheduler\checkpoints"
python -IB "%TEST%\replay.py" src rewind.cpp
cl /nologo /std:c++17 /EHsc /O2 /W4 /WX /utf-8 rewind.cpp
rewind.exe > rewind.csv
python -IB "%TEST%\replay.py" rewind.csv
git -C src apply --check ../experimental/bench/scheduler/checkpoints/replace-first.patch
```

Check each exit status before continuing. The generator pins the retention block from [server-context.cpp](https://github.com/ggml-org/llama.cpp/blob/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c/tools/server/server-context.cpp), the C++ fixture and the normalized CSV. The server build and startup commands stay unchanged. Test any patch in a separate checkout with your own request sequences before serving it.

## Understand the columns

Each row in [branches.csv](branches.csv) supplies **positions** for a single list of checkpoints. The fixture skips inference, tokenization, allocation, state copying, checkpoint suitability and slot assignment. The requested positions are synthetic. A real server can decline a checkpoint or refuse to restore it.

- The main history starts at `initial` and grows by `step` positions per turn for `turns` turns. The next `depth` turns add `branch` positions in equal steps. Each turn has a distinct task ID.
- Every turn offers checkpoints 260 and 4 positions before its end. With `user=1`, it also offers position 256 on the first turn and the previous turn's end thereafter. This models a user boundary. With `user=0` there is no extra boundary. The spacing parameter is 8,192.
- The return point is `initial + turns × step`. Find the newest retained position at or before that point, or use zero if none remains. Each policy column reports the gap from that position to the return point. **Smaller is better.** Zero means an exact hit. A gap equal to the entire return point means no hit.
- `stock` extracts the actual retention loop. `forward` uses the traversal proposed in [#36375](https://github.com/ggml-org/llama.cpp/pull/36375) and [#36415](https://github.com/ggml-org/llama.cpp/pull/36415). `replace` moves the duplicate check ahead of capacity eviction. `spread` skips spacing-based pruning and, at capacity, keeps the latest existing checkpoint when possible. Among earlier entries it drops the one with the smallest product of its two neighboring gaps. The preceding boundary for the first entry is zero. The first minimum wins a tie.

The product equals the total extra gap from losing an entry over all integer return points up to the next entry. Real return points cluster around tasks. At a four-entry limit, the worst regression for `spread` was an extra 122,880 positions after a short 2,048-position branch. The full grid includes it.

## Refreshing an existing position

The branch grid has no duplicate positions. A separate C++ assertion fills capacities 1 through 32 and refreshes the latest position ten times at each capacity. With four entries at 64, 128, 192 and 256, refreshing 256 drops 64 in the original loop. Removing the superseded 256 before checking capacity keeps all four positions and records the new task ID. This changes neither checkpoint creation nor permission to reuse a prefix. The test does not estimate how often that pattern occurs on a live server.
