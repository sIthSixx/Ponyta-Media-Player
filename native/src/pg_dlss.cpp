// Kimera Studio - Licencia GPL-3.0 con excepcion para enlazar el SDK de NVIDIA DLSS.
// This software contains source code provided by NVIDIA Corporation (cabeceras del NGX SDK).
#include "pg_dlss.h"
#include "pg_internal.h"

#ifdef PG_HAVE_DLSS
#include <nvsdk_ngx.h>
#include <nvsdk_ngx_helpers.h>
#include <nvsdk_ngx_helpers_d3d.h>
#include <vector>

namespace {
// Identificador propio de Ponyta para NGX (no es de ningun juego)
constexpr char kProjectId[] = "6f1d2c8a-3b47-4e95-9a0c-7d2e5b81f4c3";

std::wstring module_dir() {
    HMODULE self = nullptr;
    GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                       reinterpret_cast<LPCWSTR>(&module_dir), &self);
    wchar_t path[MAX_PATH] = {};
    GetModuleFileNameW(self, path, MAX_PATH);
    std::wstring p = path;
    size_t cut = p.find_last_of(L"\\/");
    return cut == std::wstring::npos ? L"." : p.substr(0, cut);
}
}  // namespace

bool Dlss::init(ID3D11Device* dev, std::string& why) {
    shutdown();
    dev_ = dev;
    static std::wstring dir = module_dir();   // nvngx_dlss.dll va junto a ponyta_gaming.dll
    static const wchar_t* paths[] = {dir.c_str()};
    NVSDK_NGX_FeatureCommonInfo info = {};
    info.PathListInfo.Path = paths;
    info.PathListInfo.Length = 1;
    info.LoggingInfo.MinimumLoggingLevel = NVSDK_NGX_LOGGING_LEVEL_OFF;
    wchar_t tmp[MAX_PATH] = {};
    GetTempPathW(MAX_PATH, tmp);
    NVSDK_NGX_Result r = NVSDK_NGX_D3D11_Init_with_ProjectID(kProjectId, NVSDK_NGX_ENGINE_TYPE_CUSTOM, "2.0", tmp,
                                                            dev, &info);
    if (NVSDK_NGX_FAILED(r)) {
        why = "necesita una gráfica NVIDIA RTX con un driver reciente";
        dev_ = nullptr;
        return false;
    }
    NVSDK_NGX_Parameter* p = nullptr;
    if (NVSDK_NGX_FAILED(NVSDK_NGX_D3D11_GetCapabilityParameters(&p)) || !p) {
        why = "el driver no informa de DLSS";
        NVSDK_NGX_D3D11_Shutdown1(dev);
        dev_ = nullptr;
        return false;
    }
    params_ = p;
    int available = 0;
    NVSDK_NGX_Parameter_GetI(p, NVSDK_NGX_Parameter_SuperSampling_Available, &available);
    if (!available) {
        int needs_driver = 0;
        NVSDK_NGX_Parameter_GetI(p, NVSDK_NGX_Parameter_SuperSampling_NeedsUpdatedDriver, &needs_driver);
        why = needs_driver ? "actualiza el driver de NVIDIA" : "esta gráfica no tiene DLSS";
        shutdown();
        return false;
    }
    ok_ = true;
    return true;
}

void Dlss::release_feature() {
    if (handle_) NVSDK_NGX_D3D11_ReleaseFeature(static_cast<NVSDK_NGX_Handle*>(handle_));
    handle_ = nullptr;
    fs_w_ = fs_h_ = fo_w_ = fo_h_ = 0;
    quality_ = -1;
    safe_release(depth_);
    dw_ = dh_ = 0;
}

void Dlss::shutdown() {
    release_feature();
    if (params_) NVSDK_NGX_D3D11_DestroyParameters(static_cast<NVSDK_NGX_Parameter*>(params_));
    params_ = nullptr;
    if (dev_) NVSDK_NGX_D3D11_Shutdown1(dev_);
    dev_ = nullptr;
    ok_ = false;
}

bool Dlss::ensure_depth(int w, int h) {
    if (depth_ && dw_ == w && dh_ == h) return true;
    safe_release(depth_);
    // Profundidad plana: el video no la trae (todo "a la misma distancia")
    D3D11_TEXTURE2D_DESC td = {};
    td.Width = (UINT)w;
    td.Height = (UINT)h;
    td.MipLevels = 1;
    td.ArraySize = 1;
    td.Format = DXGI_FORMAT_R32_FLOAT;
    td.SampleDesc.Count = 1;
    td.Usage = D3D11_USAGE_IMMUTABLE;
    td.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    std::vector<float> zeros((size_t)w * h, 0.5f);
    D3D11_SUBRESOURCE_DATA init = {zeros.data(), (UINT)(w * sizeof(float)), 0};
    if (FAILED(dev_->CreateTexture2D(&td, &init, &depth_))) return false;
    dw_ = w;
    dh_ = h;
    return true;
}

