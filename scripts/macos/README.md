# macOS scripts · draft

The macOS launcher uses Metal. Use a native engine and validate memory behavior on the target Mac. The Windows runtime ZIP and ADLX collector apply to a different platform.

From the repository root, inspect the fetch and launch options.

```bash
bash scripts/macos/fetch-llamacpp.sh --help
LLAMA_BIN=/path/to/llama-server bash scripts/macos/run-solo.sh --model /path/to/private-file --dry-run
```

Provide existing local paths. `MODELS_DIR` overrides the search directory. The [shared download helper](../linux/fetch-models.sh) lives under the Linux scripts. Inspect the chosen arguments privately before a real launch.

A dry run checks command construction. Verify Metal detection, memory pressure, cache allocation, request overlap and output on the target host before relying on the configuration.

See [installation](../../docs/INSTALL.md), [measurement](../../docs/BENCHMARKS.md) and [client setup](../../docs/CLIENTS.md).
