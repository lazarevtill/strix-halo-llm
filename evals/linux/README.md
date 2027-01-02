# Linux evaluations

Bash · Offline checks available · Linux GPU validation pending

From the repository root, run the [offline check](check.sh) with Python 3.10 or newer on your path.

```bash
bash evals/linux/check.sh
```

The command parses the Linux scripts and runs [the shared scorer test](../test-rescore.py). Expect `ALL PASS` and exit code zero. No server, network, Docker image or private suite is required.

## Choose the evidence

| Task | Entry point | Interpretation |
| --- | --- | --- |
| Check scoring | [Shared scoring rules](../rescore.py) and [public example](../code/examples/README.md) | Higher pass counts matter only with the same task set and denominator |
| Verify the sandbox | [Harness instructions](../README.md#verify-the-harness-offline) | Docker runs the reference and negative controls. An unavailable sandbox is an environment error |
| Test prompt depth | [Depth benchmark](../../scripts/linux/bench-big.sh) | Higher throughput at the same depth and quality is better |
| Test speculation | [Speculation benchmark](../../scripts/linux/bench-spec.sh) | Compare time to a correct result. Proposal acceptance alone cannot establish a speedup |
| Check concurrent requests | [Shared measurement protocol](../../docs/BENCHMARKS.md) | Use matched client arrivals. There is no validated native Linux parallel runner here |

Only the offline command above is a local syntax and scoring check. The live benchmark scripts can load inputs, send requests or write results. Review their effects and record host ownership before using them. Record kernel, driver, backend and available host and GPU counters. Keep missing readings explicit. A WSL check establishes syntax and scoring only.

[Setup](../../scripts/linux/README.md) · [Platform map](../../docs/PLATFORMS.md) · [Shared evaluation policy](../README.md)
