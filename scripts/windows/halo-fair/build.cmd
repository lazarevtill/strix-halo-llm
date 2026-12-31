@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "REV="
set /p "REV="<revision.txt
if not defined REV exit /b 1
set "TARGET="
if "%~1"=="" set "TARGET=base"
if /i "%~1"=="prepare" set "TARGET=base"
if /i "%~1"=="experimental" set "TARGET=experimental"
if /i "%~1"=="gather" set "TARGET=gather"
if /i "%~1"=="serve" set "TARGET=serve"
if /i "%~1"=="multi" set "TARGET=multi"
if not defined TARGET exit /b 2
if "%TARGET%"=="base" if not "%~2"=="" exit /b 2
if "%TARGET%"=="base" set "EXPECTED=a05c8ee62402d390d6ec8764a7ee9b700601031f"
if "%TARGET%"=="experimental" set "EXPECTED=953dfad64d8fd45d02f1f5a41f604222c2a56cb9"
if "%TARGET%"=="gather" set "EXPECTED=08b7996bf08dd9c0659f13f6bd2cb6e2636df612"
if "%TARGET%"=="serve" set "EXPECTED=0a55701fbe13eb5558dc68bf1101a73d53ac09fe"
if "%TARGET%"=="multi" set "EXPECTED=95410dafbdc026f8f97eb388a56e08ab583d867b"
if not "%~2"=="" if /i not "%~2"=="prepare" exit /b 2
if not "%~3"=="" exit /b 2
if exist src goto verify
git init -q src || exit /b 1
git -C src config core.autocrlf false || exit /b 1
git -C src config core.longpaths true || exit /b 1
git -C src fetch --no-tags --depth=1 https://github.com/ggml-org/llama.cpp.git "%REV%" || exit /b 1
git -C src checkout --detach FETCH_HEAD || exit /b 1
git -C src apply --index --whitespace=error-all ../01-base.patch || exit /b 1
git -C src apply --index --whitespace=error-all ../02-fair.patch || exit /b 1

if "%TARGET%"=="base" goto verify
git -C src apply --index --whitespace=error-all ../experimental/03-prefix.patch || exit /b 1
git -C src apply --index --whitespace=error-all ../experimental/04-vulkan.patch || exit /b 1
if "%TARGET%"=="experimental" goto verify
git -C src apply --index --whitespace=error-all ../experimental/bench/gather/indexer.patch || exit /b 1
git -C src apply --index --whitespace=error-all ../experimental/bench/compact/compact.patch || exit /b 1
git -C src apply --index --whitespace=error-all ../experimental/bench/gather-guard/gather-guard.patch || exit /b 1
if "%TARGET%"=="gather" goto verify
git -C src apply --index --whitespace=error-all ../experimental/bench/scheduler/serving.patch || exit /b 1
if "%TARGET%"=="serve" goto verify
git -C src apply --index --whitespace=error-all ../experimental/bench/scheduler/multi/multi-prefill.patch || exit /b 1

:verify
if not exist src\.git goto mismatch
set "UPSTREAM="
set "PATCHED="
for /f %%i in ('git -C src rev-parse HEAD') do set "UPSTREAM=%%i"
for /f %%i in ('git -C src write-tree') do set "PATCHED=%%i"
if not "%UPSTREAM%"=="%REV%" goto mismatch
if not "%PATCHED%"=="%EXPECTED%" goto mismatch
git -C src -c core.longpaths=true diff --quiet || goto mismatch
echo Verified upstream revision and patched source tree.
if /i "%~1"=="prepare" exit /b 0
if /i "%~2"=="prepare" exit /b 0

where cl.exe >nul 2>&1
if not errorlevel 1 goto compile
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 1
:compile
if not defined VULKAN_SDK set "VULKAN_SDK=C:\VulkanSDK\1.4.350.0"
if not defined CMAKE_BUILD_PARALLEL_LEVEL set "CMAKE_BUILD_PARALLEL_LEVEL=7"
set "BUILD_LABEL=fa786e7e-halo-uma"
if "%TARGET%"=="multi" set "BUILD_LABEL=fa786e7e-halo-multi"
cmake -S src -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_VULKAN=ON -DGGML_NATIVE=ON -DLLAMA_BUILD_TESTS=ON -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_OPENSSL=OFF -DCMAKE_C_COMPILER=cl -DCMAKE_CXX_COMPILER=cl -DLLAMA_BUILD_NUMBER=13733 -DLLAMA_BUILD_COMMIT=%BUILD_LABEL% -DLLAMA_BUILD_UI=OFF
if errorlevel 1 exit /b 1
cmake --build build --target llama-server llama-bench test-backend-ops
if errorlevel 1 exit /b 1
if "%TARGET%"=="base" exit /b 0
call experimental\check.cmd || exit /b 1
if "%TARGET%"=="multi" goto multi
if not "%TARGET%"=="serve" exit /b 0
python -B experimental\bench\scheduler\policy.py src build\policy.cpp || exit /b 1
cl /nologo /std:c++17 /EHsc /O2 /utf-8 build\policy.cpp /Fobuild\policy.obj /Febuild\bin\check-policy.exe || exit /b 1
build\bin\check-policy.exe
exit /b %errorlevel%

:multi
python -B experimental\bench\scheduler\multi\check.py src build\multi-check.cpp || exit /b 1
cl /nologo /std:c++17 /EHsc /O2 /utf-8 build\multi-check.cpp /Fobuild\multi-check.obj /Febuild\bin\check-multi.exe || exit /b 1
build\bin\check-multi.exe
exit /b %errorlevel%

:mismatch
echo Existing src does not match the pinned patched checkout. Use a fresh folder. 1>&2
exit /b 1
