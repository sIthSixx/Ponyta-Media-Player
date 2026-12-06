// Deteccion automatica de capturadoras: puntua cada dispositivo de video y empareja su audio.
// Kimera Studio - Licencia GPL-3.0
#include <initguid.h>
#include "pg_internal.h"

#include <cfgmgr32.h>
#include <devpkey.h>
#include <propsys.h>
#include <functiondiscoverykeys_devpkey.h>
#include <mfapi.h>
#include <mferror.h>
#include <mfidl.h>
#include <mfreadwrite.h>
#include <functional>
#include <map>
#include <mmdeviceapi.h>
#include <algorithm>
#include <cmath>
#include <cwctype>
#include <tuple>

namespace {

std::wstring lower(std::wstring s) {
    for (auto& c : s) c = (wchar_t)towlower(c);
    return s;
}

bool contains_any(const std::wstring& text, std::initializer_list<const wchar_t*> words, std::wstring* hit = nullptr) {
    for (auto w : words) {
        if (text.find(w) != std::wstring::npos) {
            if (hit) *hit = w;
            return true;
        }
    }
    return false;
}

std::string subtype_name(const GUID& g) {
    if (g == MFVideoFormat_YUY2) return "YUY2";
    if (g == MFVideoFormat_NV12) return "NV12";
    if (g == MFVideoFormat_MJPG) return "MJPG";
    if (g == MFVideoFormat_RGB32) return "RGB32";
    if (g == MFVideoFormat_UYVY) return "UYVY";
    if (g == MFVideoFormat_I420) return "I420";
    if (g == MFVideoFormat_P010) return "P010";
    if (g == MFVideoFormat_H264) return "H264";
    char buf[8] = {};
    memcpy(buf, &g.Data1, 4);
    for (int i = 0; i < 4; ++i)
        if (buf[i] < 32 || buf[i] > 126) buf[i] = '?';
    return std::string(buf, 4);
}

bool is_uncompressed(const std::string& s) {
    return s == "YUY2" || s == "NV12" || s == "UYVY" || s == "I420" || s == "RGB32" || s == "P010";
}

bool is_standard_16x9(int w, int h) {
    return (w == 3840 && h == 2160) || (w == 2560 && h == 1440) || (w == 1920 && h == 1080) ||
           (w == 1280 && h == 720);
}

// Orden de preferencia para jugar: 60 fps primero, luego resoluciones de consola (16:9),
// luego la mayor resolucion permitida, y a igualdad sin compresion antes que MJPEG.
bool better_mode(const VideoMode& a, const VideoMode& b, int max_height) {
    static const std::string prefer = [] {   // diagnostico: PG_PREFER_SUBTYPE=MJPG
        char buf[16] = {};
        return GetEnvironmentVariableA("PG_PREFER_SUBTYPE", buf, sizeof(buf)) ? std::string(buf) : std::string();
    }();
    auto key = [&](const VideoMode& m) {
        bool smooth = m.fps >= 49.0;
        bool fits = m.height <= max_height;
        bool preferred = prefer.empty() ? is_uncompressed(m.subtype) : m.subtype == prefer;
        return std::make_tuple(fits, smooth, is_standard_16x9(m.width, m.height), m.height, m.width,
                               preferred, m.fps);
    };
    return key(a) > key(b);
}

void parse_vid_pid(const std::wstring& symlink, uint16_t& vid, uint16_t& pid) {
    std::wstring s = lower(symlink);
    auto v = s.find(L"vid_");
    auto p = s.find(L"pid_");
    if (v != std::wstring::npos) vid = (uint16_t)wcstoul(s.substr(v + 4, 4).c_str(), nullptr, 16);
    if (p != std::wstring::npos) pid = (uint16_t)wcstoul(s.substr(p + 4, 4).c_str(), nullptr, 16);
}

bool container_of_interface(const std::wstring& symlink, GUID& out) {
    wchar_t inst[512] = {};
    ULONG size = sizeof(inst);
    DEVPROPTYPE type = 0;
    if (CM_Get_Device_Interface_PropertyW(symlink.c_str(), &DEVPKEY_Device_InstanceId, &type, (PBYTE)inst, &size, 0) !=
        CR_SUCCESS)
        return false;
    DEVINST dev = 0;
    if (CM_Locate_DevNodeW(&dev, inst, CM_LOCATE_DEVNODE_NORMAL) != CR_SUCCESS) return false;
    size = sizeof(GUID);
    return CM_Get_DevNode_PropertyW(dev, &DEVPKEY_Device_ContainerId, &type, (PBYTE)&out, &size, 0) == CR_SUCCESS &&
           type == DEVPROP_TYPE_GUID;
}

void probe_modes(IMFActivate* act, DeviceInfo& info) {
    IMFMediaSource* source = nullptr;
    if (FAILED(act->ActivateObject(IID_PPV_ARGS(&source)))) return;
    IMFSourceReader* reader = nullptr;
    if (SUCCEEDED(MFCreateSourceReaderFromMediaSource(source, nullptr, &reader))) {
        VideoMode chosen;
        std::string err;
        if (pick_capture_mode(reader, 2160, chosen, err)) info.best = chosen;
        reader->Release();
    }
    source->Shutdown();
    source->Release();
    act->ShutdownObject();
}

}  // namespace

