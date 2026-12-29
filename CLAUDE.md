# Agent guidance

Read [AGENTS.md](AGENTS.md), the [storage guide](docs/LAYOUT.md) and [publication rules](docs/PUBLISHING.md). Start at the [documentation index](docs/README.md) for task-specific instructions.

For concurrent serving, read [slot sizing](docs/MULTI-USER.md). Use the tested private provider described in [client setup](docs/CLIENTS.md). Documentation work must leave inference services untouched.

Model identities and usage are private. Documentation must not name installed, tested, retired or
selected models, their filenames, sources, hashes, defaults, or per-model measurements. Use generic
placeholders in examples. Keep operational details in private configuration and local audit artifacts.
This rule supersedes earlier instructions to publish model lists, configurations or benchmark results.

## Paths and ownership

Resolve paths with [paths.ps1](scripts/windows/paths.ps1). Keep builds in separate
engine folders. The primary LLM store and shared desktop-client cache are distinct. Compatibility links
are documented in LAYOUT. Model selections and exact presets belong in private configuration.

Coordinate process ownership before cleanup. Verify both PID and creation time against the active
experiment's local process-identity record. Do not terminate another task's server, monitor, client or
download. Keep interrupted-run evidence. Diagnose before repeating expensive runs. Do not change a
tested single-model runtime merely to satisfy a client's router-discovery expectation.

## Correctness and measurement

- Run the [harness smoke check](evals/README.md) before a sweep. Environment failures are not model-quality scores.
- Keep fixed denominators, per-turn reference calibration, strict scores and explicit truncation counts.
- Validate generated code in the sandbox. A public example-suite pass is not a comparative benchmark.
- Use isolated ports and scratch results. A deterministic probe must be per binary and configuration.
- Record actual context depth, cache state, sampler, backend/build, repetitions and telemetry privately.
- Follow [GPU monitoring](docs/GPU-MONITORING.md) for AMD ADLX coverage. Windows utilization alone cannot establish idle hardware.
- Observe committed/shared/dedicated allocations and host RAM separately. Shared GPU memory is not extra RAM.
- Check worker health, PID churn and parent liveness. Test watchdog logic with `-NoAct`.
- Keep the router, watchdog and any external logon launcher in sync.

## Implementation conventions

Use PowerShell 5.1. Avoid `&&`, ternary or `??`. `$PSScriptRoot` is empty inside parameter defaults under
`-File`. Check JSON collection shape. `ConvertTo-Json` can wrap collections unexpectedly. Watch BOMs and
UTF-16LE output from `Tee-Object`. Use floating-point arguments with `[math]::Min` when fractions matter.
Splat named parameters with a hashtable. `powershell.exe -File` can pass a
comma-separated argument as one string. Preserve the launcher's existing splitting behavior.

Keep Windows, Linux and macOS code in their existing trees. Draft ports require platform validation.
Do not reformat unrelated shell code. A missing separator in an assignment can silently change scope.
Preserve error handling, byte-count/hash validation and diagnostics that distinguish missing input from
failed execution. See [contributing](CONTRIBUTING.md) for offline checks.
