# Offline only. Parse launchers without dot-sourcing or executing them.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
foreach ($name in 'run-solo','bench-big','bench-spec','bench-parallel') {
    $path = Join-Path $root "scripts\windows\$name.ps1"
    $tokens = $null
    $errors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($path, [ref]$tokens, [ref]$errors)
    if ($errors.Count -gt 0) { throw "$name failed to parse. $($errors[0].Message)" }
}
Write-Output 'Windows launchers parsed. Checking shared scoring rules offline.'
python -IB -X utf8 (Join-Path $root 'evals\test-rescore.py')
exit $LASTEXITCODE