// Puntuacion de "esto es una capturadora". Publica para poder probarla sin hardware.
int score_device(DeviceInfo& d) {
    std::wstring name = lower(d.name), link = lower(d.symlink);
    d.reasons.clear();
    int score = 0;
    d.is_virtual = link.rfind(L"\\\\?\\root#", 0) == 0 || link.rfind(L"\\\\?\\swd#", 0) == 0 ||
                   contains_any(name, {L"virtual", L"iriun", L"droidcam", L"obs ", L"nvidia broadcast", L"camo",
                                       L"epoccam", L"snap camera", L"xsplit", L"manycam", L"ivcam"});
    if (d.is_virtual) {
        d.reasons.push_back("cámara virtual: descartada");
        d.score = -100;
        return d.score;
    }
    parse_vid_pid(d.symlink, d.vid, d.pid);
    // Fabricantes de chips y marcas de capturadoras
    struct KnownVid { uint16_t vid; const char* who; };
    static const KnownVid known[] = {
        {0x534D, "chip MacroSilicon (MS2109/MS2130)"}, {0x345F, "chip MacroSilicon (MS2130)"},
        {0x0FD9, "Elgato"}, {0x07CA, "AVerMedia"}, {0x2935, "Magewell"}, {0x1532, "Razer"},
        {0x1E4E, "chip Etron/EzCap"}, {0x32ED, "chip de capturadora genérica"}, {0x1164, "YUAN"},
    };
    for (auto& k : known) {
        if (d.vid == k.vid) {
            score += 60;
            d.reasons.push_back(k.who);
            break;
        }
    }
    std::wstring hit;
    bool capture_word = contains_any(name, {L"capture", L"captura", L"hdmi", L"cam link", L"game", L"live gamer",
                                            L"elgato", L"avermedia", L"magewell", L"hd60", L"4k60", L"ezcap",
                                            L"ripsaw", L"genki", L"shadowcast", L"usb3 video", L"usb video",
                                            L"video capture", L"uvc capture"}, &hit);
    if (capture_word) {
        score += hit == L"usb video" ? 25 : 40;
        d.reasons.push_back("nombre de capturadora");
    } else if (contains_any(name, {L"webcam", L"camera", L"cámara", L"camara", L"integrated", L"facetime",
                                   L"user facing", L" ir ", L"infrared", L"hello", L"cam"})) {
        score -= 40;
        d.reasons.push_back("parece una webcam");
    }
    if (d.best.fps >= 49 && d.best.height >= 1080) {
        score += 20;
        d.reasons.push_back("1080p a 60 fps");
    }
    if (!d.audio_id.empty()) {
        score += 15;
        d.reasons.push_back("audio HDMI emparejado");
    }
    d.score = score;
    return score;
}

