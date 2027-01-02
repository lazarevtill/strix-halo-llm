# Evaluation harness

Use the harness to test whether a client completes a coding task and whether the resulting file works. Check response delivery, tool calls and executable correctness separately. The [benchmark guide](../docs/BENCHMARKS.md) covers latency and throughput.

## Choose your offline check

Run one command from the repository root with Python 3.10 or newer. Each checks the platform’s launcher syntax and runs the same scorer. A passing result ends with `ALL PASS`. The checks never start a server.

| Environment | Command | Next step |
| --- | --- | --- |
| Windows PowerShell | `powershell.exe -NoProfile -File .\evals\windows\check.ps1` | [Windows evaluations](windows/README.md) |
| Linux Bash | `bash evals/linux/check.sh` | [Linux evaluations](linux/README.md) |

For live measurements, group results by the [server platform](../docs/PLATFORMS.md). Record the client separately. A WSL scoring check cannot establish native Linux GPU speed.

## Verify the harness offline

From the repository root, run the scorer self-test. The sandbox check requires Docker and a built image. Building the image can require network access.

```bash
python evals/test-rescore.py
docker build -f evals/code/Dockerfile.sandbox -t llm-eval-sandbox evals/code
python evals/code/smoke.py
```

| Smoke exit code | Meaning | Action |
| --- | --- | --- |
| 0 | Harness checks passed | Confirm which suite was loaded before evaluation |
| 1 | A harness check failed | Inspect extraction, test collection and the references |
| 2 | The sandbox was unavailable | Check Docker and the image, then repeat the smoke check |

Without `evals/code/tasks.json` the harness announces the [public example suite](code/examples/README.md). That fixture verifies scoring behavior. Its score cannot establish comparative quality.

## Before an evaluation

Resolve the endpoint and credentials from private configuration. Reserve an isolated server and output directory. Check process identities and creation times. Preserve interrupted runs for diagnosis. Follow [GPU monitoring](../docs/GPU-MONITORING.md) for Windows/AMD performance tests.

## Keep scoring valid

- Calibrate each turn's test count against the reference, including parameterized cases. Check prompts and assertions for contradictions.
- Grade features requested so far. Verify that later changes preserve earlier behavior.
- Score the full generated file. A fragment can lose earlier definitions when the runner replaces the file.
- Keep failed imports, skipped tests, missing tasks and empty or truncated replies visible. Record the expected denominator and the reason for every exclusion.
- Report strict scores separately from any recovery after a retry or repair.
- Check tool choice, arguments and correct abstention. Allow sequential calls when the task permits them.
- Record sampler settings, seed, actual token counts, finish reasons, transport errors and environment failures separately.

Keep hidden fixtures, transcripts and per-model results in private records. Follow the [publication rules](../docs/PUBLISHING.md).
