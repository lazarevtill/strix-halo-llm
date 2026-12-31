@echo off
rem The pinned shared Windows build does not define the CMake component test target.
setlocal
cd /d "%~dp0.." || exit /b 1
cl /nologo /DGGML_BACKEND_SHARED /DGGML_SHARED /DGGML_USE_CPU /DGGML_USE_VULKAN /DLLAMA_SHARED /DLLAMA_SUBPROCESS /D_CRT_SECURE_NO_WARNINGS /DWIN32 /D_WINDOWS /EHsc /O1 /Gy /Ob2 /DNDEBUG /std:c++17 /MD /utf-8 /bigobj ^
 /Isrc\tools\server /Ibuild\tools\server /Isrc\tools\mtmd /Isrc /Isrc\common /Isrc\vendor /Isrc\include /Isrc\ggml\include /Isrc\tests ^
 src\tests\test-server-component.cpp src\tools\server\server-slot-sched.cpp /Fobuild\ /Febuild\bin\check-component.exe /link /OPT:REF ^
 build\common\llama-common-base.lib build\common\llama-common.lib build\src\llama.lib build\ggml\src\ggml-base.lib build\ggml\src\ggml-cpu.lib build\ggml\src\ggml.lib ^
 build\tools\mtmd\mtmd.lib build\tools\server\server-context.lib build\vendor\cpp-httplib\cpp-httplib.lib build\vendor\hash\vendor-hash.lib build\vendor\wuffs\vendor-wuffs.lib ^
 ws2_32.lib advapi32.lib crypt32.lib bcrypt.lib shell32.lib user32.lib winhttp.lib
if errorlevel 1 exit /b 1
build\bin\check-component.exe
exit /b %errorlevel%
