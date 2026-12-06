// Audio de la capturadora -> salida de audio del PC, con WASAPI y el minimo de buffer.
// Kimera Studio - Licencia GPL-3.0
#include "pg_internal.h"

#include <audioclient.h>
#include <avrt.h>
#include <propsys.h>
#include <functiondiscoverykeys_devpkey.h>
#include <mmdeviceapi.h>
#include <mmreg.h>
#include <algorithm>

namespace {
constexpr REFERENCE_TIME kCaptureBuffer = 100000;   // 10 ms
constexpr REFERENCE_TIME kRenderBuffer = 400000;    // 40 ms de margen; lo que suena es mucho menos
constexpr double kMaxQueuedMs = 45.0;               // si se acumula mas, se recorta para no ir con retraso

std::wstring endpoint_name(IMMDevice* dev) {
    std::wstring name;
    IPropertyStore* props = nullptr;
    if (SUCCEEDED(dev->OpenPropertyStore(STGM_READ, &props))) {
        PROPVARIANT v;
        PropVariantInit(&v);
        if (SUCCEEDED(props->GetValue(PKEY_Device_FriendlyName, &v)) && v.vt == VT_LPWSTR) name = v.pwszVal;
        PropVariantClear(&v);
        props->Release();
    }
    return name;
}
}  // namespace

bool AudioPassthrough::start(const std::wstring& id, const std::wstring& name) {
    stop();
    id_ = id;
    name_ = name;
    stop_ = false;
    stats_.dropped = 0;
    stats_.state = id.empty() ? 2 : 0;
    {
        std::lock_guard<std::mutex> lock(stats_.text_mutex);
        stats_.device = to_utf8(name);
        stats_.error.clear();
    }
    if (id.empty()) return false;
    thread_ = std::thread(&AudioPassthrough::run, this);
    return true;
}

void AudioPassthrough::stop() {
    stop_ = true;
    if (thread_.joinable()) thread_.join();
    if (stats_.state == 1) stats_.state = 0;
}

void AudioPassthrough::set_volume(float v) { volume_ = std::clamp(v, 0.0f, 1.0f); }
void AudioPassthrough::set_mute(bool m) { mute_ = m; }

