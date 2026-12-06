// Ponyta Media Player - motor nativo del Gaming Mode
// Kimera Studio - Licencia GPL-3.0
// Medidor de rendimiento y temperaturas para el panel opcional del Gaming Mode.
// Solo mide cuando la interfaz lo pide (pg_perf) y suelta todo con pg_perf_stop.
//  - NVIDIA: NVML (nvml.dll del controlador, cargada en tiempo de ejecucion)
//  - Cualquier grafica: uso del motor 3D (contadores de Windows) y memoria de video de Ponyta (DXGI)
//  - CPU y RAM: del sistema y de Ponyta
#include "pg_internal.h"

#include <dxgi1_6.h>
#include <pdh.h>
#include <pdhmsg.h>
#include <psapi.h>
#include <wrl/client.h>

#include <cstdio>
#include <map>
#include <mutex>
#include <string>
#include <vector>


using Microsoft::WRL::ComPtr;

namespace {

// --- NVML minimo (solo lo que usamos) ---
typedef int nvmlReturn_t;
typedef struct nvmlDevice_st* nvmlDevice_t;
struct nvmlUtilization_t { unsigned int gpu, memory; };
struct nvmlMemory_t { unsigned long long total, free, used; };

struct Nvml {
    HMODULE dll = nullptr;
    nvmlDevice_t dev = nullptr;
    std::string name;
    nvmlReturn_t (*init)() = nullptr;
    nvmlReturn_t (*shutdown)() = nullptr;
    nvmlReturn_t (*handle)(unsigned int, nvmlDevice_t*) = nullptr;
    nvmlReturn_t (*get_name)(nvmlDevice_t, char*, unsigned int) = nullptr;
    nvmlReturn_t (*temp)(nvmlDevice_t, int, unsigned int*) = nullptr;
    nvmlReturn_t (*power)(nvmlDevice_t, unsigned int*) = nullptr;
    nvmlReturn_t (*power_limit)(nvmlDevice_t, unsigned int*) = nullptr;
    nvmlReturn_t (*util)(nvmlDevice_t, nvmlUtilization_t*) = nullptr;
    nvmlReturn_t (*mem)(nvmlDevice_t, nvmlMemory_t*) = nullptr;
    nvmlReturn_t (*clock)(nvmlDevice_t, int, unsigned int*) = nullptr;
    nvmlReturn_t (*fan)(nvmlDevice_t, unsigned int*) = nullptr;

    template <class F> bool sym(F& f, const char* n) {
        f = reinterpret_cast<F>(GetProcAddress(dll, n));
        return f != nullptr;
    }
    bool open() {
        dll = LoadLibraryExW(L"nvml.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
        if (!dll) return false;
        bool ok = sym(init, "nvmlInit_v2") && sym(shutdown, "nvmlShutdown") &&
                  sym(handle, "nvmlDeviceGetHandleByIndex_v2") && sym(get_name, "nvmlDeviceGetName") &&
                  sym(temp, "nvmlDeviceGetTemperature") && sym(power, "nvmlDeviceGetPowerUsage") &&
                  sym(util, "nvmlDeviceGetUtilizationRates") && sym(mem, "nvmlDeviceGetMemoryInfo") &&
                  sym(clock, "nvmlDeviceGetClockInfo");
        sym(power_limit, "nvmlDeviceGetEnforcedPowerLimit");
        sym(fan, "nvmlDeviceGetFanSpeed");
        if (!ok || init() != 0) {
            FreeLibrary(dll);
            dll = nullptr;
            return false;
        }
        if (handle(0, &dev) != 0) {
            close();
            return false;
        }
        char n[96] = {};
        if (get_name(dev, n, sizeof(n)) == 0) name = n;
        return true;
    }
    void close() {
        if (dll) {
            shutdown();
            FreeLibrary(dll);
        }
        dll = nullptr;
        dev = nullptr;
    }
};

struct Meter {
    bool started = false;
    Nvml nv;
    bool nv_ok = false;
    PDH_HQUERY q = nullptr;
    PDH_HCOUNTER c3d = nullptr;
    bool pdh_primed = false;
    ComPtr<IDXGIAdapter3> adapter;
    std::string adapter_name;
    unsigned long long sys_idle = 0, sys_kernel = 0, sys_user = 0;
    unsigned long long proc_time = 0, proc_wall = 0;
    DWORD pid = 0;
    int ncpu = 1;

