---
layout: guide
order: 14
section: Operate
platform: Windows
title: "Find engines, logs and storage"
description: "Locate each build, avoid duplicate storage and prepare a rollback without losing raw runs."
keywords: "MODELS_DIR Get-StrixEngine paths.ps1 junction hardlink logs storage backup rollback cleanup"
---

# Find engines, logs and storage

From the checkout root, resolve Windows paths with [paths.ps1](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/paths.ps1). Keep local paths and diagnostic output private.

| Location | Role |
| --- | --- |
| `engines/llama.cpp/<build>/` | One server executable and matching DLLs per upstream build |
| `models/llm/` | Local text weights and companion files |
| `models/image/` | Local media storage or compatibility link |
| `logs/bench/` | Per-run measurements and provenance |
| `scripts/windows/telemetry/runtime/` | Local SDK and compiled collector |
| `evals/code/examples/` | Public sandbox fixture |

## Check paths without writing an inventory

```powershell
. .\scripts\windows\paths.ps1
Get-StrixModelsDir llm
Get-StrixEngine 'latest'
.\scripts\windows\check-layout.ps1 -NoIndex
```

Use an installed build tag in place of `latest`. The checker can report missing local dependencies on a new clone. It inspects references beyond the one server you are testing. Review the specific missing path before deciding what to install. `MODELS_DIR` overrides the text storage location where supported.

## Preserve a working installation

1. Save the old executable path, flags, environment and launcher privately. Keep each new build in a fresh folder.
2. Check all shards, companion files and file sizes. Verify the download against the trusted artifact record.
3. Inspect links before moving anything. A junction can point to the only physical store. Hardlinks share bytes until the final alias is removed.
4. Verify process creation times with the owner. Wait for active work to end before a planned switch. Preserve logs and partial runs.
5. If the replacement fails, restore the old binary, matching DLLs and settings together. Check readiness and a normal client turn.

Back up physical stores once with link-aware tooling. Restore data before recreating aliases. Keep [private inventories](PUBLISHING.md) out of generated documentation.