void AudioPassthrough::run() {
    CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    DWORD task = 0;
    HANDLE avrt = AvSetMmThreadCharacteristicsW(L"Pro Audio", &task);
    IMMDeviceEnumerator* en = nullptr;
    IMMDevice *cap_dev = nullptr, *out_dev = nullptr;
    IAudioClient *cap = nullptr, *out = nullptr;
    IAudioCaptureClient* capc = nullptr;
    IAudioRenderClient* rend = nullptr;
    ISimpleAudioVolume* vol = nullptr;
    WAVEFORMATEX* fmt = nullptr;
    HANDLE ev = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    auto fail = [&](const char* msg) {
        std::lock_guard<std::mutex> lock(stats_.text_mutex);
        stats_.error = msg;
        stats_.state = 3;
        pg_log("audio: %s", msg);
    };

    do {
        if (FAILED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, IID_PPV_ARGS(&en)))) { fail("sin servicio de audio"); break; }
        if (FAILED(en->GetDevice(id_.c_str(), &cap_dev))) { fail("No se encontró la entrada de audio de la capturadora"); break; }
        if (FAILED(en->GetDefaultAudioEndpoint(eRender, eConsole, &out_dev))) { fail("No hay ninguna salida de audio"); break; }
        {
            std::lock_guard<std::mutex> lock(stats_.text_mutex);
            stats_.output = to_utf8(endpoint_name(out_dev));
        }
        cap_dev->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, (void**)&cap);
        out_dev->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, (void**)&out);
        if (!cap || !out || FAILED(cap->GetMixFormat(&fmt))) { fail("No se pudo abrir el audio"); break; }
        if (FAILED(cap->Initialize(AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_EVENTCALLBACK, kCaptureBuffer, 0, fmt, nullptr))) {
            fail("La entrada de audio de la capturadora no se pudo iniciar");
            break;
        }
        cap->SetEventHandle(ev);
        cap->GetService(IID_PPV_ARGS(&capc));

        // Los chips MS2109 anuncian "mono a 96 kHz" pero envian estereo a 48 kHz
        // (las muestras van intercaladas I/D). Se reinterpreta tal cual, sin perder calidad.
        WAVEFORMATEXTENSIBLE play = {};
        memcpy(&play, fmt, std::min<size_t>(sizeof(play), sizeof(WAVEFORMATEX) + fmt->cbSize));
        bool ms2109_fix = fmt->nChannels == 1 && fmt->nSamplesPerSec == 96000;
        if (ms2109_fix) {
            play.Format.nChannels = 2;
            play.Format.nSamplesPerSec = 48000;
            play.Format.nBlockAlign = (WORD)(2 * fmt->wBitsPerSample / 8);
            play.Format.nAvgBytesPerSec = play.Format.nSamplesPerSec * play.Format.nBlockAlign;
            if (fmt->wFormatTag == WAVE_FORMAT_EXTENSIBLE) play.dwChannelMask = SPEAKER_FRONT_LEFT | SPEAKER_FRONT_RIGHT;
            pg_log("audio: corrigiendo formato MS2109 (mono 96 kHz -> estereo 48 kHz)");
        }
        if (FAILED(out->Initialize(AUDCLNT_SHAREMODE_SHARED,
                                   AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY,
                                   kRenderBuffer, 0, &play.Format, nullptr))) {
            fail("La salida de audio no acepta el formato de la capturadora");
            break;
        }
        out->GetService(IID_PPV_ARGS(&rend));
        out->GetService(IID_PPV_ARGS(&vol));
        UINT32 out_frames = 0;
        out->GetBufferSize(&out_frames);
        const UINT32 in_block = fmt->nBlockAlign, out_block = play.Format.nBlockAlign;
        const double out_rate = play.Format.nSamplesPerSec;

        // Colchon inicial de 10 ms de silencio: evita chasquidos si un paquete llega un pelo tarde
        {
            UINT32 cushion = (UINT32)(out_rate * 0.010);
            BYTE* dst = nullptr;
            if (cushion && SUCCEEDED(rend->GetBuffer(cushion, &dst))) rend->ReleaseBuffer(cushion, AUDCLNT_BUFFERFLAGS_SILENT);
        }
        cap->Start();
        out->Start();
        stats_.state = 1;
        float last_vol = -1.f;
        int last_mute = -1;

        while (!stop_) {
            if (WaitForSingleObject(ev, 200) != WAIT_OBJECT_0) continue;
            float v = volume_.load();
            int m = mute_.load() ? 1 : 0;
            if (vol && (v != last_vol || m != last_mute)) {
                vol->SetMasterVolume(v, nullptr);
                vol->SetMute(m, nullptr);
                last_vol = v;
                last_mute = m;
            }
            UINT32 packet = 0;
            while (SUCCEEDED(capc->GetNextPacketSize(&packet)) && packet > 0) {
                BYTE* data = nullptr;
                UINT32 frames = 0;
                DWORD flags = 0;
                if (FAILED(capc->GetBuffer(&data, &frames, &flags, nullptr, nullptr))) break;
                UINT32 bytes = frames * in_block;
                UINT32 oframes = bytes / out_block;
                UINT32 padding = 0;
                out->GetCurrentPadding(&padding);
                double queued_ms = padding * 1000.0 / out_rate;
                stats_.buffer_ms = queued_ms;
                if (queued_ms > kMaxQueuedMs || padding + oframes > out_frames) {
                    ++stats_.dropped;   // va atrasado: se descarta este paquete para volver a ir al dia
                } else if (oframes > 0) {
                    BYTE* dst = nullptr;
                    if (SUCCEEDED(rend->GetBuffer(oframes, &dst))) {
                        if (flags & AUDCLNT_BUFFERFLAGS_SILENT) memset(dst, 0, (size_t)oframes * out_block);
                        else memcpy(dst, data, (size_t)oframes * out_block);
                        rend->ReleaseBuffer(oframes, 0);
                    }
                }
                capc->ReleaseBuffer(frames);
            }
        }
        cap->Stop();
        out->Stop();
    } while (false);

    if (fmt) CoTaskMemFree(fmt);
    safe_release(vol); safe_release(rend); safe_release(capc);
    safe_release(out); safe_release(cap); safe_release(out_dev); safe_release(cap_dev); safe_release(en);
    CloseHandle(ev);
    if (avrt) AvRevertMmThreadCharacteristics(avrt);
    CoUninitialize();
    if (stats_.state == 1) stats_.state = 0;
}
