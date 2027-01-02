---
layout: guide
order: 22
section: Start
platform: Windows and Linux
title: "Choose a platform and evaluation"
description: "Find the Windows release, Linux draft, shared scoring checks and platform-specific measurements."
keywords: "OS setup PowerShell Windows Linux WSL Ubuntu Bash evaluation scoring launcher GPU validation package"
---

# Choose a platform and evaluation

**Windows has a released Vulkan package. Linux has draft launchers and an offline evaluation check.** Both checks use the same scoring rules. A passing check says the scripts parse and the scorer behaves as expected. This guide has no native Linux GPU measurements yet.

![Windows uses the current package and ADLX. Linux has a draft launcher. Both routes use shared API, cache and measurement methods.](assets/diagrams/platforms.svg)

## Windows

Use [the Windows install guide](INSTALL.md) for a fresh server or [the Windows script map](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/README.md) to find an existing launcher. To check the [Windows evaluation path](https://github.com/lazarevtill/strix-halo-llm/blob/main/evals/windows/README.md), run this from the repository root in PowerShell.

```powershell
powershell.exe -NoProfile -File .\evals\windows\check.ps1
```

The check parses the single-server launcher and three benchmark scripts. For a real timing run, keep the [ADLX and Windows samples](GPU-MONITORING.md) aligned with client and server timestamps.

## Linux

Read the [Linux launcher notes](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/linux/README.md) before choosing a separate native build. Check the [Linux evaluation path](https://github.com/lazarevtill/strix-halo-llm/blob/main/evals/linux/README.md) with Bash and Python 3.10 or newer.

```bash
bash evals/linux/check.sh
```

The check parses the launcher, depth benchmark and speculation benchmark. It works without a GPU, network access or installed weights. WSL can check Bash syntax and scoring. It cannot establish results on a native Linux GPU host.

## Shared evaluation rules

- **Already have an API?** Use [the client checks](CLIENTS.md) from either OS. Label a measurement with the OS of the server that executed it. Record the client OS separately.
- **Checking a code change?** Keep the same [scoring fixtures](https://github.com/lazarevtill/strix-halo-llm/blob/main/evals/README.md#verify-the-harness-offline), turn limits, timeouts and retry rules. Report first attempts separately. The public examples test the harness.
- **Reading a graph?** The [chart index](CHARTS.md) tags the platform and the kind of work measured. Byte counts apply to the supplied files. A CPU replay measures host work. Use a Vulkan measurement for device timing.
- **Comparing hosts?** Match the backend, build, inputs, cache state, arrival pattern, output budget and quality rules. Report driver and sensor coverage per host. Keep unlike configurations in separate rows.

## What the metrics reward

Higher pass rates mean more completed tasks. Higher throughput means more tokens delivered in the same time at equal quality. Lower first-token delay and shorter stream gaps mean less waiting. Check the [timing definitions](BENCHMARKS.md#read-the-timing-fields).

See the [site and release plan](ROADMAP.md#windows-and-linux-site-plan) for the Linux rollout and the criteria for publishing a comparison.
