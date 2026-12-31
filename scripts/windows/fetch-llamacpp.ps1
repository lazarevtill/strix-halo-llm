<#
.SYNOPSIS
  Fetch an upstream Windows x64 Vulkan build of llama.cpp.
.DESCRIPTION
  Some stable releases point to a numbered binary build through
  nightly-tag.txt. Use -ResolveOnly to get the corresponding tag.
.PARAMETER Build
  A release tag or 'latest' for the latest stable GitHub release.
.PARAMETER Dest
  Defaults to engines\llama.cpp\<Build> under the checkout.
.PARAMETER Force
  Replace existing binaries. Only use this in a dedicated engine directory.
.PARAMETER ResolveOnly
  Return the binary tag without writing files or running the server.
.EXAMPLE
  $tag = .\scripts\windows\fetch-llamacpp.ps1 -ResolveOnly
  .\scripts\windows\fetch-llamacpp.ps1 -Build $tag
#>
[CmdletBinding()]
param(
    [ValidatePattern('\A[a-zA-Z0-9][a-zA-Z0-9._+-]*\z')]
    [string] $Build = 'latest',
    [string] $Dest,
    [switch] $Force,
    [switch] $ResolveOnly
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$releases = 'https://api.github.com/repos/ggml-org/llama.cpp/releases'
$downloads = 'https://github.com/ggml-org/llama.cpp/releases/download'
$headers = @{ 'User-Agent' = 'strix-halo-llm' }
$api = if ($Build -eq 'latest') { "$releases/latest" } else { "$releases/tags/$Build" }
$rel = Invoke-RestMethod -Uri $api -Headers $headers
if ($Build -ne 'latest' -and $rel.tag_name -cne $Build) { throw 'Unexpected release tag' }

$pointer = @($rel.assets | Where-Object name -CEQ 'nightly-tag.txt')
if ($pointer.Count) {
    $tag = $rel.tag_name
    if ($pointer.Count -ne 1 -or $tag -cnotmatch '\Av[0-9]+\.[0-9]+\.[0-9]+\z' -or
        $pointer[0].browser_download_url -cne "$downloads/$tag/nightly-tag.txt") {
        throw 'Unexpected release pointer'
    }
    $binary = (Invoke-RestMethod -Uri "$downloads/$tag/nightly-tag.txt" -Headers $headers).Trim()
    if ($binary -cnotmatch '\Ab[0-9]+\z') { throw 'Invalid binary tag' }
    Write-Host "$tag -> $binary" -ForegroundColor DarkGray
    $rel = Invoke-RestMethod -Uri "$releases/tags/$binary" -Headers $headers
    if ($rel.tag_name -cne $binary) { throw 'Unexpected binary release' }
}

$assets = @($rel.assets | Where-Object { $_.name -match '\A[a-z0-9._+-]*win-vulkan-x64\.zip\z' })
if ($assets.Count -ne 1) { throw "Expected one Windows x64 Vulkan ZIP in $($rel.tag_name)" }
$asset = $assets[0]
if ($rel.tag_name -cnotmatch '\A[a-zA-Z0-9][a-zA-Z0-9._+-]*\z' -or
    $asset.browser_download_url -cne "$downloads/$($rel.tag_name)/$($asset.name)") {
    throw 'Unexpected release asset URL'
}
if ($ResolveOnly) { return $rel.tag_name }

. (Join-Path $PSScriptRoot 'paths.ps1')
if (-not $Dest) { $Dest = Join-Path $StrixRoot "engines\llama.cpp\$Build" }
elseif (-not [IO.Path]::IsPathRooted($Dest)) { $Dest = Join-Path $StrixRoot $Dest }
if ((Test-Path -LiteralPath (Join-Path $Dest 'llama-server.exe')) -and -not $Force) {
    Write-Warning "Keeping existing files in $Dest. Use -Build $($rel.tag_name) in a fresh directory to pin a release."
    return
}

Write-Host ("Downloading {0} ({1:N1} MB)" -f $asset.name, ($asset.size / 1MB))
$tmp = Join-Path $env:TEMP ("llama-" + [guid]::NewGuid() + ".zip")
$stage = $tmp + '.unpack'
try {
    Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $tmp -UseBasicParsing
    if ((Get-Item -LiteralPath $tmp).Length -ne $asset.size) { throw 'Incomplete release download' }
    if ($asset.digest) {
        if ("sha256:$((Get-FileHash -LiteralPath $tmp -Algorithm SHA256).Hash)" -ne $asset.digest) {
            throw 'Release SHA-256 mismatch'
        }
    } else {
        Write-Warning 'GitHub provides no digest for this asset. Only the byte count was checked.'
    }
    Expand-Archive -LiteralPath $tmp -DestinationPath $stage
    $found = @(Get-ChildItem -LiteralPath $stage -File -Recurse -Filter 'llama-server.exe')
    if ($found.Count -ne 1) { throw 'Expected exactly one llama-server.exe in the archive' }
    $source = $found[0].DirectoryName
    $files = @(Get-ChildItem -LiteralPath $source -File)
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    $old = @(Get-ChildItem -LiteralPath $Dest -File | Where-Object { $_.Extension -in '.exe', '.dll' })
    if ($old.Count -and (-not $Force -or $old.Name -notcontains 'llama-server.exe')) {
        throw 'Choose a fresh engine directory to avoid mixing unrelated binaries'
    }
    $files | Copy-Item -Destination $Dest -Force
    # Remove obsolete engine DLLs only after the new archive has passed verification.
    $old | Where-Object { $files.Name -notcontains $_.Name -and $_.Name -match '^(llama|ggml)([.-]|$)' } | Remove-Item -Force
} finally {
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force }
    if (Test-Path -LiteralPath $stage) {
        $created = Get-Item -LiteralPath $stage
        if ($created.FullName -ne [IO.Path]::GetFullPath($stage) -or
            ($created.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Unexpected temporary unpack path'
        }
        Remove-Item -LiteralPath $created.FullName -Recurse -Force
    }
}
Write-Host "Installed llama.cpp $($rel.tag_name) in $Dest" -ForegroundColor Green
Write-Host "Check the installed executable with --version and --list-devices."
