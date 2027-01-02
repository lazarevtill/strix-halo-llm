# Script map

[Windows scripts](windows/README.md) · [Linux draft](linux/README.md) · [Offline evaluation checks](../evals/README.md#choose-your-offline-check) · [Platform guide](../docs/PLATFORMS.md)

Run commands from the repository root. For an offline documentation check, run `python scripts/check-guides.py`. Start with the [Windows quick start](../docs/INSTALL.md). For scripts that use private paths, inspect the source and local configuration first.

| Tool | What it does | Boundary |
| --- | --- | --- |
| [Pi RPC](pi/README.md) | Reset one exclusive worker between independent jobs | Fixtures run offline. Only the optional example sends requests. |
| [Halo Fair](windows/halo-fair/README.md) | Build or launch the custom Windows Vulkan server | `run.ps1 -Preview` prints the profile. Live checks require an idle window. |
| [fetch-llamacpp.ps1](windows/fetch-llamacpp.ps1) | Downloads an upstream Windows Vulkan build | Writes to an engine directory |
| [paths.ps1](windows/paths.ps1) | Resolves engine, model and log locations | Use private paths |
| [check-layout.ps1](windows/check-layout.ps1) | Checks referenced files | `-NoIndex` avoids writing a catalog |
| [run-solo.ps1](windows/run-solo.ps1) | Previews or launches a standalone server | Use `-DryRun`. A live launch can stop other servers and bind to all interfaces. |
| [run-router.ps1](windows/run-router.ps1) | Manages a router | Review startup, process ownership and listening addresses |
| [router-watchdog.ps1](windows/router-watchdog.ps1) | Checks child processes and can trigger recovery | Inspect with `-NoAct -Once` |
| [metrics-exporter.ps1](windows/metrics-exporter.ps1) | Reads server counters | Review binding and access before exporting |
| [telemetry](windows/telemetry/) | Reads adapter and Windows memory telemetry | Follow [ADLX instructions](../docs/GPU-MONITORING.md) |
| [bench-parallel.ps1](windows/bench-parallel.ps1) | Sends actual simultaneous requests | Plan a quiet window and attach telemetry first |
| [bench-big.ps1](windows/bench-big.ps1) and [bench-spec.ps1](windows/bench-spec.ps1) | Explore prompt depth and speculation | Inspect server lifecycle, paths and sampler before use |

Use [Linux](linux/README.md) and [macOS](macos/README.md) scripts as platform drafts. The older launchers contain machine-specific assumptions. Inspect the printed arguments locally and use the [direct server recipe](../docs/INSTALL.md) for a loopback-only first launch.

For three or four workers, [order edited files](../docs/CACHE.md#order-edited-files-for-three-or-four-workers) with `align_edits=True`. [Compare the earlier pairing method](../docs/RESULTS.md#pairing-four-consecutive-revisions).

For a sequence of edits, [keep unchanged files first](../docs/CACHE.md#carry-file-order-across-edits) and [replay both Git histories](replay_snapshots.py) offline.

The [shared context helper](shared_context.py) separates identical files from each worker’s current edits. See [the multi-agent example](../docs/CACHE.md#share-unchanged-files-across-different-agent-tasks). For two revisions, try [putting the later edit first](../docs/CACHE.md#put-the-later-edit-first). The helper and its tests run offline.

[Generate the benchmark charts](benchmark_charts.py) with `python scripts/benchmark_charts.py`. This regenerates the SVGs and their JSON data in `docs/assets/charts`. Use `--check` for a read-only comparison. Both modes run offline.

## Preview a Windows command

```powershell
$privateFile = Read-Host 'Private local weight path'
.\scripts\windows\run-solo.ps1 -Bin latest -Model $privateFile -Ctx 8192 -Parallel 1 -DryRun
```

This requires a matching engine directory and a real file. Compare the preview with `llama-server --help` before running a fresh build. Inspect the [test method](../docs/BENCHMARKS.md) before starting any measurements.