bool pick_capture_mode(void* reader_ptr, int max_height, VideoMode& chosen, std::string& error) {
    auto reader = static_cast<IMFSourceReader*>(reader_ptr);
    bool found = false;
    for (DWORD i = 0;; ++i) {
        IMFMediaType* type = nullptr;
        HRESULT hr = reader->GetNativeMediaType((DWORD)MF_SOURCE_READER_FIRST_VIDEO_STREAM, i, &type);
        if (hr == MF_E_NO_MORE_TYPES) break;
        if (FAILED(hr)) {
            error = "No se pudieron leer los formatos del dispositivo";
            break;
        }
        GUID sub{};
        UINT32 w = 0, h = 0, num = 0, den = 1;
        type->GetGUID(MF_MT_SUBTYPE, &sub);
        MFGetAttributeSize(type, MF_MT_FRAME_SIZE, &w, &h);
        MFGetAttributeRatio(type, MF_MT_FRAME_RATE, &num, &den);
        type->Release();
        VideoMode m;
        m.width = (int)w;
        m.height = (int)h;
        m.fps = den ? (double)num / den : 0;
        m.subtype = subtype_name(sub);
        bool usable = is_uncompressed(m.subtype) || m.subtype == "MJPG";
        if (!usable || w == 0 || h == 0) continue;
        if (!found || better_mode(m, chosen, max_height)) {
            chosen = m;
            found = true;
        }
    }
    if (!found && error.empty()) error = "El dispositivo no ofrece ningún formato de vídeo compatible";
    // Si el mismo modo existe como NV12 y como MJPG y no como YUY2, el NV12 lo decodifica
    // Windows del MJPEG (tipico de chips USB 2.0 como el MS2109): colores de JPEG.
    if (found && chosen.subtype == "NV12") {
        bool mjpg = false, yuy2 = false;
        for (DWORD i = 0;; ++i) {
            IMFMediaType* type = nullptr;
            if (FAILED(reader->GetNativeMediaType((DWORD)MF_SOURCE_READER_FIRST_VIDEO_STREAM, i, &type))) break;
            GUID sub{};
            UINT32 w = 0, h = 0, num = 0, den = 1;
            type->GetGUID(MF_MT_SUBTYPE, &sub);
            MFGetAttributeSize(type, MF_MT_FRAME_SIZE, &w, &h);
            MFGetAttributeRatio(type, MF_MT_FRAME_RATE, &num, &den);
            type->Release();
            if ((int)w != chosen.width || (int)h != chosen.height || !den ||
                std::abs((double)num / den - chosen.fps) > 0.5)
                continue;
            if (sub == MFVideoFormat_MJPG) mjpg = true;
            if (sub == MFVideoFormat_YUY2) yuy2 = true;
        }
        chosen.from_jpeg = mjpg && !yuy2;
    }
    if (found && chosen.subtype == "MJPG") chosen.from_jpeg = true;
    return found;
}

std::string advertised_tiers(void* reader_ptr) {
    auto reader = static_cast<IMFSourceReader*>(reader_ptr);
    std::map<int, double, std::greater<int>> best;   // alto -> fps maximos anunciados
    for (DWORD i = 0;; ++i) {
        IMFMediaType* type = nullptr;
        if (FAILED(reader->GetNativeMediaType((DWORD)MF_SOURCE_READER_FIRST_VIDEO_STREAM, i, &type))) break;
        GUID sub{};
        UINT32 w = 0, h = 0, num = 0, den = 1;
        type->GetGUID(MF_MT_SUBTYPE, &sub);
        MFGetAttributeSize(type, MF_MT_FRAME_SIZE, &w, &h);
        MFGetAttributeRatio(type, MF_MT_FRAME_RATE, &num, &den);
        type->Release();
        std::string name = subtype_name(sub);
        if (!(is_uncompressed(name) || name == "MJPG") || !h || !den) continue;
        double fps = (double)num / den;
        auto it = best.find((int)h);
        if (it == best.end() || fps > it->second) best[(int)h] = fps;
    }
    std::string out;
    char item[32];
    for (auto& [h, fps] : best) {
        snprintf(item, sizeof(item), "%s%d:%.0f", out.empty() ? "" : ",", h, fps);
        out += item;
    }
    return out;
}

