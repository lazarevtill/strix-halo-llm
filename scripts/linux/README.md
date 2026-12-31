# Linux scripts · draft

The Linux launcher uses Vulkan. The Windows release package contains Windows binaries. Build or obtain a Linux engine separately.

For an upstream binary, run `bash scripts/linux/fetch-llamacpp.sh --backend vulkan --dest ./bin-standalone` in a fresh checkout. Use a separate directory for each build. The [release helper](../fetch_release.py) follows the stable release pointer and checks the archive size and available SHA-256 digest. Current tar archives require Python 3 with [safe extraction filters](https://docs.python.org/3/library/tarfile.html#extraction-filters). Verify the installed binary with `./bin-standalone/llama-server --version` before use.

From the repository root, use the scripts' help and preview paths before scheduling GPU work.

```bash
bash scripts/linux/fetch-llamacpp.sh --help
bash scripts/linux/fetch-models.sh --help
LLAMA_BIN=/path/to/llama-server bash scripts/linux/run-solo.sh --model /path/to/private-file --dry-run
```

Choose an executable and a local input file that exist. Use `MODELS_DIR` to override the search directory. Inspect the printed arguments locally. The preview does not verify Vulkan detection, allocation size, actual generation or concurrency.

Before a real launch, check other listeners and process ownership. Measure available host memory, device allocations, prefill and decode on the target machine. Keep private paths and results in local records.

See [installation](../../docs/INSTALL.md), [measurement](../../docs/BENCHMARKS.md) and [client setup](../../docs/CLIENTS.md).
