// Captura de baja latencia con Media Foundation (y patron de prueba sin hardware).
// Kimera Studio - Licencia GPL-3.0
#include "pg_internal.h"

#include <cstdio>

std::atomic<bool> g_prefer_smooth{false};   // la interfaz nunca baja de resolucion sola

namespace {
// Detecta fotogramas repetidos comparando una rejilla de puntos de luma (1 de cada 8x8: ~0,03 ms).
// Las consolas mandan siempre 60 Hz; si el juego va a 30 o 40, muchos fotogramas son copias.
// La compresion MJPEG de la capturadora mete algo de ruido, por eso hay un umbral y no "igual exacto".
class RepeatDetector {
public:
    float feed(const uint8_t* y0, int width, int height, int pitch, int step_bytes) {
        const int sx = 8, sy = 8;
        size_t n = (size_t)(width / sx) * (height / sy);
        if (prev_.size() != n) { prev_.assign(n, 0); first_ = true; }
        uint64_t sum = 0;
        size_t i = 0;
        for (int y = sy / 2; y + sy / 2 <= height && i < n; y += sy) {
            const uint8_t* row = y0 + (size_t)y * pitch;
            for (int x = sx / 2; x + sx / 2 <= width && i < n; x += sx, ++i) {
                uint8_t v = row[(size_t)x * step_bytes];
                sum += (uint64_t)std::abs((int)v - (int)prev_[i]);
                prev_[i] = v;
            }
        }
        bool first = first_;
        first_ = false;
        return first ? 255.f : (float)sum / (float)std::max<size_t>(i, 1);
    }
private:
    std::vector<uint8_t> prev_;
    bool first_ = true;
};
constexpr float kRepeatThreshold = 0.2f;   // las repeticiones salen practicamente identicas (medido: 0,00)
}  // namespace

#include <avrt.h>
#include <timeapi.h>
#include <mfapi.h>
#include <mfidl.h>
#include <mferror.h>
#include <mfreadwrite.h>
#include <algorithm>
#include <chrono>
#include <cmath>

// ----------------------------------------------------------------------------- buzon
FrameMailbox::FrameMailbox() { event_ = CreateEventW(nullptr, FALSE, FALSE, nullptr); }
FrameMailbox::~FrameMailbox() { CloseHandle(event_); }

Frame& FrameMailbox::begin_write() {
    std::lock_guard<std::mutex> lock(mutex_);
    write_ = (ready_ == 0) ? 1 : 0;   // nunca se escribe sobre el que esta listo para leer
    return slots_[write_];
}

void FrameMailbox::commit() {
    {
        std::lock_guard<std::mutex> lock(mutex_);
        slots_[write_].seq = ++seq_;
        ready_ = write_;
    }
    SetEvent(event_);
}

bool FrameMailbox::take(Frame& out, uint64_t last_seq) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (ready_ < 0 || slots_[ready_].seq == last_seq) return false;
    std::swap(out, slots_[ready_]);   // el lector se queda el buffer; el hueco se rellena en la siguiente escritura
    out.seq = seq_.load();
    ready_ = -1;
    return true;
}

// ----------------------------------------------------------------------------- deteccion de rango
// Mide el nivel de negro/blanco real de la senal: el negro de HDMI "limitado" es Y=16 y el de
// "completo" Y=0. Asi el modo Auto acierta aunque el dispositivo no lo indique o lo indique mal.
namespace {
struct RangeDetector {
    int floor = 255, ceil = 0;
    uint64_t dark_frames = 0;
    int decided = NR_UNKNOWN;

    void feed(const uint8_t* y, int width, int height, int stride, int step) {
        if (decided == NR_FULL) return;
        int hist[256] = {};
        int n = 0;
        for (int r = 0; r < height; r += 8) {
            const uint8_t* row = y + (size_t)r * stride;
            for (int c = 0; c < width; c += 8) {
                ++hist[row[(size_t)c * step]];
                ++n;
            }
        }
        if (!n) return;
        int lo = 0, hi = 255, acc = 0;
        for (; lo < 255 && (acc += hist[lo]) < n / 200; ++lo) {}
        acc = 0;
        for (; hi > 0 && (acc += hist[hi]) < n / 200; --hi) {}
        floor = std::min(floor, lo);
        ceil = std::max(ceil, hi);
        if (lo <= 24) ++dark_frames;
        if (floor <= 7 || ceil >= 248) decided = NR_FULL;           // hay negros/blancos fuera de 16-235
        else if (dark_frames >= 120 && floor >= 12) decided = NR_LIMITED;  // 2 s de escenas oscuras con negro en ~16
    }
};
}  // namespace

