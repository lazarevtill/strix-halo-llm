# Windows scripts

**Windows · Vulkan.** Start with the [installation guide](../../docs/INSTALL.md). The [Linux launcher](../linux/README.md) needs a separate executable. For scoring without starting a service, use the [Windows evaluation check](../../evals/windows/README.md).

| Job | Entry point | What it affects |
| --- | --- | --- |
| Choose the custom build | [Halo Fair](halo-fair/README.md) | Build, verify or preview the Windows package |
| Fetch upstream | [Release helper](fetch-llamacpp.ps1) | Downloads and unpacks a binary |
| Review a single server | [Launcher](run-solo.ps1) | Start with `-DryRun`. Review binding and other processes before any live launch |
| Compare two or four requests | [Parallel runner](bench-parallel.ps1) | Sends real requests and writes measurements |
| Inspect prompt depth or speculation | [Depth](bench-big.ps1) and [speculation](bench-spec.ps1) | Use isolated inputs and check process ownership |
| Capture hardware activity | [Monitoring guide](../../docs/GPU-MONITORING.md) | Align ADLX and memory samples with the measured interval |

Keep machine-specific paths, launch configurations, credentials and transcripts private. See the [shared script map](../README.md), [platform guide](../../docs/PLATFORMS.md) and [measurement rules](../../docs/BENCHMARKS.md).
