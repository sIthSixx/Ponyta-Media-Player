// API en C del motor del Gaming Mode (la usa Ponyta desde Python con ctypes).
// Kimera Studio - Licencia GPL-3.0
#include "pg_internal.h"

#include <mfapi.h>
#include <cstdarg>
#include <cstdio>
#include <deque>

// ----------------------------------------------------------------------------- utilidades
namespace {
std::mutex g_log_mutex;
std::deque<std::string> g_log;
}

void pg_log(const char* fmt, ...) {
    char buf[1024];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    std::lock_guard<std::mutex> lock(g_log_mutex);
    g_log.emplace_back(buf);
    if (g_log.size() > 200) g_log.pop_front();
    OutputDebugStringA(buf);
    OutputDebugStringA("\n");
}

std::string to_utf8(const std::wstring& w) {
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    std::string s((size_t)n, '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), s.data(), n, nullptr, nullptr);
    return s;
}

std::wstring from_utf8(const char* s) {
    if (!s || !*s) return {};
    int n = MultiByteToWideChar(CP_UTF8, 0, s, -1, nullptr, 0);
    std::wstring w((size_t)n, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s, -1, w.data(), n);
    if (!w.empty() && w.back() == L'\0') w.pop_back();
    return w;
}

std::string json_escape(const std::string& s) {
    std::string o;
    for (char c : s) {
        switch (c) {
            case '"': o += "\\\""; break;
            case '\\': o += "\\\\"; break;
            case '\n': o += "\\n"; break;
            case '\r': break;
            case '\t': o += "\\t"; break;
            default:
                if ((unsigned char)c < 0x20) { char b[8]; snprintf(b, sizeof(b), "\\u%04x", c); o += b; }
                else o += c;
        }
    }
    return o;
}

int64_t qpc_now() {
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    return t.QuadPart;
}

double qpc_ms(int64_t ticks) {
    static LARGE_INTEGER f = [] { LARGE_INTEGER x; QueryPerformanceFrequency(&x); return x; }();
    return ticks * 1000.0 / (double)f.QuadPart;
}

// ----------------------------------------------------------------------------- estado global
namespace {
std::mutex g_mutex;
FrameMailbox* g_box = nullptr;
Capture* g_capture = nullptr;
Renderer* g_renderer = nullptr;
AudioPassthrough* g_audio = nullptr;
RenderOptions g_opts;
std::string g_error;
std::string g_device_json = "null";
int64_t g_started = 0;

int copy_out(const std::string& s, char* buf, int size) {
    if (buf && size > 0) {
        int n = (int)std::min<size_t>(s.size(), (size_t)size - 1);
        memcpy(buf, s.data(), (size_t)n);
        buf[n] = '\0';
    }
    return (int)s.size() + 1;
}

// Las llamadas COM/MF se hacen en un hilo propio (MTA) para no depender del hilo de Qt.
template <class F> void in_mta(F&& f) {
    std::thread t([&] {
        CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        MFStartup(MF_VERSION, MFSTARTUP_LITE);
        f();
        MFShutdown();
        CoUninitialize();
    });
    t.join();
}

void stop_all() {
    if (g_audio) { g_audio->stop(); delete g_audio; g_audio = nullptr; }
    if (g_capture) { g_capture->stop(); delete g_capture; g_capture = nullptr; }
    if (g_renderer) { g_renderer->stop(); delete g_renderer; g_renderer = nullptr; }
    delete g_box;
    g_box = nullptr;
}
}  // namespace

// ----------------------------------------------------------------------------- API
PG_API int pg_version() { return 1; }

// JSON con las capturadoras detectadas, la mejor primero. Devuelve el tamano necesario.
PG_API int pg_enumerate(char* buf, int size, int probe_formats) {
    std::string json;
    in_mta([&] { json = devices_to_json(enumerate_devices(probe_formats != 0)); });
    return copy_out(json, buf, size);
}

// Puntua un dispositivo ficticio (para las pruebas de la deteccion automatica).
PG_API int pg_score(const char* name, const char* symlink, int height, double fps, int has_audio) {
    DeviceInfo d;
    d.name = from_utf8(name);
    d.symlink = from_utf8(symlink);
    d.best.height = height;
    d.best.width = height * 16 / 9;
    d.best.fps = fps;
    if (has_audio) d.audio_id = L"x";
    return score_device(d);
}

// Arranca el Gaming Mode en la ventana `hwnd`.
//   device: "" = elegir sola la mejor capturadora; "test:pattern" = patron de prueba; o el symlink.
// Devuelve 0 si arranca, -1 si no hay capturadora, -2 si fallo otra cosa (ver pg_last_error).
PG_API int pg_start(HWND hwnd, const char* device, int max_height, int with_audio) {
    std::lock_guard<std::mutex> lock(g_mutex);
    stop_all();
    g_error.clear();
    std::wstring symlink = from_utf8(device), name, audio_id, audio_name;
    if (symlink == L"test:pattern") {
        name = L"Patrón de prueba";
        g_device_json = "null";
    } else {
        std::vector<DeviceInfo> devs;
        in_mta([&] { devs = enumerate_devices(true); });
        const DeviceInfo* pick = nullptr;
        for (auto& d : devs) {
            if (symlink.empty() ? d.score >= kAutoSelectScore : _wcsicmp(d.symlink.c_str(), symlink.c_str()) == 0) {
                pick = &d;
                break;
            }
        }
        if (!pick) {
            g_error = symlink.empty() ? "No se encontró ninguna capturadora" : "La capturadora elegida no está conectada";
            pg_log("%s", g_error.c_str());
            return -1;
        }
        symlink = pick->symlink;
        name = pick->name;
        audio_id = pick->audio_id;
        audio_name = pick->audio_name;
        g_device_json = devices_to_json({*pick});
        pg_log("capturadora elegida: %s (puntos %d)", to_utf8(name).c_str(), pick->score);
    }
    g_box = new FrameMailbox();
    g_renderer = new Renderer();
    g_capture = new Capture();
    g_audio = new AudioPassthrough();
    g_renderer->start(hwnd, g_box, &g_opts);
    g_capture->start(symlink, name, max_height, g_box);
    if (with_audio && !audio_id.empty()) g_audio->start(audio_id, audio_name);
    g_started = qpc_now();
    return 0;
}

PG_API void pg_stop() {
    std::lock_guard<std::mutex> lock(g_mutex);
    stop_all();
}

PG_API void pg_resize(int w, int h) {
    std::lock_guard<std::mutex> lock(g_mutex);
    if (g_renderer) g_renderer->resize(w, h);
}

// Opciones: range (0 auto, 1 limitado, 2 completo), matrix (0 auto, 1 709, 2 601),
// vsync (0/1), scaling (0 pixel exacto, 1 suave, 2 RTX VSR, 3 AMD FSR 1), volume (0-1), mute (0/1),
// framegen (0 apagado, 1 fijar a 60, 2 libre), fg_engine (0 Galope, 1 AMD FSR 3),
// smooth (1 priorizar 60 fps bajando resolucion si hace falta, 0 maxima resolucion)
PG_API void pg_set_option(const char* key, double value) {
    std::lock_guard<std::mutex> lock(g_mutex);
    std::string k = key ? key : "";
    if (k == "range") g_opts.range = (int)value;
    else if (k == "matrix") g_opts.matrix = (int)value;
    else if (k == "vsync") g_opts.vsync = (int)value;
    else if (k == "scaling") g_opts.scaling = (int)value;
    else if (k == "framegen") g_opts.framegen = (int)value;
    else if (k == "fg_engine") g_opts.fg_engine = (int)value;
    else if (k == "smooth") g_prefer_smooth = value != 0;   // se aplica al (re)arrancar la captura
    else if (k == "volume" && g_audio) g_audio->set_volume((float)value);
    else if (k == "mute" && g_audio) g_audio->set_mute(value != 0);
}

PG_API int pg_stats(char* buf, int size) {
    std::lock_guard<std::mutex> lock(g_mutex);
    if (!g_capture) return copy_out("{\"running\":false}", buf, size);
    auto& cs = g_capture->stats();
    auto& rs = g_renderer->stats();
    auto& as = g_audio->stats();
    double secs = qpc_ms(qpc_now() - g_started) / 1000.0;
    std::string cap_err, sub, dev, tiers, probe, adapter, rend_err, a_dev, a_out, a_err, scaler;
    { std::lock_guard<std::mutex> l(cs.text_mutex); cap_err = cs.error; sub = cs.subtype; dev = cs.device; tiers = cs.tiers; probe = cs.probe; }
    { std::lock_guard<std::mutex> l(rs.text_mutex); adapter = rs.adapter; rend_err = rs.error; scaler = rs.scaler; }
    { std::lock_guard<std::mutex> l(as.text_mutex); a_dev = as.device; a_out = as.output; a_err = as.error; }
    char head[1536];
    snprintf(head, sizeof(head),
             "{\"running\":true,\"seconds\":%.2f,\"capture_state\":%d,\"frames\":%llu,\"unique\":%llu,\"width\":%d,\"height\":%d,"
             "\"fps_nominal\":%.2f,\"fps_real\":%.1f,\"presented\":%llu,\"latency_ms\":%.2f,\"latency_avg_ms\":%.2f,"
             "\"out_width\":%d,\"out_height\":%d,\"tearing\":%s,\"range\":%d,\"matrix\":%d,"
             "\"audio_state\":%d,\"audio_buffer_ms\":%.1f,\"audio_dropped\":%llu,\"audio_packets\":%llu,"
             "\"audio_silent\":%llu,\"audio_written\":%llu,\"audio_underruns\":%llu,",
             secs, cs.state.load(), (unsigned long long)cs.frames.load(), (unsigned long long)cs.unique.load(), cs.width.load(), cs.height.load(),
             cs.fps_nominal.load(), cs.fps_real.load(), (unsigned long long)rs.presented.load(), rs.last_latency_ms.load(),
             rs.avg_latency_ms.load(), rs.out_width.load(), rs.out_height.load(),
             rs.tearing_supported ? "true" : "false", rs.eff_range.load(), rs.eff_matrix.load(), as.state.load(),
             as.buffer_ms.load(), (unsigned long long)as.dropped.load(), (unsigned long long)as.packets.load(),
             (unsigned long long)as.silent.load(), (unsigned long long)as.written.load(),
             (unsigned long long)as.underruns.load());
    std::string j = head;
    j += "\"device\":\"" + json_escape(dev) + "\",\"format\":\"" + json_escape(sub) + "\",";
    j += "\"tiers\":\"" + json_escape(tiers) + "\",\"probe\":\"" + json_escape(probe) + "\",";
    j += "\"adapter\":\"" + json_escape(adapter) + "\",\"audio_device\":\"" + json_escape(a_dev) + "\",";
    j += "\"audio_output\":\"" + json_escape(a_out) + "\",";
    j += "\"scaler\":\"" + json_escape(scaler) + "\",\"vsr_available\":" + (rs.vsr_available ? "true" : "false") + ",";
    j += "\"vsr_state\":" + std::to_string(rs.vsr_state.load()) + ",";
    {
        char fg[256];
        snprintf(fg, sizeof(fg),
                 "\"fg_active\":%s,\"fg_light\":%s,\"fg_engine\":%d,\"game_fps\":%.1f,\"fg_delay_ms\":%.1f,\"refresh_hz\":%.1f,\"shown\":%llu,",
                 rs.fg_active ? "true" : "false", rs.fg_light ? "true" : "false", rs.fg_engine.load(), rs.game_fps.load(), rs.fg_delay_ms.load(), rs.refresh_hz.load(),
                 (unsigned long long)rs.shown.load());
        j += fg;
    }
    std::string err = !rend_err.empty() ? rend_err : !cap_err.empty() ? cap_err : a_err;
    j += "\"error\":\"" + json_escape(err) + "\",\"detected\":" + g_device_json + "}";
    return copy_out(j, buf, size);
}

PG_API int pg_last_error(char* buf, int size) {
    std::lock_guard<std::mutex> lock(g_mutex);
    return copy_out(g_error, buf, size);
}

PG_API int pg_log_text(char* buf, int size) {
    std::string all;
    {
        std::lock_guard<std::mutex> lock(g_log_mutex);
        for (auto& l : g_log) all += l + "\n";
    }
    return copy_out(all, buf, size);
}