// ----------------------------------------------------------------------------- captura
bool Capture::start(const std::wstring& symlink, const std::wstring& name, int max_height, FrameMailbox* box) {
    stop();
    symlink_ = symlink;
    name_ = name;
    max_height_ = max_height > 0 ? max_height : 2160;
    box_ = box;
    stop_ = false;
    stats_.frames = 0;
    stats_.unique = 0;
    stats_.state = 1;
    {
        std::lock_guard<std::mutex> lock(stats_.text_mutex);
        stats_.error.clear();
        stats_.probe.clear();
        stats_.device = to_utf8(name);
    }
    if (symlink == L"test:pattern") thread_ = std::thread(&Capture::run_pattern, this);
    else thread_ = std::thread(&Capture::run_device, this);
    return true;
}

void Capture::stop() {
    stop_ = true;
    if (thread_.joinable()) thread_.join();
    stats_.state = 0;
}

namespace {
void set_error(CaptureStats& st, int state, const std::string& msg) {
    std::lock_guard<std::mutex> lock(st.text_mutex);
    st.error = msg;
    st.state = state;
    pg_log("captura: %s", msg.c_str());
}

// Copia un fotograma a formato compacto (pitch = ancho util) dentro del buzon.
void copy_planes(Frame& f, const uint8_t* src, LONG pitch, DWORD length, int w, int h, int format) {
    f.width = w;
    f.height = h;
    f.format = format;
    if (format == PF_YUY2) {
        f.pitch = w * 2;
        f.data.resize((size_t)f.pitch * h);
        for (int r = 0; r < h; ++r) memcpy(&f.data[(size_t)r * f.pitch], src + (size_t)r * pitch, f.pitch);
    } else {
        f.pitch = w;
        f.data.resize((size_t)w * h * 3 / 2);
        // Algunos decodificadores alinean la altura del plano Y (1080 -> 1088)
        int plane_rows = h;
        if (pitch > 0 && length > 0) {
            int rows = (int)(length / (DWORD)pitch) * 2 / 3;
            if (rows >= h && rows <= h + 64) plane_rows = rows;
        }
        for (int r = 0; r < h; ++r) memcpy(&f.data[(size_t)r * w], src + (size_t)r * pitch, w);
        const uint8_t* uv = src + (size_t)plane_rows * pitch;
        uint8_t* dst = &f.data[(size_t)w * h];
        for (int r = 0; r < h / 2; ++r) memcpy(dst + (size_t)r * w, uv + (size_t)r * pitch, w);
    }
}
}  // namespace