    void start() {
        pid = GetCurrentProcessId();
        SYSTEM_INFO si;
        GetSystemInfo(&si);
        ncpu = std::max<int>(1, (int)si.dwNumberOfProcessors);
        nv_ok = nv.open();
        if (PdhOpenQueryW(nullptr, 0, &q) == ERROR_SUCCESS) {
            if (PdhAddEnglishCounterW(q, L"\\GPU Engine(*engtype_3D)\\Utilization Percentage", 0, &c3d) != ERROR_SUCCESS)
                c3d = nullptr;
        }
        ComPtr<IDXGIFactory6> f;
        if (SUCCEEDED(CreateDXGIFactory1(IID_PPV_ARGS(&f)))) {
            ComPtr<IDXGIAdapter1> a;
            if (SUCCEEDED(f->EnumAdapterByGpuPreference(0, DXGI_GPU_PREFERENCE_HIGH_PERFORMANCE, IID_PPV_ARGS(&a)))) {
                a.As(&adapter);
                DXGI_ADAPTER_DESC1 d;
                if (SUCCEEDED(a->GetDesc1(&d))) {
                    char n[128] = {};
                    WideCharToMultiByte(CP_UTF8, 0, d.Description, -1, n, sizeof(n) - 1, nullptr, nullptr);
                    adapter_name = n;
                }
            }
        }
        started = true;
        pg_log("perf: medidor encendido (NVML %s)", nv_ok ? "si" : "no");
    }

    void stop() {
        if (!started) return;
        nv.close();
        nv_ok = false;
        if (q) PdhCloseQuery(q);
        q = nullptr;
        c3d = nullptr;
        pdh_primed = false;
        adapter.Reset();
        sys_idle = sys_kernel = sys_user = proc_time = proc_wall = 0;
        started = false;
        pg_log("perf: medidor apagado");
    }

    static unsigned long long ft(const FILETIME& f) {
        return ((unsigned long long)f.dwHighDateTime << 32) | f.dwLowDateTime;
    }

    // Uso del motor 3D: total (el adaptador mas ocupado) y el de Ponyta
    void gpu3d(double& total, double& self) {
        total = self = -1;
        if (!q || !c3d) return;
        if (PdhCollectQueryData(q) != ERROR_SUCCESS) return;
        if (!pdh_primed) {   // el primer dato de un contador de porcentaje no vale
            pdh_primed = true;
            return;
        }
        DWORD bytes = 0, count = 0;
        PdhGetFormattedCounterArrayW(c3d, PDH_FMT_DOUBLE, &bytes, &count, nullptr);
        if (!bytes) return;
        std::vector<unsigned char> buf(bytes);
        auto* items = reinterpret_cast<PDH_FMT_COUNTERVALUE_ITEM_W*>(buf.data());
        if (PdhGetFormattedCounterArrayW(c3d, PDH_FMT_DOUBLE, &bytes, &count, items) != ERROR_SUCCESS) return;
        std::map<std::wstring, double> per_luid;
        const std::wstring me = L"pid_" + std::to_wstring(pid) + L"_";
        double mine = 0;
        for (DWORD i = 0; i < count; ++i) {
            if (items[i].FmtValue.CStatus != PDH_CSTATUS_VALID_DATA && items[i].FmtValue.CStatus != PDH_CSTATUS_NEW_DATA)
                continue;
            std::wstring n = items[i].szName;
            double v = items[i].FmtValue.doubleValue;
            size_t l = n.find(L"luid_");
            size_t e = n.find(L"_phys");
            per_luid[l == std::wstring::npos ? L"" : n.substr(l, e == std::wstring::npos ? 24 : e - l)] += v;
            if (n.compare(0, me.size(), me) == 0) mine += v;
        }
        total = 0;
        for (auto& kv : per_luid) total = std::max(total, kv.second);
        total = std::min(total, 100.0);
        self = std::min(mine, 100.0);
    }

