# Windows evaluations

Windows PowerShell 5.1 · Released Windows Vulkan path

From the repository root, run the [offline check](check.ps1) with Python 3.10 or newer on your path.

```powershell
powershell.exe -NoProfile -File .\evals\windows\check.ps1
```

The command parses the Windows scripts and runs [the shared scorer test](../test-rescore.py). Expect `ALL PASS` and exit code zero. No server, network, Docker image or private suite is required.

## Choose the evidence

| Task | Entry point | Interpretation |
| --- | --- | --- |
| Check scoring | [Shared scoring rules](../rescore.py) and [public example](../code/examples/README.md) | Higher pass counts matter only with the same task set and denominator |
| Verify the sandbox | [Harness instructions](../README.md#verify-the-harness-offline) | Docker runs the reference and negative controls. An unavailable sandbox is an environment error |
| Test prompt depth | [Depth benchmark](../../scripts/windows/bench-big.ps1) | Higher throughput at the same depth and quality is better |
| Test speculation | [Speculation benchmark](../../scripts/windows/bench-spec.ps1) | Compare time to a correct result. Proposal acceptance alone cannot establish a speedup |
| Check concurrent requests | [Parallel benchmark](../../scripts/windows/bench-parallel.ps1) | Lower first-token delay and shorter stream pauses mean less waiting |

Only the offline command above is a local syntax and scoring check. The live benchmark scripts can load inputs, send requests or write results. Review their effects and record host ownership before using them. Use [ADLX and Windows memory collection](../../docs/GPU-MONITORING.md) throughout real runs.

[Setup](../../scripts/windows/README.md) · [Platform map](../../docs/PLATFORMS.md) · [Shared evaluation policy](../README.md)
