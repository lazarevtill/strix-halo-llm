---
layout: guide
order: 1
section: Start
platform: Windows · Vulkan
title: "Start a Windows Vulkan server"
description: "Download a Windows build, bind to loopback and verify a complete API request."
keywords: "install setup powershell windows vulkan 8060s gfx1151 llama-server --list-devices health 8080"
---

# Start a Windows Vulkan server

For the custom kernels and four-slot launcher, use [Halo Fair for Windows](BUILD.md). It includes the modified scheduler, the prebuilt Vulkan DLL and instructions for compiling from source. Continue here for a standard upstream installation.

Use Windows PowerShell 5.1 from the repository root. You need a working Vulkan driver, one compatible local weight file with all its shards, and an unused port. Keep the file path private. These commands use a standalone upstream binary.

## 1. Check the port and get a build

```powershell
$port = 8080
if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
    throw 'Port in use. Check the owner or select another port.'
}
$build = .\scripts\windows\fetch-llamacpp.ps1 -Build latest -ResolveOnly
.\scripts\windows\fetch-llamacpp.ps1 -Build $build
$server = (Resolve-Path ".\engines\llama.cpp\$build\llama-server.exe").Path
& $server --version
& $server --list-devices
& $server --help | Select-String 'kv-unified|cache-type|flash-attn|spec-type|slots'
```

The [fetcher](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/windows/fetch-llamacpp.ps1) downloads a Windows x64 Vulkan asset. The latest stable release can point to a numbered binary build through `nightly-tag.txt`. Use `-ResolveOnly` to print the binary tag without installing it. Keep that tag for repeat runs. The download checks the byte count and verifies SHA-256 when GitHub provides a digest. An existing directory containing the executable is reused. Give each build its own directory.

**Stop if the expected Vulkan device is absent.** Check the driver, the selected executable and the libraries beside it. If the machine has several adapters, choose the one listed by your build. A low Windows utilization reading does not identify the backend.

## 2. Launch one small session

Use a private path to the main input file. The engine must support the file format and chat template. Confirm the flags in the installed help first.

```powershell
$weights = (Resolve-Path -LiteralPath (Read-Host 'Local weight file')).Path
& $server -m $weights --host 127.0.0.1 --port $port -ngl 999 -c 8192 -np 1 -b 512 -ub 256 -fa on
```

Keep this terminal open. Inspect the startup lines for the device, offloaded layers, actual cache allocation and listening address. The layer count requests GPU offload. The log tells you what actually happened.

If allocation fails, keep a copy of the error and follow the [memory checks](OPTIMIZATION.md). Avoid replacing a working service while diagnosing this one. The older standalone wrapper can stop other servers and listen on all interfaces. Read the [launcher guide](https://github.com/lazarevtill/strix-halo-llm/blob/main/scripts/README.md) before using it.

## 3. Send a first request

Open a second PowerShell terminal. Match the port above. These checks assume a direct local endpoint without authentication. Use your configured credentials with a protected gateway.

```powershell
$base = 'http://127.0.0.1:8080'
if ((Invoke-RestMethod "$base/health").status -ne 'ok') { throw 'Server not ready' }
$route = (Invoke-RestMethod "$base/v1/models").data[0].id
$body = @{
    model = $route
    messages = @(@{role = 'user'; content = 'What is 17 times 23? Reply with the number.'})
    max_tokens = 256
    stream = $false
} | ConvertTo-Json -Depth 6
$reply = Invoke-RestMethod "$base/v1/chat/completions" -Method Post -ContentType 'application/json' -Body $body
$reply.choices[0].finish_reason
$reply.choices[0].message.content
```

Expect a completed answer containing **391**. If the reason is `length`, inspect the output and reasoning budget. If the message is empty, inspect the response shape privately. HTTP success alone says little about the answer.

## 4. Expand one setting at a time

Check [two-client sizing](MULTI-USER.md), then [connect a coding client](CLIENTS.md). Before timing a run, set up [ADLX and Windows monitoring](GPU-MONITORING.md). To stop your own foreground trial, wait for its requests to finish and press Ctrl+C in that terminal. Keep the prior launch command for rollback.

The [upstream server reference](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) follows the main branch. Use local help for the binary you installed.
