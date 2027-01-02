---
layout: guide
order: 11
section: Measure
platform: Windows · ADLX
title: "Measure Radeon activity with ADLX"
description: "Build the read-only collector and align Windows memory samples with token timings."
keywords: "Task Manager low GPU utilization AMD ADLX 8060S power clocks temperature VRAM GPU memory page-ins monitoring"
---

# Measure Radeon activity with ADLX

Windows Task Manager can understate Radeon 8060S activity during Vulkan inference. Use AMD ADLX for adapter activity, clocks, power and temperature. Collect Windows memory and token timings alongside it. Low Windows utilization alone cannot establish spare capacity, a hang or CPU fallback.

## Build the read-only collector

Use Windows PowerShell 5.1 from the repository root with Visual Studio 2022 Build Tools and the C++ workload. The [collector sources](https://github.com/lazarevtill/strix-halo-llm/tree/main/scripts/windows/telemetry) target the **8060S** by adapter name. On another adapter, review the selector before relying on the result.

```powershell
$tools = (Resolve-Path .\scripts\windows\telemetry).Path
git clone https://github.com/GPUOpen-LibrariesAndSDKs/ADLX.git "$tools\runtime\adlx-sdk"
if ($LASTEXITCODE) { throw 'Check the SDK checkout' }
& "$tools\build-amd-metrics.cmd"
if ($LASTEXITCODE) { throw 'Check the C++ build and SDK path' }
Get-Item "$tools\runtime\telemetry\amd-metrics.exe"
```

If the SDK already exists, inspect its revision and skip cloning. The helper expects the `SDK` directory directly under `runtime\adlx-sdk`. Running the collector without arguments requests 16 samples. This checks sensor availability only.

## Attach to an isolated run

Coordinate ownership first. Match each PID **and creation time** against the experiment's private process record. Use a short-lived worker you own. Do not add another monitor when a harness already runs one.

The ADLX collector exits with its watched process. The Windows sampler stops when the client exits or server identity changes. For a persistent server, use a dedicated, long-lived benchmark client as the ADLX watch target. Start the client in a waiting state and release its workload only after samples arrive.

```powershell
$server = Get-Process -Id (Read-Host 'Verified server PID')
$client = Get-Process -Id (Read-Host 'Verified waiting client PID')
$server,$client | Select-Object Id, StartTime, ProcessName
```

After checking both identities, run the following in the same terminal. The final command occupies the terminal until monitoring ends. Use the experiment's other terminal to release the workload.

```powershell
$run = Join-Path $PWD ("logs\bench\" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run -ErrorAction Stop | Out-Null
Get-FileHash "$tools\amd-metrics.cpp","$tools\runtime\telemetry\amd-metrics.exe" |
    Export-Csv "$run\collector.csv" -NoTypeInformation
git -C "$tools\runtime\adlx-sdk" rev-parse HEAD | Set-Content "$run\sdk.txt"
Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion |
    Export-Csv "$run\driver.csv" -NoTypeInformation
$created = ($server.StartTime.ToUniversalTime() - [datetime]'1970-01-01').TotalSeconds
& "$tools\monitor-gpu.ps1" -ServerPid $client.Id -OutputPrefix "$run\amd"
& "$tools\memory.ps1" -ServerPid $server.Id -Created $created -ClientPid $client.Id -OutputFile "$run\memory.jsonl"
```

The wrapper's `-ServerPid` is the process it **watches**. In this example that is the waiting client. ADLX still measures the whole adapter. The memory script measures the specified server. Save the collector identities in the local process record. Check `amd.err.log`, `amd.json` and the first rows of both traces before testing.

## Reject incomplete evidence

| Signal | What to retain |
| --- | --- |
| ADLX | `unix_ms`, `adlx_ms`, usage, GPU and VRAM clocks, temperature, power and every sensor return code |
| Windows | Unix seconds, working set, committed, dedicated and shared memory, available RAM, page-ins, disk activity and competing processes |
| Request | UTC submission, first generated event, first visible text, completion, token counts, reused prefix, finish reason and slot overlap |
| Provenance | Collector source and binary hashes, SDK revision, driver, runtime, target interval, process creation times and workload ID |

The collector targets a two-second interval. Convert timestamps to the same unit. For each phase, report sample count, first and last offset, longest gap, stale timestamps and unavailable fields. One useful coverage rule requires both boundaries within five seconds and no gap above ten seconds. Check faster phases individually. A phase shorter than one sample can have no representative reading.

Treat failed sensor reads, stale samples and unsupported counters as unknown. Preserve the raw values. Never turn them into zero load. A busy adapter can include display or other GPU work. Activity alone cannot prove efficient kernels.

See [AMD ADLX](https://github.com/GPUOpen-LibrariesAndSDKs/ADLX), [Windows GPU counters](https://devblogs.microsoft.com/directx/gpus-in-the-task-manager/) and [timing definitions](BENCHMARKS.md).
