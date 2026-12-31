# Run in a new PowerShell process. No network requests, downloads or device probes.
$ErrorActionPreference = 'Stop'
$fetch = Join-Path $PSScriptRoot 'fetch-llamacpp.ps1'
$base = 'https://github.com/ggml-org/llama.cpp/releases/download'
$pointerText = "b12345`n"
$zip = @{
    name = 'llama-b12345-bin-win-vulkan-x64.zip'
    browser_download_url = "$base/b12345/llama-b12345-bin-win-vulkan-x64.zip"
    size = 1
    digest = 'sha256:bad'
}
$fixture = @{ tag_name = 'b12345'; assets = @(@{name='win-vulkan-arm64.zip'}, $zip) }

function Invoke-RestMethod($Uri, $Headers) {
    switch ($Uri) {
        'https://api.github.com/repos/ggml-org/llama.cpp/releases/latest' {
            return @{ tag_name='v1.2.3'; assets=@(@{
                name='nightly-tag.txt'; browser_download_url="$base/v1.2.3/nightly-tag.txt"
            }) }
        }
        "$base/v1.2.3/nightly-tag.txt" { return $pointerText }
        'https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/b12345' { return $fixture }
        default { throw 'Unexpected metadata request' }
    }
}
function Invoke-WebRequest($Uri, $OutFile, [switch] $UseBasicParsing) {
    if ($Uri -cne $zip.browser_download_url) { throw 'Unexpected asset request' }
    [IO.File]::WriteAllBytes($OutFile, [byte[]] @(1))
}
function Test-Refusal([string] $Expected, [scriptblock] $Action) {
    try { & $Action } catch {
        if ($_.Exception.Message -eq $Expected) { return }
        throw
    }
    throw "Missing refusal for $Expected"
}

if ((& $fetch -ResolveOnly) -cne 'b12345') { throw 'Failed to follow the stable pointer' }
if ((& $fetch -Build b12345 -ResolveOnly) -cne 'b12345') { throw 'Failed to pin a binary' }
$pointerText = 'b12345/extra'
Test-Refusal 'Invalid binary tag' { & $fetch -ResolveOnly }
$fixture.assets += $zip
Test-Refusal 'Expected one Windows x64 Vulkan ZIP in b12345' { & $fetch -Build b12345 -ResolveOnly }
$fixture.assets = @($zip)
$unused = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
Test-Refusal 'Release SHA-256 mismatch' { & $fetch -Build b12345 -Dest $unused }
if (Test-Path -LiteralPath $unused) { throw 'A bad download touched the destination' }
$zip.browser_download_url = "$base/b12345/unexpected"
Test-Refusal 'Unexpected release asset URL' { & $fetch -Build b12345 -ResolveOnly }
Write-Host 'Windows release checks passed'