void Capture::run_device() {
    CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    MFStartup(MF_VERSION, MFSTARTUP_LITE);
    DWORD task = 0;
    HANDLE avrt = AvSetMmThreadCharacteristicsW(L"Capture", &task);

    // Si la capturadora anuncia 60 fps pero entrega muchos menos (los MS2109 a 1080p dan ~30),
    // y se prefiere fluidez, se vuelve a abrir con la siguiente resolucion por debajo.
    bool restart = false;
    do {
    restart = false;
    IMFAttributes* attr = nullptr;
    IMFMediaSource* source = nullptr;
    IMFSourceReader* reader = nullptr;
    RangeDetector detector;
    RepeatDetector repeats;
    FILE* diff_log = nullptr;   // diagnostico: PG_DIFF_LOG=ruta guarda la diferencia de cada fotograma
    {
        char path[MAX_PATH] = {};
        if (GetEnvironmentVariableA("PG_DIFF_LOG", path, MAX_PATH)) fopen_s(&diff_log, path, "w");
    }
    VideoMode mode;
    std::string err;
    const DWORD stream = (DWORD)MF_SOURCE_READER_FIRST_VIDEO_STREAM;
    int width = 0, height = 0, format = PF_NV12, tagged_range = NR_UNKNOWN, tagged_matrix = 0;

    do {
        MFCreateAttributes(&attr, 2);
        attr->SetGUID(MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE, MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE_VIDCAP_GUID);
        attr->SetString(MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE_VIDCAP_SYMBOLIC_LINK, symlink_.c_str());
        if (FAILED(MFCreateDeviceSource(attr, &source))) {
            set_error(stats_, 4, "No se pudo abrir la capturadora (¿está desconectada o la usa otro programa?)");
            break;
        }
        safe_release(attr);
        MFCreateAttributes(&attr, 3);
        attr->SetUINT32(MF_LOW_LATENCY, TRUE);
        attr->SetUINT32(MF_SOURCE_READER_ENABLE_VIDEO_PROCESSING, TRUE);  // MJPEG u otros -> NV12
        attr->SetUINT32(MF_READWRITE_DISABLE_CONVERTERS, FALSE);
        if (FAILED(MFCreateSourceReaderFromMediaSource(source, attr, &reader))) {
            set_error(stats_, 3, "No se pudo preparar la lectura de la capturadora");
            break;
        }
        {
            std::string tiers = advertised_tiers(reader);
            std::lock_guard<std::mutex> lock(stats_.text_mutex);
            stats_.tiers = tiers;
        }
        if (!pick_capture_mode(reader, max_height_, mode, err)) {
            set_error(stats_, 3, err);
            break;
        }
        // Selecciona ese modo nativo exacto
        bool selected = false;
        for (DWORD i = 0; !selected; ++i) {
            IMFMediaType* t = nullptr;
            if (FAILED(reader->GetNativeMediaType(stream, i, &t))) break;
            GUID sub{};
            UINT32 w = 0, h = 0, num = 0, den = 1;
            t->GetGUID(MF_MT_SUBTYPE, &sub);
            MFGetAttributeSize(t, MF_MT_FRAME_SIZE, &w, &h);
            MFGetAttributeRatio(t, MF_MT_FRAME_RATE, &num, &den);
            char fourcc[5] = {};
            memcpy(fourcc, &sub.Data1, 4);
            std::string name = sub == MFVideoFormat_MJPG ? "MJPG" : sub == MFVideoFormat_NV12 ? "NV12"
                             : sub == MFVideoFormat_YUY2 ? "YUY2" : fourcc;
            if ((int)w == mode.width && (int)h == mode.height && den && std::abs((double)num / den - mode.fps) < 0.01 &&
                name == mode.subtype)
                selected = SUCCEEDED(reader->SetCurrentMediaType(stream, nullptr, t));
            t->Release();
        }
        if (!selected) {
            set_error(stats_, 3, "La capturadora no aceptó el modo " + std::to_string(mode.width) + "x" +
                                     std::to_string(mode.height));
            break;
        }
        // Salida que entiende el render: NV12 o YUY2 tal cual; cualquier otra cosa se convierte a NV12
        if (mode.subtype != "NV12" && mode.subtype != "YUY2") {
            bool ok = false;
            for (const GUID* g : {&MFVideoFormat_NV12, &MFVideoFormat_YUY2}) {
                IMFMediaType* out = nullptr;
                MFCreateMediaType(&out);
                out->SetGUID(MF_MT_MAJOR_TYPE, MFMediaType_Video);
                out->SetGUID(MF_MT_SUBTYPE, *g);
                ok = SUCCEEDED(reader->SetCurrentMediaType(stream, nullptr, out));
                out->Release();
                if (ok) break;
            }
            if (!ok) {
                set_error(stats_, 3, "No se pudo decodificar el formato " + mode.subtype);
                break;
            }
        }
        IMFMediaType* cur = nullptr;
        if (SUCCEEDED(reader->GetCurrentMediaType(stream, &cur))) {
            GUID sub{};
            UINT32 w = 0, h = 0;
            cur->GetGUID(MF_MT_SUBTYPE, &sub);
            MFGetAttributeSize(cur, MF_MT_FRAME_SIZE, &w, &h);
            width = (int)w;
            height = (int)h;
            format = sub == MFVideoFormat_YUY2 ? PF_YUY2 : PF_NV12;
            UINT32 nr = 0, mx = 0;
            if (SUCCEEDED(cur->GetUINT32(MF_MT_VIDEO_NOMINAL_RANGE, &nr)))
                tagged_range = nr == MFNominalRange_0_255 ? NR_FULL : nr == MFNominalRange_16_235 ? NR_LIMITED : NR_UNKNOWN;
            if (SUCCEEDED(cur->GetUINT32(MF_MT_YUV_MATRIX, &mx)))
                tagged_matrix = mx == MFVideoTransferMatrix_BT709 ? 1 : mx == MFVideoTransferMatrix_BT601 ? 2 : 0;
            cur->Release();
        }
        // JPEG (JFIF) es siempre BT.601 de rango completo
        if (mode.from_jpeg) {
            tagged_range = NR_FULL;
            tagged_matrix = 2;
        }
        stats_.width = width;
        stats_.height = height;
        stats_.fps_nominal = mode.fps;
        {
            std::lock_guard<std::mutex> lock(stats_.text_mutex);
            stats_.subtype = mode.subtype + (mode.from_jpeg && mode.subtype != "MJPG" ? " (MJPEG)" : "") +
                             (format == PF_NV12 ? " -> NV12" : " -> YUY2");
        }
        pg_log("captura: %dx%d @ %.2f %s (jpeg=%d)", width, height, mode.fps, mode.subtype.c_str(), mode.from_jpeg);
        stats_.state = 2;
        int64_t t0 = 0;
        uint64_t n0 = 0;
        int phase = 0;
        stats_.fps_real = 0;

        while (!stop_) {
            DWORD idx = 0, flags = 0;
            LONGLONG ts = 0;
            IMFSample* sample = nullptr;
            HRESULT hr = reader->ReadSample(stream, 0, &idx, &flags, &ts, &sample);
            if (FAILED(hr)) {
                set_error(stats_, 4, "La capturadora dejó de responder (¿se desconectó?)");
                break;
            }
            if (flags & MF_SOURCE_READERF_ENDOFSTREAM) {
                set_error(stats_, 4, "La capturadora terminó la transmisión");
                break;
            }
            if (!sample) continue;
            int64_t arrival = qpc_now();
            IMFMediaBuffer* buf = nullptr;
            if (SUCCEEDED(sample->GetBufferByIndex(0, &buf))) {
                IMF2DBuffer* b2 = nullptr;
                BYTE* scan0 = nullptr;
                LONG pitch = 0;
                DWORD length = 0;
                buf->GetCurrentLength(&length);
                bool locked2d = SUCCEEDED(buf->QueryInterface(IID_PPV_ARGS(&b2))) && SUCCEEDED(b2->Lock2D(&scan0, &pitch));
                BYTE* data = nullptr;
                if (!locked2d) {
                    DWORD maxlen = 0;
                    if (SUCCEEDED(buf->Lock(&data, &maxlen, &length))) {
                        scan0 = data;
                        pitch = format == PF_YUY2 ? width * 2 : width;
                    }
                }
                if (scan0 && pitch > 0) {
                    Frame& f = box_->begin_write();
                    copy_planes(f, scan0, pitch, length, width, height, format);
                    detector.feed(f.data.data() + (format == PF_YUY2 ? 0 : 0), width, height, f.pitch,
                                  format == PF_YUY2 ? 2 : 1);
                    f.range = detector.decided != NR_UNKNOWN ? detector.decided : tagged_range;
                    f.matrix = tagged_matrix;
                    f.arrival = arrival;
                    f.diff = repeats.feed(f.data.data(), width, height, f.pitch, format == PF_YUY2 ? 2 : 1);
                    f.repeat = f.diff < kRepeatThreshold;
                    if (!f.repeat) ++stats_.unique;
                    if (diff_log) fprintf(diff_log, "%.3f %.2f\n", qpc_ms(arrival), f.diff);
                    box_->commit();
                    ++stats_.frames;
                    // Comprobacion de fluidez: 1 s de calentamiento y 2 s de medida
                    double el = t0 ? qpc_ms(arrival - t0) / 1000.0 : 0;
                    if (phase == 0) { t0 = arrival; phase = 1; }
                    else if (phase == 1 && el >= 1.0) { t0 = arrival; n0 = stats_.frames; phase = 2; }
                    else if (phase == 2 && el >= 2.0) {
                        double real = (double)(stats_.frames - n0) / el;
                        stats_.fps_real = real;
                        phase = 3;  // solo se mide una vez
                        {
                            char pr[64];
                            snprintf(pr, sizeof(pr), "%d:%.0f:%.1f", height, mode.fps, real);
                            std::lock_guard<std::mutex> lock(stats_.text_mutex);
                            stats_.probe = pr;
                        }
                        if (g_prefer_smooth && mode.fps >= 50 && real < mode.fps * 0.7 && height > 480) {
                            pg_log("captura: %dx%d da %.1f fps de %.0f anunciados; bajando resolucion para ir a 60",
                                   width, height, real, mode.fps);
                            max_height_ = height - 1;
                            restart = true;
                        }
                    }
                }
                if (locked2d) b2->Unlock2D();
                else if (data) buf->Unlock();
                safe_release(b2);
                buf->Release();
            }
            sample->Release();
            if (restart) break;
        }
    } while (false);

    if (diff_log) { fclose(diff_log); diff_log = nullptr; }
    safe_release(reader);
    if (source) source->Shutdown();
    safe_release(source);
    safe_release(attr);
    } while (restart && !stop_);
    if (avrt) AvRevertMmThreadCharacteristics(avrt);
    MFShutdown();
    CoUninitialize();
    if (stats_.state == 2) stats_.state = 0;
}

