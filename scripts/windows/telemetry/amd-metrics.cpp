// Read-only ADLX telemetry; no tuning, power, display or driver settings are changed.
#include "SDK/ADLXHelper/Windows/Cpp/ADLXHelper.h"
#include "SDK/Include/IPerformanceMonitoring.h"
#include <chrono>
#include <cstring>
#include <iostream>
#include <thread>
#include <cstdlib>
#include <cerrno>
#include <Windows.h>
using namespace adlx;

int main(int argc, char** argv) {
    HANDLE watched = nullptr;
    if (argc != 1) {
        if (argc != 3 || std::strcmp(argv[1], "--watch-pid")) return 6;
        char* end = nullptr;
        errno = 0;
        unsigned long pid = std::strtoul(argv[2], &end, 10);
        if (errno || !pid || !end || *end || argv[2][0] == '-') return 6;
        watched = OpenProcess(SYNCHRONIZE, FALSE, pid);
        if (!watched) { std::cerr << "Cannot watch process: " << GetLastError(); return 7; }
    }
    ADLXHelper helper;
    ADLX_RESULT status = helper.Initialize();
    if (!ADLX_SUCCEEDED(status)) { std::cerr << "ADLX initialize: " << status; return 1; }
    IADLXPerformanceMonitoringServicesPtr service;
    IADLXGPUListPtr gpus;
    if (!ADLX_SUCCEEDED(helper.GetSystemServices()->GetPerformanceMonitoringServices(&service)) ||
        !ADLX_SUCCEEDED(helper.GetSystemServices()->GetGPUs(&gpus))) return 2;
    IADLXGPUPtr gpu;
    for (adlx_uint i = gpus->Begin(); i != gpus->End(); ++i) {
        IADLXGPUPtr candidate;
        const char* name = nullptr;
        if (ADLX_SUCCEEDED(gpus->At(i, &candidate)) && ADLX_SUCCEEDED(candidate->Name(&name)) &&
            name && std::strstr(name, "8060S")) { gpu = candidate; break; }
    }
    if (!gpu) { std::cerr << "8060S not found"; return 3; }
    std::cout << "unix_ms,adlx_ms,usage_pct,usage_status,clock_mhz,clock_status,vram_clock_mhz,vram_clock_status,temp_c,temp_status,power_w,power_status\n";
    // The process handle refers to this lifetime even if Windows later reuses its PID.
    for (int i = 0; watched ? WaitForSingleObject(watched, 0) == WAIT_TIMEOUT : i < 16; ++i) {
        IADLXGPUMetricsPtr metrics;
        status = service->GetCurrentGPUMetrics(gpu, &metrics);
        if (!ADLX_SUCCEEDED(status)) { std::cerr << "GetCurrentGPUMetrics: " << status; return 4; }
        adlx_int64 stamp = -1;
        adlx_double usage = -1, temperature = -1, power = -1;
        adlx_int clock = -1, vram_clock = -1;
        metrics->TimeStamp(&stamp);
        auto usage_status = metrics->GPUUsage(&usage);
        auto clock_status = metrics->GPUClockSpeed(&clock);
        auto vram_status = metrics->GPUVRAMClockSpeed(&vram_clock);
        auto temp_status = metrics->GPUTemperature(&temperature);
        auto power_status = metrics->GPUPower(&power);
        if (ADLX_SUCCEEDED(usage_status) && (usage < 0 || usage > 100)) return 5;
        auto now = std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::system_clock::now().time_since_epoch()).count();
        std::cout << now << ',' << stamp << ',' << usage << ',' << usage_status << ',' << clock << ',' << clock_status
                  << ',' << vram_clock << ',' << vram_status << ',' << temperature << ',' << temp_status
                  << ',' << power << ',' << power_status << std::endl;
        std::this_thread::sleep_for(std::chrono::seconds(2));
    }
    if (watched) CloseHandle(watched);
}