std::wstring find_audio_endpoint(const std::wstring& video_symlink, const std::wstring& video_name,
                                 std::wstring& audio_name) {
    GUID container{};
    bool have_container = container_of_interface(video_symlink, container);
    IMMDeviceEnumerator* en = nullptr;
    if (FAILED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, IID_PPV_ARGS(&en)))) return L"";
    IMMDeviceCollection* col = nullptr;
    std::wstring found_id, by_name_id, by_name_name;
    std::wstring vname = lower(video_name);
    if (SUCCEEDED(en->EnumAudioEndpoints(eCapture, DEVICE_STATE_ACTIVE, &col))) {
        UINT n = 0;
        col->GetCount(&n);
        for (UINT i = 0; i < n && found_id.empty(); ++i) {
            IMMDevice* dev = nullptr;
            if (FAILED(col->Item(i, &dev))) continue;
            IPropertyStore* props = nullptr;
            LPWSTR id = nullptr;
            dev->GetId(&id);
            if (SUCCEEDED(dev->OpenPropertyStore(STGM_READ, &props))) {
                PROPVARIANT v;
                PropVariantInit(&v);
                std::wstring fname;
                if (SUCCEEDED(props->GetValue(PKEY_Device_FriendlyName, &v)) && v.vt == VT_LPWSTR) fname = v.pwszVal;
                PropVariantClear(&v);
                if (have_container && SUCCEEDED(props->GetValue(PKEY_Device_ContainerId, &v)) && v.vt == VT_CLSID &&
                    v.puuid && IsEqualGUID(*v.puuid, container)) {
                    found_id = id ? id : L"";
                    audio_name = fname;
                }
                PropVariantClear(&v);
                // Respaldo: el endpoint suele llamarse "Digital Audio Interface (<nombre del video>)"
                if (found_id.empty() && by_name_id.empty() && !vname.empty() &&
                    lower(fname).find(L"(" + vname + L")") != std::wstring::npos) {
                    by_name_id = id ? id : L"";
                    by_name_name = fname;
                }
                props->Release();
            }
            if (id) CoTaskMemFree(id);
            dev->Release();
        }
        col->Release();
    }
    en->Release();
    if (found_id.empty() && !by_name_id.empty()) {
        found_id = by_name_id;
        audio_name = by_name_name;
    }
    return found_id;
}

std::vector<DeviceInfo> enumerate_devices(bool probe) {
    std::vector<DeviceInfo> out;
    IMFAttributes* attr = nullptr;
    if (FAILED(MFCreateAttributes(&attr, 1))) return out;
    attr->SetGUID(MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE, MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE_VIDCAP_GUID);
    IMFActivate** acts = nullptr;
    UINT32 count = 0;
    if (SUCCEEDED(MFEnumDeviceSources(attr, &acts, &count))) {
        for (UINT32 i = 0; i < count; ++i) {
            DeviceInfo d;
            WCHAR* s = nullptr;
            UINT32 len = 0;
            if (SUCCEEDED(acts[i]->GetAllocatedString(MF_DEVSOURCE_ATTRIBUTE_FRIENDLY_NAME, &s, &len))) {
                d.name = s;
                CoTaskMemFree(s);
            }
            if (SUCCEEDED(acts[i]->GetAllocatedString(MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE_VIDCAP_SYMBOLIC_LINK, &s, &len))) {
                d.symlink = s;
                CoTaskMemFree(s);
            }
            std::wstring l = lower(d.symlink);
            bool virt = l.rfind(L"\\\\?\\root#", 0) == 0 || l.rfind(L"\\\\?\\swd#", 0) == 0;
            if (!virt) d.audio_id = find_audio_endpoint(d.symlink, d.name, d.audio_name);
            // Solo se abre el dispositivo para ver sus formatos si podria ser una capturadora:
            // asi nunca se enciende (ni parpadea el LED de) la webcam del portatil.
            if (probe && !virt && score_device(d) > 0) probe_modes(acts[i], d);
            score_device(d);
            out.push_back(d);
            acts[i]->Release();
        }
        CoTaskMemFree(acts);
    }
    attr->Release();
    std::stable_sort(out.begin(), out.end(), [](const DeviceInfo& a, const DeviceInfo& b) { return a.score > b.score; });
    return out;
}

std::string devices_to_json(const std::vector<DeviceInfo>& devs) {
    std::string j = "[";
    for (size_t i = 0; i < devs.size(); ++i) {
        const auto& d = devs[i];
        char head[160];
        snprintf(head, sizeof(head), "{\"score\":%d,\"virtual\":%s,\"vid\":\"%04X\",\"pid\":\"%04X\",", d.score,
                 d.is_virtual ? "true" : "false", d.vid, d.pid);
        j += head;
        j += "\"name\":\"" + json_escape(to_utf8(d.name)) + "\",";
        j += "\"symlink\":\"" + json_escape(to_utf8(d.symlink)) + "\",";
        j += "\"audio\":\"" + json_escape(to_utf8(d.audio_name)) + "\",";
        char mode[160];
        snprintf(mode, sizeof(mode), "\"mode\":{\"width\":%d,\"height\":%d,\"fps\":%.2f,\"subtype\":\"%s\"},",
                 d.best.width, d.best.height, d.best.fps, d.best.subtype.c_str());
        j += mode;
        j += "\"reasons\":[";
        for (size_t r = 0; r < d.reasons.size(); ++r) {
            if (r) j += ",";
            j += "\"" + json_escape(d.reasons[r]) + "\"";
        }
        j += "]}";
        if (i + 1 < devs.size()) j += ",";
    }
    return j + "]";
}
