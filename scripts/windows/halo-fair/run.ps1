# Start a foreground loopback server from the release ZIP or a local build.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string] $Model,
    [ValidateRange(1,4)][int] $Slots = 4,
    [ValidateRange(1024,1048576)][int] $Context = 1048576,
    [ValidateRange(1,65535)][int] $Port = 8080,
    [switch] $Preview
)
$ErrorActionPreference = 'Stop'
$file = Get-Item -LiteralPath $Model
if ($file.PSIsContainer -or $file.Length -eq 0) { throw 'Specify a nonempty local weight file.' }
$bin = Join-Path $PSScriptRoot 'bin'
if (-not (Test-Path -LiteralPath $bin)) { $bin = Join-Path $PSScriptRoot 'build\bin' }
foreach ($name in 'llama-server.exe','llama-server-impl.dll','ggml-vulkan.dll') {
    if (-not (Test-Path -LiteralPath (Join-Path $bin $name) -PathType Leaf)) {
        throw "Missing $name. Extract the complete Windows ZIP or run build.cmd."
    }
}
$profileData = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'parallel.json') | ConvertFrom-Json
$flags = [string[]]$profileData.args
$limits = @{ '-c' = $Slots * $Context; '-np' = $Slots; '--kv-unified-per-slot' = $Context }
foreach ($key in $limits.Keys) {
    $index = [array]::IndexOf($flags, $key)
    if ($index -lt 0 -or $index + 1 -ge $flags.Length) { throw "Profile is missing $key" }
    $flags[$index + 1] = [string]$limits[$key]
}
$flags += @('--host', '127.0.0.1', '--port', "$Port", '-ngl', '999')
if ($Preview) {
    $profileData.env | ConvertTo-Json -Compress
    Write-Output ("llama-server.exe -m <private-file> " + ($flags -join ' '))
    return
}
if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains $Port) {
    throw "Port $Port is already in use. Choose a free port with -Port."
}
$previous = @{}
try {
    foreach ($setting in $profileData.env.PSObject.Properties) {
        $previous[$setting.Name] = [Environment]::GetEnvironmentVariable($setting.Name, 'Process')
        [Environment]::SetEnvironmentVariable($setting.Name, $setting.Value, 'Process')
    }
    & (Join-Path $bin 'llama-server.exe') -m $file.FullName @flags
    if ($LASTEXITCODE -ne 0) { throw "llama-server exited with code $LASTEXITCODE" }
} finally {
    foreach ($key in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($key, $previous[$key], 'Process')
    }
}
