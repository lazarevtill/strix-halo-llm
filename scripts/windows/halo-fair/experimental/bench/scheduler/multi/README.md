# Let decoders advance during two long prefills

Use this optional patch when at least two long prompts are still loading and another request is generating tokens. The [base scheduler](../README.md) already handles a single long prompt. The optional policy lets compatible decoders take a bounded number of extra turns between prompt batches. Longer pauses between prompt batches can delay every long request.

## Apply and verify

From a fresh copy of `scripts/windows/halo-fair`, use the [Windows build prerequisites](https://strix.lazarev.cloud/BUILD.html). Preparing the source fetches the pinned upstream revision. Python 3.10 or newer and a C++17 compiler run the scheduler test without weights or GPU access.

```powershell
.\build.cmd multi prepare
if ($LASTEXITCODE) { throw 'Could not verify the nine-patch source' }
.\build.cmd multi
if ($LASTEXITCODE) { throw 'Build or scheduler checks failed' }
```

The target verifies source tree `95410dafbdc026f8f97eb388a56e08ab583d867b` for upstream build 13733. It includes the eight serving patches and [the extra scheduling change](multi-prefill.patch). Expect 823 scheduler checks and a server in `build\bin`. Use a separate folder for `build.cmd serve`. Both targets reject a checkout prepared for the other.

To check just the scheduler from a Developer PowerShell after preparation, use the commands below. The generator verifies the original control in memory and accepts an existing output only when it is identical.

```powershell
python -B experimental/bench/scheduler/multi/check.py src multi-check.cpp
if ($LASTEXITCODE) { throw 'Source verification failed' }
cl /nologo /std:c++17 /EHsc /O2 /utf-8 multi-check.cpp /Femulti-check.exe
if ($LASTEXITCODE) { throw 'CPU test compilation failed' }
.\multi-check.exe
if ($LASTEXITCODE) { throw 'Scheduler checks failed' }
```

## Choose a control

`LLAMA_HALO_MULTI_STEPS` defaults to zero. Leave it unset or set it to `0` to keep existing scheduling. Values from `1` to `8` must fit within `LLAMA_HALO_DECODE_STEPS`. For an isolated comparison, hold the [base settings](../README.md#isolate-each-change) fixed and vary only the new setting.

| Setting | Purpose |
| --- | --- |
| `LLAMA_HALO_MIXED_BATCH=512` | Bound a mixed batch |
| `LLAMA_HALO_ROTATE_PREFILL=1` | Rotate the first prompt admitted |
| `LLAMA_HALO_SHORT_BURST=7` and `LLAMA_HALO_SHORT_HOLD=1` | Keep existing short-input priority fixed |
| `LLAMA_HALO_DECODE_STEPS=4` and `LLAMA_HALO_DECODE_BACKLOG=4096` | Keep the existing single-prompt rule fixed |
| `LLAMA_HALO_MULTI_STEPS=0`, `2` or `4` | Compare disabled, intermediate and full allowance |

A positive allowance requires three or four slots, continuous batching, rotation, a positive backlog and no draft or MTP. The short-input settings are optional. Invalid combinations stop initialization. The existing decimal parser accepts leading whitespace or a plus sign. Empty values, trailing junk, negative numbers and values above the limit fail.

Only a mixed batch that actually admits prompt tokens can earn extra turns. Every active task must be a compatible, independent text completion. Shared cells, donors, grouped or split requests, adapters, media and speculative execution disqualify the batch. Each pending prompt must already be processing, have at least the backlog remaining and exceed the short-burst budget. A new arrival, cancellation, role change, short tail or idle reset invalidates outstanding multi-prompt turns. Unset the new variable for the control on the next launch.

## What the CPU test checks

[check.py](check.py) reconstructs the unpatched scheduler in memory. It checks the patch and both generated fixtures, then compares every packed slot ID, cursor and wait count with the control across six workloads. [The additional cases](multi-tests.inc) exercise rotation, churn, shared prefixes and cancellations. [The controls](controls.cpp.in) also exercise startup validation, idle reset and individual eligibility gates.

The harness injects settings from a map, simulates packing and substitutes a compatibility flag for backend batching. It cannot establish kernel behavior, end-to-end latency or throughput. For timing, follow the [measurement protocol](../README.md#read-the-result) and track both helper progress and the last long completion.
