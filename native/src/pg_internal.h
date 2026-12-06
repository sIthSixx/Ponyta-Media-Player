// Ponyta Media Player - motor nativo del Gaming Mode
// Kimera Studio - Licencia GPL-3.0
#pragma once

#include <windows.h>
#include <atomic>
#include <cstdint>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#define PG_API extern "C" __declspec(dllexport)

// ----------------------------------------------------------------------------- utilidades
void pg_log(const char* fmt, ...);
std::string to_utf8(const std::wstring& w);
std::wstring from_utf8(const char* s);
std::string json_escape(const std::string& s);
int64_t qpc_now();
double qpc_ms(int64_t ticks);

template <class T> void safe_release(T*& p) {
    if (p) { p->Release(); p = nullptr; }
}

// ----------------------------------------------------------------------------- fotogramas
enum PixelFormat { PF_YUY2 = 0, PF_NV12 = 1 };
enum NominalRange { NR_UNKNOWN = 0, NR_FULL = 1, NR_LIMITED = 2 };

struct Frame {
    std::vector<uint8_t> data;  // YUY2: h filas de `pitch`; NV12: Y (h filas) + UV (h/2 filas), mismo pitch
    int width = 0, height = 0, pitch = 0;
    int format = PF_YUY2;
    int range = NR_UNKNOWN;     // rango que se usara (etiqueta del formato o medido en la senal)
    int matrix = 0;             // 0 desconocida, 1 BT.709, 2 BT.601
    int64_t arrival = 0;        // QPC al salir del dispositivo
    uint64_t seq = 0;
    bool repeat = false;        // igual que el anterior (la consola repite fotogramas: juego a 30 en senal de 60)
    float diff = 0;             // diferencia media de luma con el anterior (0-255)
};

// Buzon de un solo hueco: el render siempre coge el fotograma mas nuevo (latencia minima;
// si el render va atrasado, los viejos se descartan en vez de hacer cola).
class FrameMailbox {
public:
    FrameMailbox();
    ~FrameMailbox();
    Frame& begin_write();                 // hueco de escritura (sin bloquear al lector)
    void commit();                        // publica lo escrito
    bool take(Frame& out, uint64_t last_seq);
    HANDLE event() const { return event_; }
    uint64_t published() const { return seq_.load(); }
private:
    std::mutex mutex_;
    Frame slots_[2];
    int write_ = 0;
    int ready_ = -1;
    std::atomic<uint64_t> seq_{0};
    HANDLE event_ = nullptr;
};

// ----------------------------------------------------------------------------- dispositivos
struct VideoMode {
    int width = 0, height = 0;
    double fps = 0;
    std::string subtype;      // "YUY2", "NV12", "MJPG", ...
    bool from_jpeg = false;   // NV12 que Windows decodifica de MJPEG (BT.601 de rango completo)
};

struct DeviceInfo {
    std::wstring name;
    std::wstring symlink;
    int score = 0;
    bool is_virtual = false;
    std::vector<std::string> reasons;
    VideoMode best;
    std::wstring audio_id;    // endpoint WASAPI emparejado (vacio si no hay)
    std::wstring audio_name;
    uint16_t vid = 0, pid = 0;
};

std::vector<DeviceInfo> enumerate_devices(bool probe_formats);
int score_device(DeviceInfo& d);
constexpr int kAutoSelectScore = 40;   // por debajo no se elige sola (webcams, camaras virtuales)
bool pick_capture_mode(void* source_reader, int max_height, VideoMode& chosen, std::string& error);
// Resoluciones que anuncia el driver con sus fps maximos: "2160:30,1080:60,720:60" (de mayor a menor)
std::string advertised_tiers(void* source_reader);
std::wstring find_audio_endpoint(const std::wstring& video_symlink, const std::wstring& video_name,
                                 std::wstring& audio_name);
std::string devices_to_json(const std::vector<DeviceInfo>& devs);

// ----------------------------------------------------------------------------- captura
struct CaptureStats {
    std::atomic<uint64_t> frames{0};
    std::atomic<int> width{0}, height{0};
    std::atomic<double> fps_nominal{0};
    std::atomic<double> fps_real{0};  // medido tras arrancar (0 = aun midiendo)
    std::atomic<uint64_t> unique{0};  // fotogramas distintos (los que de verdad genera el juego)
    std::atomic<int> state{0};        // 0 parado, 1 arrancando, 2 capturando, 3 error, 4 desconectado
    std::mutex text_mutex;
    std::string subtype, device, error;
    std::string tiers;   // lo que anuncia el driver (ver advertised_tiers)
    std::string probe;   // ultima medida real "alto:anunciados:reales"; sobrevive al cambio de resolucion
};

