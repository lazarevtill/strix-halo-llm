@echo off
setlocal
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 1
set "METRICS_ROOT=%~dp0."
if not exist "%METRICS_ROOT%\runtime\telemetry" mkdir "%METRICS_ROOT%\runtime\telemetry"
pushd "%METRICS_ROOT%\runtime\telemetry"
cl /nologo /EHsc /O2 /std:c++17 /I"%METRICS_ROOT%\runtime\adlx-sdk" "%METRICS_ROOT%\amd-metrics.cpp" "%METRICS_ROOT%\runtime\adlx-sdk\SDK\ADLXHelper\Windows\Cpp\ADLXHelper.cpp" "%METRICS_ROOT%\runtime\adlx-sdk\SDK\Platform\Windows\WinAPIs.cpp" /Fe:amd-metrics.exe
set "METRICS_EXIT=%errorlevel%"
popd
exit /b %METRICS_EXIT%