    std::string sample() {
        if (!started) start();
        char tmp[160];
        std::string j = "{";
        auto add = [&](const char* k, double v, const char* fmt = "%.1f") {
            j += "\"";
            j += k;
            j += "\":";
            snprintf(tmp, sizeof(tmp), fmt, v);
            j += tmp;
            j += ",";
        };
        auto esc = [](const std::string& s) {
            std::string o;
            for (char c : s)
                if (c != '"' && c != '\\' && (unsigned char)c >= 32) o += c;
            return o;
        };

        // Grafica NVIDIA
        j += "\"nvml\":";
        j += nv_ok ? "true," : "false,";
        j += "\"gpu_name\":\"" + esc(nv_ok && !nv.name.empty() ? nv.name : adapter_name) + "\",";
        double t = -1, pw = -1, pl = -1, gu = -1, vu = -1, vt = -1, clk = -1, fan = -1;
        if (nv_ok) {
            unsigned int u = 0;
            if (nv.temp(nv.dev, 0, &u) == 0) t = u;
            if (nv.power(nv.dev, &u) == 0) pw = u / 1000.0;
            if (nv.power_limit && nv.power_limit(nv.dev, &u) == 0) pl = u / 1000.0;
            nvmlUtilization_t ut{};
            if (nv.util(nv.dev, &ut) == 0) gu = ut.gpu;
            nvmlMemory_t m{};
            if (nv.mem(nv.dev, &m) == 0) {
                vu = m.used / 1048576.0;
                vt = m.total / 1048576.0;
            }
            if (nv.clock(nv.dev, 0, &u) == 0) clk = u;
            if (nv.fan && nv.fan(nv.dev, &u) == 0) fan = u;   // los portatiles no la reportan
        }
        add("gpu_temp", t, "%.0f");
        add("gpu_power_w", pw);
        add("gpu_power_limit_w", pl);
        add("gpu_util", gu, "%.0f");
        add("vram_used_mb", vu, "%.0f");
        add("vram_total_mb", vt, "%.0f");
        add("gpu_clock_mhz", clk, "%.0f");
        add("gpu_fan", fan, "%.0f");

        // Cualquier grafica: motor 3D y memoria de video de Ponyta
        double g3, g3s;
        gpu3d(g3, g3s);
        add("gpu3d", g3);
        add("gpu3d_self", g3s);
        double vself = -1;
        if (adapter) {
            DXGI_QUERY_VIDEO_MEMORY_INFO mi{};
            if (SUCCEEDED(adapter->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &mi)))
                vself = mi.CurrentUsage / 1048576.0;
        }
        add("vram_self_mb", vself, "%.0f");

        // CPU del sistema y de Ponyta
        double cpu = -1, cpu_self = -1;
        FILETIME fi, fk, fu, fc, fe, pk, pu, now;
        if (GetSystemTimes(&fi, &fk, &fu)) {
            unsigned long long i = ft(fi), k = ft(fk), u = ft(fu);
            if (sys_kernel) {
                unsigned long long di = i - sys_idle, dt = (k - sys_kernel) + (u - sys_user);
                if (dt) cpu = 100.0 * (double)(dt - di) / dt;
            }
            sys_idle = i;
            sys_kernel = k;
            sys_user = u;
        }
        GetSystemTimeAsFileTime(&now);
        if (GetProcessTimes(GetCurrentProcess(), &fc, &fe, &pk, &pu)) {
            unsigned long long p = ft(pk) + ft(pu), w = ft(now);
            if (proc_wall && w > proc_wall) cpu_self = 100.0 * (double)(p - proc_time) / ((w - proc_wall) * (double)ncpu);
            proc_time = p;
            proc_wall = w;
        }
        add("cpu", cpu);
        add("cpu_self", cpu_self);

        // Memoria
        PROCESS_MEMORY_COUNTERS_EX pm{};
        double ram_self = -1;
        if (GetProcessMemoryInfo(GetCurrentProcess(), (PROCESS_MEMORY_COUNTERS*)&pm, sizeof(pm)))
            ram_self = pm.PrivateUsage / 1048576.0;
        add("ram_self_mb", ram_self, "%.0f");
        MEMORYSTATUSEX ms{sizeof(ms)};
        double ram = -1;
        if (GlobalMemoryStatusEx(&ms)) ram = ms.dwMemoryLoad;
        add("ram_used_pct", ram, "%.0f");
        add("cpus", ncpu, "%.0f");
        j.back() = '}';
        return j;
    }
};

std::mutex g_perf_mtx;
Meter g_meter;

}  // namespace

PG_API int pg_perf(char* buf, int size) {
    std::string j;
    {
        std::lock_guard<std::mutex> lk(g_perf_mtx);
        j = g_meter.sample();
    }
    int need = (int)j.size() + 1;
    if (buf && size >= need) memcpy(buf, j.c_str(), need);
    else if (buf && size > 0) buf[0] = 0;
    return need;
}

PG_API void pg_perf_stop() {
    std::lock_guard<std::mutex> lk(g_perf_mtx);
    g_meter.stop();
}