// Patron de prueba 1080p60: barras de color BT.709 en rango limitado y un cuadro en movimiento.
void Capture::run_pattern() {
    const int w = 1920, h = 1080;
    // PG_PATTERN_FPS=30: el patron imita un juego a 30 (para probar la generacion de fotogramas)
    char pf[16] = {};
    double fps = GetEnvironmentVariableA("PG_PATTERN_FPS", pf, sizeof(pf)) ? atof(pf) : 60.0;
    if (fps < 10 || fps > 240) fps = 60.0;
    char pj[16] = {};
    const int jitter_ms = GetEnvironmentVariableA("PG_PATTERN_JITTER", pj, sizeof(pj)) ? atoi(pj) : 0;
    stats_.width = w;
    stats_.height = h;
    stats_.fps_nominal = fps;
    {
        std::lock_guard<std::mutex> lock(stats_.text_mutex);
        stats_.subtype = "Patrón de prueba (YUY2)";
    }
    auto yuv = [](double r, double g, double b, uint8_t& y, uint8_t& u, uint8_t& v) {
        double ky = 0.2126 * r + 0.7152 * g + 0.0722 * b;
        y = (uint8_t)std::lround(16 + 219 * ky);
        u = (uint8_t)std::lround(128 + 224 * (b - ky) / 1.8556);
        v = (uint8_t)std::lround(128 + 224 * (r - ky) / 1.5748);
    };
    std::vector<uint8_t> base((size_t)w * 2 * h);
    const double bars[8][3] = {{1, 1, 1}, {1, 1, 0}, {0, 1, 1}, {0, 1, 0}, {1, 0, 1}, {1, 0, 0}, {0, 0, 1}, {0, 0, 0}};
    for (int r = 0; r < h; ++r) {
        for (int x = 0; x < w; x += 2) {
            double c[3];
            if (r < h * 2 / 3) {
                const double* bc = bars[x * 8 / w];
                c[0] = bc[0]; c[1] = bc[1]; c[2] = bc[2];
            } else {
                double t = (double)x / (w - 1);  // rampa de grises para ver el rango
                c[0] = c[1] = c[2] = t;
            }
            uint8_t y, u, v;
            yuv(c[0], c[1], c[2], y, u, v);
            uint8_t* p = &base[(size_t)r * w * 2 + (size_t)x * 2];
            p[0] = y; p[1] = u; p[2] = y; p[3] = v;
        }
    }
    stats_.state = 2;
    timeBeginPeriod(1);
    auto next = std::chrono::steady_clock::now();
    const auto period = std::chrono::nanoseconds((long long)(1e9 / fps));
    uint64_t n = 0;
    while (!stop_) {
        next += period;
        std::this_thread::sleep_until(next);
        const int64_t now = qpc_now();   // instante del contenido (la llegada puede retrasarse)
        if (jitter_ms > 0) {   // PG_PATTERN_JITTER: llegadas irregulares como una capturadora USB
            int extra = (int)(n * 7919 % 1000) * jitter_ms / 1000;   // 0..jitter ms
            if (n % 12 == 11) extra += 16;                            // de vez en cuando, un refresco tarde
            std::this_thread::sleep_for(std::chrono::milliseconds(extra));
        }
        Frame& f = box_->begin_write();
        f.width = w;
        f.height = h;
        f.pitch = w * 2;
        f.format = PF_YUY2;
        f.range = NR_LIMITED;
        f.matrix = 1;
        f.data = base;
        // Franja superior negra con un bloque blanco que avanza 720 px/s segun el reloj: asi se sabe
        // exactamente donde deberia estar en cualquier instante (comprobacion de la interpolacion)
        {
            const int sx = (int)((int64_t)(qpc_ms(now) * 0.72) % (w - 200)) & ~1;
            for (int r = 0; r < 64; ++r) {
                uint8_t* p = &f.data[(size_t)r * w * 2];
                for (int x = 0; x < w; x += 2, p += 4) {
                    const bool on = x >= sx && x < sx + 200;
                    p[0] = p[2] = on ? 235 : 16;
                    p[1] = p[3] = 128;
                }
            }
        }
        int bx = (int)((n * 12) % (w - 200)) & ~1, by = h / 3 - 100;
        for (int r = by; r < by + 200; ++r) {
            uint8_t* p = &f.data[(size_t)r * w * 2 + (size_t)bx * 2];
            for (int x = 0; x < 200; x += 2, p += 4) { p[0] = 235; p[1] = 128; p[2] = 235; p[3] = 128; }
        }
        f.arrival = qpc_now();
        box_->commit();
        ++stats_.frames;
        ++n;
    }
    timeEndPeriod(1);
}
