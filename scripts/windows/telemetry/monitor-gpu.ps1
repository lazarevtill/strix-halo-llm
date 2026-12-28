param([Parameter(Mandatory)][int]$ServerPid,
      [Parameter(Mandatory)][string]$OutputPrefix)
$ErrorActionPreference='Stop'
$target=Get-Process -Id $ServerPid
$exe=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'runtime\telemetry\amd-metrics.exe'))
if (-not (Test-Path -LiteralPath $exe)) { throw 'Build scripts/windows/telemetry/build-amd-metrics.cmd first' }
$prefix=[IO.Path]::GetFullPath($OutputPrefix)
foreach ($extension in @('.csv','.err.log','.json')) {
    if (Test-Path -LiteralPath ($prefix+$extension)) { throw "Refusing to overwrite $prefix$extension" }
}
[IO.Directory]::CreateDirectory((Split-Path $prefix -Parent)) | Out-Null
$monitor=Start-Process -WindowStyle Hidden -FilePath $exe -ArgumentList @('--watch-pid',"$ServerPid") `
    -RedirectStandardOutput ($prefix+'.csv') -RedirectStandardError ($prefix+'.err.log') -PassThru
$metadata=[ordered]@{source='AMD ADLX';scope='adapter-wide';target_pid=$ServerPid;
    target_created=$target.StartTime.ToString('o');collector_pid=$monitor.Id;collector_created=$monitor.StartTime.ToString('o');
    exe=$exe;sha256=(Get-FileHash -Algorithm SHA256 -LiteralPath $exe).Hash;
    interval_target_s=2;csv=($prefix+'.csv');note='Collector exits when the watched process exits; does not terminate that process'}
[IO.File]::WriteAllText(($prefix+'.json'),($metadata|ConvertTo-Json),[Text.UTF8Encoding]::new($false))
[pscustomobject]$metadata
