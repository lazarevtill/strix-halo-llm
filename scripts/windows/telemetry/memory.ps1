param([int]$ServerPid, [double]$Created, [string]$OutputFile, [int]$ClientPid)
$ErrorActionPreference='Stop'
$client=Get-Process -Id $ClientPid
if (Test-Path $OutputFile) {throw 'Trace exists'}
$writer = New-Object IO.StreamWriter($OutputFile, $true, (New-Object Text.UTF8Encoding($false)))
try {
    while (-not $client.HasExited) {
        $proc = Get-Process -Id $ServerPid -ErrorAction SilentlyContinue
        if (-not $proc) { break }
        $started = ($proc.StartTime.ToUniversalTime() - [datetime]'1970-01-01').TotalSeconds
        if ([math]::Abs($started - $Created) -gt 0.1) { break }
        $os = Get-CimInstance Win32_OperatingSystem
        $allGpu = @(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUProcessMemory)
        $gpu = @($allGpu |
            Where-Object { $_.Name -like "pid_${ServerPid}_*" } |
            Select-Object Name,DedicatedUsage,SharedUsage,TotalCommitted)
        $otherGpu = @($allGpu |
            Where-Object { $_.Name -notlike "pid_${ServerPid}_*" -and ($_.DedicatedUsage + $_.SharedUsage) -gt 100MB } |
            Select-Object Name,DedicatedUsage,SharedUsage,TotalCommitted)
        $adapters = @(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory |
            Select-Object Name,DedicatedUsage,SharedUsage,TotalCommitted)
        $engineError=$null
        try {
            $engines=@(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine |
                Where-Object { $_.Name -like "pid_${ServerPid}_*" } |
                Select-Object Name,UtilizationPercentage)
        } catch { $engines=@(); $engineError=$_.Exception.Message }
        $paging=$null; $disk=$null; $ioError=$null
        try {
            $paging=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory |
                Select-Object PagesInputPersec,PagesOutputPersec,PageReadsPersec,PageWritesPersec,CommittedBytes
            $disk=Get-CimInstance Win32_PerfFormattedData_PerfDisk_PhysicalDisk |
                Where-Object { $_.Name -eq '_Total' } |
                Select-Object DiskReadBytesPersec,DiskWriteBytesPersec,CurrentDiskQueueLength
        } catch { $ioError=$_.Exception.Message }
        $row = @{other_processes=@($otherGpu | ForEach-Object { if ($_.Name -match '^pid_(\d+)') {Get-Process -Id $Matches[1] -ErrorAction SilentlyContinue | Select-Object Id,ProcessName,StartTime} });time=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()/1000.0;
            pid=$ServerPid;working_set=$proc.WorkingSet64;private_bytes=$proc.PrivateMemorySize64;
            peak_working_set=$proc.PeakWorkingSet64;host_available=[long]$os.FreePhysicalMemory*1024;
            host_visible=[long]$os.TotalVisibleMemorySize*1024;gpu=$gpu;adapters=$adapters;
            other_gpu_allocations_over_100mib=$otherGpu;
            gpu_engines=$engines;gpu_engine_error=$engineError;
            cpu_seconds=$proc.TotalProcessorTime.TotalSeconds;paging=$paging;disk=$disk;io_error=$ioError}
        $writer.WriteLine(($row | ConvertTo-Json -Compress -Depth 5)); $writer.Flush()
        Start-Sleep -Milliseconds 800
    }
} finally { $writer.Dispose() }
