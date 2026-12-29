# Contributing

Choose checks for the files you changed. Read [agent instructions](AGENTS.md) and [publication rules](docs/PUBLISHING.md) before preparing examples, issues or patches.

## Review scope

- Use generic placeholders such as `MODEL_ID`. Keep model identities, sources, filenames, hashes, presets, individual results, credentials and raw logs private.
- Keep hidden evaluation data out of Git. This includes `evals/tools/cases.jsonl`, `evals/code/tasks.json` and the private `tests/` and `reference/` directories under `evals/code/`.
- Verify download sizes and digests against the authoritative artifact records. Preserve checks for incomplete files and missing dependencies.
- Keep unrelated formatting and local configuration out of the patch. Inspect the staged files with `git diff --cached` and `git diff --cached --check`.

## Choose the checks

| Change | Verification |
| --- | --- |
| Documentation | Check links, anchors, version numbers and shell syntax. Leave inference services untouched. |
| Windows launcher | Check the device, listener address and printed arguments with a private test fixture |
| Client configuration | Parse example JSON and inspect the effective provider using a disposable configuration |
| Evaluation | [Run scorer and sandbox checks](evals/README.md#verify-the-harness-offline) |
| Launchers | Inspect the exact arguments in a dry run and compare with the [verification workflow](.github/workflows/verify.yml) |
| Performance settings | Compare equivalent inputs under the [benchmark method](docs/BENCHMARKS.md) and retain evidence privately |

### Shell and Python checks

Use Bash from the repository root. The Linux and macOS launchers still need validation on their target platforms.

```bash
find scripts -type f -name '*.sh' -exec bash -n {} \;
shellcheck scripts/linux/*.sh scripts/macos/*.sh
python -m py_compile evals/*.py evals/code/*.py
python evals/test-rescore.py
```

Keep assignment and `shift` separate in option handlers. For example, `KV_QUANT=0; shift` persists the setting. Removing the separator can change its scope while passing syntax checks. Compare the `--dry-run` output with and without the changed option.

### Windows scripts

Use Windows PowerShell 5.1. Avoid `&&`, `??` and ternary expressions. See [implementation conventions](CLAUDE.md#implementation-conventions). This check parses scripts without running them.

```powershell
Get-ChildItem -Path scripts, evals -Recurse -Filter *.ps1 | ForEach-Object {
    $tokens = $null
    $errors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($_.FullName, [ref]$tokens, [ref]$errors)
    if ($errors.Count) { throw "$($_.FullName) $errors" }
}
```

## Maintain the field guide

Write the article in `docs/` as Markdown. Use a short title, a unique order, a section, a description and search keywords in the front matter. Link to another guide by its relative `.md` filename. Use full GitHub URLs for scripts outside the Pages root. Update the [recipe index](docs/README.md) and [agent map](docs/llms.txt). Run `python scripts/check-guides.py` to check the order and both indexes. Pass a built Pages directory as the first argument to check the search data and home page too. Check the rendered site and raw Markdown. Never point public recipes at an internal release or an operator's home directory.

## Coordinate live tests

Check the owner, PID and creation time of the server, client and collectors. Use separate output directories. Never stop another task's processes or overwrite raw results. Investigate and coordinate before repeating an interrupted run.

For Windows/AMD performance tests, record [ADLX and Windows telemetry](docs/GPU-MONITORING.md) with token timings. Include coverage, sensor return codes and competing workloads. Report validation gaps and sanitized reproduction steps in the review.
