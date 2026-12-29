# Local inference experiments

For build selection, read [the comparison](docs/BUILD.md#why-use-halo-fair) and [the evidence](docs/RESULTS.md). Keep the synthetic Vulkan measurements separate from server latency and coding quality. The [combined Markdown file](https://strix.lazarev.cloud/llms-full.txt) lists a canonical URL and the source for each guide. Cite the relevant guide and section.

Read [the agent map](docs/llms.txt) for topic links. In a checkout, search `docs/*.md` by flag or error. The published [search index](https://strix.lazarev.cloud/search.json) includes the raw Markdown URL for every recipe. Start with [script effects](scripts/README.md) before choosing a command. Check an experimental flag against the installed binary or matching source. For documentation work, use `python scripts/check-guides.py` and leave running services untouched.

For every future Windows/AMD inference performance test, follow
[docs/GPU-MONITORING.md](docs/GPU-MONITORING.md). Record AMD ADLX utilization,
GPU/VRAM clocks, power and temperature alongside Windows memory and token timings.
Keep raw timestamps, sensor return codes, sample counts, coverage and collector
provenance. Missing, stale or unsupported telemetry is not zero load.

Task Manager utilization under-reported this Radeon 8060S during measured Vulkan
inference (~2% versus ~99% in ADLX). Do not infer idle hardware, CPU fallback or
spare capacity from Windows utilization alone. ADLX is adapter-wide; report other
workloads and do not equate GPU activity with optimal kernel efficiency.

## Model privacy

Model identities and usage are private. Documentation must not name installed, tested, retired or
selected models, their filenames, sources, hashes, defaults, or per-model measurements. Use generic
placeholders in examples. Keep operational details in private configuration and local audit artifacts.
This rule supersedes earlier instructions to publish model lists, configurations or benchmark results.

## Process ownership

Coordinate process ownership before cleanup. Active isolated experiments record their server, telemetry
and benchmark-client identities in local `runtime/active-processes.json` files beneath their experiment
directories. Verify creation times as well as PIDs. Never terminate another task's processes or overwrite
earlier raw results. Do not restart expensive interrupted runs without diagnosing the interruption and
coordinating with concurrent work.

For client connections, use the tested custom OpenAI-compatible provider from private local configuration.
Native router discovery can require a different mode; do not replace a tested single-model runtime solely
to satisfy discovery. Documentation maintenance must not start or stop inference services.
