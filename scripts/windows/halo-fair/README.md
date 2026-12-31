# Halo Fair · Windows x64 Vulkan

**Release 13733.4.1** packages a patched llama.cpp server, its Vulkan compute kernels, the benchmark and backend test tools, and a configurable four-slot launcher. Use it for local coding sessions on AMD Strix Halo. The Windows binaries target **AVX-512**. Build locally on a different CPU. The Vulkan driver and the Microsoft Visual C++ x64 runtime must be available.

[Windows ZIP](https://github.com/lazarevtill/strix-halo-llm/releases/download/v13733.4.1/halo-fair-13733.4.1-win64-vulkan.zip) · [Checksums](https://github.com/lazarevtill/strix-halo-llm/releases/download/v13733.4.1/SHA256SUMS) · [Source at this release](https://github.com/lazarevtill/strix-halo-llm/tree/v13733.4.1/scripts/windows/halo-fair) · [Field guide](https://strix.lazarev.cloud/)

## Verify and extract

Download the ZIP to your Downloads folder. In Windows PowerShell 5.1, compare it with the manifest from the release tag. Extract into an empty directory. The unsigned binaries contain no weights or credentials.

```powershell
$zip = Join-Path $HOME 'Downloads\halo-fair-13733.4.1-win64-vulkan.zip'
$manifest = 'https://raw.githubusercontent.com/lazarevtill/strix-halo-llm/v13733.4.1/scripts/windows/halo-fair/SHA256SUMS'
$expected = ((Invoke-RestMethod $manifest).Trim() -split '\s+')[0]
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne $expected) { throw 'ZIP checksum mismatch' }
$dir = Join-Path $HOME 'halo-fair-13733.4.1'
if (Test-Path -LiteralPath $dir) { throw 'Choose a fresh directory' }
Expand-Archive -LiteralPath $zip -DestinationPath $dir
Set-Location -LiteralPath $dir
.\bin\llama-server.exe --version
```

Look for build `13733` and commit label `fa786e7e-halo-uma`. Keep the executable and matching DLLs together. The shaders are compiled into `ggml-vulkan.dll`. Replacing one DLL in a different server installation can break ABI compatibility.

## Start small

Run from the extracted folder or the source build folder. Supply a compatible private input file. Use the first shard for a sharded file. The launcher prints a redacted command in preview mode. A real launch uses the foreground terminal and binds only to loopback. It never stops another server.

```powershell
$file = Read-Host 'Local weight file'
.\run.ps1 -Model $file -Slots 1 -Context 8192 -Preview
.\run.ps1 -Model $file -Slots 1 -Context 8192
```

Check the selected Vulkan device and startup allocation. In another terminal, use the [first request example](https://strix.lazarev.cloud/INSTALL.html) with `http://127.0.0.1:8080/v1`. If the port is occupied, choose a different `-Port` and update the client. The local listener has no authentication. Keep external access behind your authenticated gateway.

## Scale one step at a time

After your own trial finishes, stop it with Ctrl+C in its terminal. Choose **one** command for the next launch. The profile enables flash attention, a quantized KV cache and the custom mixed-batch cap. Check cache compatibility and recall before increasing depth.

```powershell
.\run.ps1 -Model $file -Slots 2 -Context 65536
```

```powershell
.\run.ps1 -Model $file -Slots 4 -Context 1048576
```

Omitting both sizing options selects four 1,048,576-token slots. The full profile requests 4,194,304 total positions. Read the allocation log and confirm each slot reports the requested limit. Keep the output budget inside the window. [Check the arithmetic](https://strix.lazarev.cloud/#planner) and [verify the allocation](https://strix.lazarev.cloud/MULTI-USER.html). Memory requirements depend on the architecture and available system memory. Four simultaneous full-window recall workloads remain unverified.

## Build from source

Use a short path in a fresh directory. Install Git, Visual Studio 2022 Build Tools with the C++ workload, CMake, Ninja and the Vulkan SDK. The reference build used MSVC 19.44 and Vulkan SDK 1.4.350. Use an x64 developer prompt if Visual Studio is installed in a custom location. Allow network access for upstream source, shader tooling and UI assets.

```powershell
git clone --branch v13733.4.1 --depth 1 https://github.com/lazarevtill/strix-halo-llm.git
Set-Location .\strix-halo-llm\scripts\windows\halo-fair
.\build.cmd
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
.\build\bin\llama-server.exe --version
.\build\bin\test-backend-ops.exe --list-ops
```

`build.cmd prepare` fetches the revision in `revision.txt`, applies both patches in order and verifies the patched Git tree without compiling. The full build uses `GGML_NATIVE=ON` and targets the CPU on the build machine. The helper refuses an incompatible existing source checkout. Use a fresh folder if a previous attempt was interrupted. Keep earlier output for diagnosis.

| Source | Purpose |
| --- | --- |
| [Pinned upstream](https://github.com/ggml-org/llama.cpp/tree/fa786e7e98e32a671afe3bdae7fefb98f21f2d8c) | Original llama.cpp revision and MIT license |
| [01-base.patch](https://github.com/lazarevtill/strix-halo-llm/blob/v13733.4.1/scripts/windows/halo-fair/01-base.patch) | Vulkan expert-row dispatch, fused operations, allocator changes, MTP gate and backend test cases |
| [02-fair.patch](https://github.com/lazarevtill/strix-halo-llm/blob/v13733.4.1/scripts/windows/halo-fair/02-fair.patch) | Bound prompt work while another text request generates |
| [parallel.json](https://github.com/lazarevtill/strix-halo-llm/blob/v13733.4.1/scripts/windows/halo-fair/parallel.json) | Process environment and argument list used by the launcher |

## Additional source builds

Use a fresh folder per variant. `build.cmd experimental prepare` verifies the four-patch release candidate. `build.cmd gather prepare` verifies [the seven-patch experiment](experimental/README.md#build-the-guarded-gather-and-cpu-changes) with direct scoring, a layout guard and compact host updates. Omit `prepare` to compile and run the component tests. The new execution paths require explicit switches.

Use `build.cmd serve prepare` in another fresh folder for the [optional scheduler](experimental/bench/scheduler/README.md). Remove `prepare` to build and run the component and scheduling checks. The release archive does not include this extension.

On the serving build, `GGML_KPOOL_COMPACT=1` uses a limit of 16 new pooled rows. The value `80` raises it to 80. The literal `16` disables the path. [Reproduce the CPU comparison](experimental/bench/compact-offsets/) to see when each limit matters.

These experiments require separate builds. If two large inputs pause a streaming helper, use `build.cmd multi prepare` followed by `build.cmd multi` for [multi-prompt scheduling](experimental/bench/scheduler/multi/README.md). The extra turns stay off until explicitly enabled. The [top-512 shader](experimental/bench/topk-register/README.md) targets a single eligible row. The [Vulkan submission comparison](experimental/bench/submit-transitions/README.md) tests what happens when the next graph is much wider. Each guide specifies its starting source tree and an off switch. The release archive and standard builds omit these patches.

The [four-head shader](experimental/bench/gather-heads/README.md) reuses a key across four accumulators. Test two queries separately. Several long two-query cases slowed down. The packet includes the failed rounding experiment and a byte comparison for the corrected version.

For mixed traffic, the [guarded variant](experimental/bench/gather-heads-34/README.md) keeps two queries on the original loop. Apply it after the wide patch. Compare the same binary with the head switch absent and enabled. Check the trace separately from timing. The switch stays off by default.

## Verify the behavior

- **Mixed scheduling.** Check for `mixed batch cap = 512, extra decode steps = 0` at startup. Pure prompt work retains the 1,024-token logical batch. The physical microbatch is 256. Compare [staggered arrivals](https://strix.lazarev.cloud/SCHEDULING.html) with the cap set to zero in a separate test profile.
- **Expert dispatch.** The backend selects the row kernel only for eligible devices, types and shapes. Use [Vulkan diagnostics](https://strix.lazarev.cloud/OPTIMIZATION.html) to compare it with the ordinary path. A loaded DLL alone cannot prove which kernel ran.
- **Speculation.** The shipped arguments use `--spec-type none`. The experimental `LLAMA_HALO_MTP_SLOTS` gate requires a compatible MTP setup. See [the comparison recipe](https://strix.lazarev.cloud/SPECULATION.html).
- **Concurrent requests.** Run the optional monitored probe from the source checkout. See [the probe instructions](https://strix.lazarev.cloud/BUILD.html#check-two-and-four-clients). This uses a running server and can evict cached prompts.

From the release source folder, `python release.py "$HOME\Downloads"` checks the official ZIP offline with Python 3.11+. To package your own local build, use `python release.py --pack PATH_TO_NEW_DIRECTORY`. The tool packages an explicit list of files. Locally built binaries can have different hashes.

## Recovery

Keep the previous complete runtime and launch settings. If a test fails, preserve its diagnostics, wait for active work to finish and restore the previous folder and settings together. A restart clears warm cache state. Follow the [troubleshooting guide](https://strix.lazarev.cloud/TROUBLESHOOTING.html) before repeating an expensive test.