// true: si la capturadora no llega a los fps anunciados, se baja la resolucion para ir a 60
extern std::atomic<bool> g_prefer_smooth;

class Capture {
public:
    ~Capture() { stop(); }
    bool start(const std::wstring& symlink, const std::wstring& name, int max_height, FrameMailbox* box);
    void stop();
    CaptureStats& stats() { return stats_; }
private:
    void run_device();
    void run_pattern();
    std::wstring symlink_, name_;
    int max_height_ = 2160;
    FrameMailbox* box_ = nullptr;
    std::thread thread_;
    std::atomic<bool> stop_{false};
    CaptureStats stats_;
};

// ----------------------------------------------------------------------------- render
struct RenderOptions {
    std::atomic<int> range{0};       // 0 auto, 1 limitado (16-235), 2 completo (0-255)
    std::atomic<int> matrix{0};      // 0 auto, 1 BT.709, 2 BT.601
    std::atomic<int> vsync{1};       // 1 sin tearing, 0 latencia minima
    std::atomic<int> framegen{0};    // 0 apagado, 1 fijar a 60, 2 libre (al refresco de la pantalla)
    std::atomic<int> fg_engine{0};   // 0 Galope (propio), 1 AMD FSR 3 (experimental)
    std::atomic<int> scaling{1};     // 0 pixel exacto, 1 bilineal, 2 RTX Video Super Resolution (NVIDIA), 3 AMD FSR 1
};

struct RenderStats {
    std::atomic<uint64_t> presented{0};
    std::atomic<double> last_latency_ms{0};   // llegada del fotograma -> Present
    std::atomic<double> avg_latency_ms{0};
    std::atomic<int> out_width{0}, out_height{0};
    std::atomic<bool> tearing_supported{false};
    std::mutex text_mutex;
    std::string adapter, error;
    std::string scaler;                       // escalado que se esta usando de verdad
    std::atomic<int> eff_range{0}, eff_matrix{0};
    std::atomic<bool> vsr_available{false};   // la grafica admite RTX Video Super Resolution
    std::atomic<int> vsr_state{0};
    std::atomic<bool> fg_active{false};
    std::atomic<bool> fg_light{false};        // Galope en modo ligero (la grafica no llegaba)       // se estan generando fotogramas ahora mismo
    std::atomic<int> fg_engine{0};            // motor que genera: 0 Galope, 1 FSR 3, -1 FSR 3 no disponible
    std::atomic<double> game_fps{0};          // fotogramas reales del juego por segundo
    std::atomic<double> fg_delay_ms{0};       // retraso que anade la interpolacion
    std::atomic<double> refresh_hz{0};        // refresco de la pantalla
    std::atomic<uint64_t> shown{0};           // fotogramas mostrados (reales + generados)            // 0 sin comprobar, 1 activo, 2 apagado en la NVIDIA App
};

class Renderer {
public:
    ~Renderer() { stop(); }
    bool start(HWND hwnd, FrameMailbox* box, RenderOptions* opts);
    void stop();
    void resize(int w, int h);
    RenderStats& stats() { return stats_; }
private:
    void run();
    HWND hwnd_ = nullptr;
    FrameMailbox* box_ = nullptr;
    RenderOptions* opts_ = nullptr;
    std::thread thread_;
    std::atomic<bool> stop_{false};
    std::atomic<int> req_w_{0}, req_h_{0};
    HANDLE wake_ = nullptr;
    RenderStats stats_;
};

// ----------------------------------------------------------------------------- audio
struct AudioStats {
    std::atomic<int> state{0};        // 0 parado, 1 activo, 2 sin audio, 3 error
    std::atomic<double> buffer_ms{0};
    std::atomic<uint64_t> dropped{0};
    std::atomic<uint64_t> packets{0};
    std::atomic<uint64_t> silent{0};
    std::atomic<uint64_t> written{0};     // fotogramas de audio enviados a la salida
    std::atomic<uint64_t> underruns{0};   // veces que la salida estaba vacia al llegar audio
    std::mutex text_mutex;
    std::string device, output, error;
};

class AudioPassthrough {
public:
    ~AudioPassthrough() { stop(); }
    bool start(const std::wstring& capture_endpoint_id, const std::wstring& name);
    void stop();
    void set_volume(float v);
    void set_mute(bool m);
    AudioStats& stats() { return stats_; }
private:
    void run();
    std::wstring id_, name_;
    std::thread thread_;
    std::atomic<bool> stop_{false};
    std::atomic<float> volume_{1.0f};
    std::atomic<bool> mute_{false};
    AudioStats stats_;
};

// ----------------------------------------------------------------------------- shaders
extern const char* kShaderSource;