bool Dlss::ensure_feature(ID3D11DeviceContext* ctx, int src_w, int src_h, int out_w, int out_h) {
    if (handle_ && src_w == fs_w_ && src_h == fs_h_ && out_w == fo_w_ && out_h == fo_h_) return true;
    if (handle_) {
        NVSDK_NGX_D3D11_ReleaseFeature(static_cast<NVSDK_NGX_Handle*>(handle_));
        handle_ = nullptr;
    }
    auto* p = static_cast<NVSDK_NGX_Parameter*>(params_);
    // El tamano de entrada lo fija la consola: se elige el modo de DLSS que lo admite para esta salida
    const NVSDK_NGX_PerfQuality_Value order[] = {NVSDK_NGX_PerfQuality_Value_MaxQuality,
                                                 NVSDK_NGX_PerfQuality_Value_Balanced,
                                                 NVSDK_NGX_PerfQuality_Value_MaxPerf,
                                                 NVSDK_NGX_PerfQuality_Value_UltraPerformance,
                                                 NVSDK_NGX_PerfQuality_Value_DLAA};
    int chosen = -1;
    for (auto q : order) {
        unsigned ow = 0, oh = 0, maxw = 0, maxh = 0, minw = 0, minh = 0;
        float sharp = 0;
        if (NVSDK_NGX_FAILED(NGX_DLSS_GET_OPTIMAL_SETTINGS(p, (unsigned)out_w, (unsigned)out_h, q, &ow, &oh, &maxw,
                                                           &maxh, &minw, &minh, &sharp)))
            continue;
        if (!ow) continue;
        if ((unsigned)src_w >= minw && (unsigned)src_w <= maxw && (unsigned)src_h >= minh && (unsigned)src_h <= maxh) {
            chosen = (int)q;
            break;
        }
    }
    if (chosen < 0) return false;
    NVSDK_NGX_DLSS_Create_Params cp = {};
    cp.Feature.InWidth = (unsigned)src_w;
    cp.Feature.InHeight = (unsigned)src_h;
    cp.Feature.InTargetWidth = (unsigned)out_w;
    cp.Feature.InTargetHeight = (unsigned)out_h;
    cp.Feature.InPerfQualityValue = (NVSDK_NGX_PerfQuality_Value)chosen;
    cp.InFeatureCreateFlags = NVSDK_NGX_DLSS_Feature_Flags_MVLowRes | NVSDK_NGX_DLSS_Feature_Flags_AutoExposure;
    NVSDK_NGX_Handle* h = nullptr;
    if (NVSDK_NGX_FAILED(NGX_D3D11_CREATE_DLSS_EXT(ctx, &h, p, &cp)) || !h) return false;
    handle_ = h;
    fs_w_ = src_w;
    fs_h_ = src_h;
    fo_w_ = out_w;
    fo_h_ = out_h;
    quality_ = chosen;
    pg_log("render: DLSS listo %dx%d -> %dx%d (modo %d)", src_w, src_h, out_w, out_h, chosen);
    return true;
}

bool Dlss::evaluate(ID3D11DeviceContext* ctx, ID3D11Resource* color, int src_w, int src_h, ID3D11Resource* mv,
                    ID3D11Resource* out, int out_w, int out_h, bool reset, std::string& mode) {
    if (!ok_ || !ensure_depth(src_w, src_h)) return false;
    bool fresh = !handle_ || src_w != fs_w_ || src_h != fs_h_ || out_w != fo_w_ || out_h != fo_h_;
    if (!ensure_feature(ctx, src_w, src_h, out_w, out_h)) return false;
    static const char* names[] = {"Rendimiento", "Equilibrado", "Calidad", "Ultra rendimiento", "Ultra calidad", "DLAA"};
    mode = quality_ >= 0 && quality_ <= 5 ? names[quality_] : "";
    NVSDK_NGX_D3D11_DLSS_Eval_Params ep = {};
    ep.Feature.pInColor = color;
    ep.Feature.pInOutput = out;
    ep.pInDepth = depth_;
    ep.pInMotionVectors = mv;
    ep.InJitterOffsetX = 0;
    ep.InJitterOffsetY = 0;
    ep.InReset = (reset || fresh) ? 1 : 0;
    ep.InMVScaleX = 1.0f;
    ep.InMVScaleY = 1.0f;
    ep.InRenderSubrectDimensions.Width = (unsigned)src_w;
    ep.InRenderSubrectDimensions.Height = (unsigned)src_h;
    return NVSDK_NGX_SUCCEED(
        NGX_D3D11_EVALUATE_DLSS_EXT(ctx, static_cast<NVSDK_NGX_Handle*>(handle_),
                                    static_cast<NVSDK_NGX_Parameter*>(params_), &ep));
}

#else   // sin el kit de NVIDIA

bool Dlss::init(ID3D11Device*, std::string& why) { why = "esta versión de Ponyta se compiló sin DLSS"; return false; }
void Dlss::shutdown() {}
void Dlss::release_feature() {}
bool Dlss::ensure_feature(ID3D11DeviceContext*, int, int, int, int) { return false; }
bool Dlss::ensure_depth(int, int) { return false; }
bool Dlss::evaluate(ID3D11DeviceContext*, ID3D11Resource*, int, int, ID3D11Resource*, ID3D11Resource*, int, int, bool,
                    std::string&) { return false; }
#endif
