# macOS scripts · draft

The macOS launcher uses Metal. Use a native engine and validate memory behavior on the target Mac. The Windows runtime ZIP and ADLX collector apply to a different platform.

For an upstream binary, run `bash scripts/macos/fetch-llamacpp.sh --method release --dest ./bin-standalone` in a fresh checkout. Use a separate directory for each build. The [release helper](../fetch_release.py) follows the stable release pointer and checks the archive size and available SHA-256 digest. Current tar archives require Python 3 with [safe extraction filters](https://docs.python.org/3/library/tarfile.html#extraction-filters). Verify the installed binary with `./bin-standalone/llama-server --version` before use.

From the repository root, inspect the fetch and launch options.

```bash
bash scripts/macos/fetch-llamacpp.sh --help
LLAMA_BIN=/path/to/llama-server bash scripts/macos/run-solo.sh --model /path/to/private-file --dry-run
```

Provide existing local paths. `MODELS_DIR` overrides the search directory. The [shared download helper](../linux/fetch-models.sh) lives under the Linux scripts. Inspect the chosen arguments privately before a real launch.

A dry run checks command construction. Verify Metal detection, memory pressure, cache allocation, request overlap and output on the target host before relying on the configuration.

See [installation](../../docs/INSTALL.md), [measurement](../../docs/BENCHMARKS.md) and [client setup](../../docs/CLIENTS.md).
