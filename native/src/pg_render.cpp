// Render Direct3D 11: YCbCr -> RGB con la matriz y el rango correctos, y presentacion
// "justo a tiempo" (swapchain flip con latencia maxima de 1 fotograma).
// Kimera Studio - Licencia GPL-3.0
#include "pg_internal.h"

#include <avrt.h>
#include <d3d11_1.h>
#include <d3dcompiler.h>
#include <dwmapi.h>
#include <dxgi1_6.h>
#include <algorithm>
#include <cmath>
#include <cstdio>

#include "pg_fsr_easu.h"   // generados por fxc desde shaders/pg_fsr.hlsl (AMD FSR 1)
#include "pg_fsr_rcas.h"
#include "pg_framegen.h"
#include "pg_trace.h"
#include "pg_dlss.h"
#include "pg_fsr3fg.h"

namespace {

// Extension del driver de NVIDIA para RTX Video Super Resolution en el procesador de video de
// D3D11 (la misma que usan los navegadores y mpv). No necesita ningun SDK: si el driver no la
// conoce, simplemente no hace nada.
const GUID kNvidiaPpeInterface = {0xd43ce1b3, 0x1f4b, 0x48ac, {0xba, 0xee, 0xc3, 0xc2, 0x53, 0x75, 0xe6, 0xf7}};
struct NvidiaStreamExt {
    UINT version;   // 1
    UINT method;    // 2 = super resolucion
    UINT enable;
};
constexpr UINT kVendorNvidia = 0x10DE;

// Constantes de AMD FSR 1 (mismo calculo que FsrEasuCon / FsrRcasCon de ffx_fsr1.h)
struct FsrConstants {
    uint32_t con0[4], con1[4], con2[4], con3[4], rcas[4];
    int32_t origin[4];
};
uint32_t f2u(float f) { uint32_t u; memcpy(&u, &f, 4); return u; }
void fsr_constants(FsrConstants& c, float in_w, float in_h, float out_w, float out_h, float sharpness_stops, int ox, int oy) {
    c.con0[0] = f2u(in_w / out_w);
    c.con0[1] = f2u(in_h / out_h);
    c.con0[2] = f2u(0.5f * in_w / out_w - 0.5f);
    c.con0[3] = f2u(0.5f * in_h / out_h - 0.5f);
    c.con1[0] = f2u(1.f / in_w);
    c.con1[1] = f2u(1.f / in_h);
    c.con1[2] = f2u(1.f / in_w);
    c.con1[3] = f2u(-1.f / in_h);
    c.con2[0] = f2u(-1.f / in_w);
    c.con2[1] = f2u(2.f / in_h);
    c.con2[2] = f2u(1.f / in_w);
    c.con2[3] = f2u(2.f / in_h);
    c.con3[0] = f2u(0.f);
    c.con3[1] = f2u(4.f / in_h);
    c.con3[2] = c.con3[3] = 0;
    c.rcas[0] = f2u(exp2f(-sharpness_stops));
    c.rcas[1] = c.rcas[2] = c.rcas[3] = 0;   // solo los usa la version de 16 bits
    c.origin[0] = ox;
    c.origin[1] = oy;
    c.origin[2] = c.origin[3] = 0;
}

struct Params {
    float coefR[4], coefG[4], coefB[4];
    float yuvOff[4];
    float srcSize[2];
    float pad[2];
};

void fill_params(Params& p, int matrix, int range, int w, int h) {
    double kr = matrix == 2 ? 0.299 : 0.2126;
    double kb = matrix == 2 ? 0.114 : 0.0722;
    double kg = 1.0 - kr - kb;
    float r[4] = {1.f, 0.f, (float)(2 * (1 - kr)), 0.f};
    float g[4] = {1.f, (float)(-2 * (1 - kb) * kb / kg), (float)(-2 * (1 - kr) * kr / kg), 0.f};
    float b[4] = {1.f, (float)(2 * (1 - kb)), 0.f, 0.f};
    memcpy(p.coefR, r, sizeof(r));
    memcpy(p.coefG, g, sizeof(g));
    memcpy(p.coefB, b, sizeof(b));
    if (range == NR_FULL) {
        p.yuvOff[0] = 0.f;
        p.yuvOff[1] = 1.f;
        p.yuvOff[2] = 1.f;
    } else {
        p.yuvOff[0] = 16.f / 255.f;
        p.yuvOff[1] = 255.f / 219.f;
        p.yuvOff[2] = 255.f / 224.f;
    }
    p.yuvOff[3] = 0.f;
    p.srcSize[0] = (float)w;
    p.srcSize[1] = (float)h;
    p.pad[0] = p.pad[1] = 0.f;
}

struct D3D {
    ID3D11Device* dev = nullptr;
    ID3D11DeviceContext* ctx = nullptr;
    IDXGISwapChain2* swap = nullptr;
    HANDLE waitable = nullptr;
    ID3D11RenderTargetView* back_rtv = nullptr;
    ID3D11VertexShader* vs = nullptr;
    ID3D11PixelShader *ps_yuy2 = nullptr, *ps_nv12 = nullptr, *ps_copy = nullptr;
    ID3D11SamplerState *linear = nullptr, *point = nullptr;
    ID3D11Buffer* cb = nullptr;
    // texturas de la fuente
    ID3D11Texture2D *src0 = nullptr, *src1 = nullptr;
    ID3D11ShaderResourceView *src0_srv = nullptr, *src1_srv = nullptr;
    int src_w = 0, src_h = 0, src_fmt = -1;
    // RGB a resolucion nativa (aqui se engancharan el reescalado y la generacion de fotogramas)
    ID3D11Texture2D* rgb = nullptr;
    ID3D11RenderTargetView* rgb_rtv = nullptr;
    ID3D11ShaderResourceView* rgb_srv = nullptr;
    UINT swap_flags = 0;
    int out_w = 0, out_h = 0;
    UINT vendor = 0;
    // Procesador de video (RTX Video Super Resolution)
    ID3D11VideoDevice* vdev = nullptr;
    ID3D11VideoContext* vctx = nullptr;
    ID3D11VideoProcessorEnumerator* vpe = nullptr;
    ID3D11VideoProcessor* vp = nullptr;
    ID3D11Texture2D* vin = nullptr;                 // fotograma NV12/YUY2 tal cual (en la GPU)
    ID3D11Texture2D* vin_stage = nullptr;           // copia intermedia que escribe la CPU
    ID3D11VideoProcessorInputView* vin_view = nullptr;
    ID3D11VideoProcessorOutputView* vout_view = nullptr;   // el back buffer
    int vp_in_w = 0, vp_in_h = 0, vp_in_fmt = -1, vp_out_w = 0, vp_out_h = 0;
    uint64_t vin_seq = 0;
    bool vp_failed = false;
    bool vp_checked = false;     // ya se comprobo si el driver aplica la superresolucion
    // AMD FSR 1: EASU escala a una textura intermedia del tamano final; RCAS la afila hacia la ventana
    ID3D11PixelShader *ps_easu = nullptr, *ps_rcas = nullptr;
    ID3D11Buffer* fsr_cb = nullptr;
    ID3D11Texture2D* fsr_tex = nullptr;
    ID3D11RenderTargetView* fsr_rtv = nullptr;
    ID3D11ShaderResourceView* fsr_srv = nullptr;
    int fsr_w = 0, fsr_h = 0;
    FsrConstants fsr_c = {};
    bool fsr_c_valid = false;

    void release_fsr_target() {
        safe_release(fsr_srv); safe_release(fsr_rtv); safe_release(fsr_tex);
        fsr_w = fsr_h = 0;
        fsr_c_valid = false;
    }

    void release_vp() {
        safe_release(vout_view); safe_release(vin_view); safe_release(vin); safe_release(vin_stage); safe_release(vp); safe_release(vpe);
        vp_in_w = vp_in_h = vp_out_w = vp_out_h = 0;
        vp_in_fmt = -1;
        vin_seq = 0;
        vp_checked = false;
    }

    void release_source() {
        safe_release(src0_srv); safe_release(src1_srv); safe_release(src0); safe_release(src1);
        safe_release(rgb_srv); safe_release(rgb_rtv); safe_release(rgb);
        src_w = src_h = 0;
        src_fmt = -1;
    }
    void release() {
        release_vp();
        release_fsr_target();
        safe_release(fsr_cb); safe_release(ps_rcas); safe_release(ps_easu);
        safe_release(vctx); safe_release(vdev);
        release_source();
        safe_release(back_rtv); safe_release(cb); safe_release(linear); safe_release(point);
        safe_release(ps_copy); safe_release(ps_nv12); safe_release(ps_yuy2); safe_release(vs);
        if (waitable) { CloseHandle(waitable); waitable = nullptr; }
        safe_release(swap); safe_release(ctx); safe_release(dev);
    }
};

HRESULT compile(const char* entry, const char* target, ID3DBlob** out, std::string& err) {
    ID3DBlob* errors = nullptr;
    HRESULT hr = D3DCompile(kShaderSource, strlen(kShaderSource), "ponyta_gaming", nullptr, nullptr, entry, target,
                            D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, out, &errors);
    if (errors) {
        err = std::string((const char*)errors->GetBufferPointer(), errors->GetBufferSize());
        errors->Release();
    }
    return hr;
}

bool make_texture(ID3D11Device* dev, int w, int h, DXGI_FORMAT fmt, ID3D11Texture2D** tex, ID3D11ShaderResourceView** srv) {
    D3D11_TEXTURE2D_DESC d = {};
    d.Width = (UINT)w;
    d.Height = (UINT)h;
    d.MipLevels = 1;
    d.ArraySize = 1;
    d.Format = fmt;
    d.SampleDesc.Count = 1;
    d.Usage = D3D11_USAGE_DYNAMIC;
    d.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    d.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    if (FAILED(dev->CreateTexture2D(&d, nullptr, tex))) return false;
    return SUCCEEDED(dev->CreateShaderResourceView(*tex, nullptr, srv));
}

void upload(ID3D11DeviceContext* ctx, ID3D11Texture2D* tex, const uint8_t* src, int row_bytes, int rows, int src_pitch) {
    D3D11_MAPPED_SUBRESOURCE m;
    if (FAILED(ctx->Map(tex, 0, D3D11_MAP_WRITE_DISCARD, 0, &m))) return;
    auto dst = (uint8_t*)m.pData;
    if ((int)m.RowPitch == src_pitch && src_pitch == row_bytes) memcpy(dst, src, (size_t)row_bytes * rows);
    else
        for (int r = 0; r < rows; ++r) memcpy(dst + (size_t)r * m.RowPitch, src + (size_t)r * src_pitch, row_bytes);
    ctx->Unmap(tex, 0);
}

// Prepara el procesador de video para escalar `in` (w x h, NV12/YUY2) a out_w x out_h con RTX VSR.
bool prepare_vp(D3D& d, int w, int h, int fmt, std::string& why) {
    if (!d.vdev) { why = "la gráfica no tiene procesador de vídeo"; return false; }
    if (d.vpe && d.vp_in_w == w && d.vp_in_h == h && d.vp_in_fmt == fmt && d.vp_out_w == d.out_w && d.vp_out_h == d.out_h &&
        d.vout_view)
        return true;
    bool same_input = d.vin && d.vp_in_w == w && d.vp_in_h == h && d.vp_in_fmt == fmt;
    safe_release(d.vout_view); safe_release(d.vp); safe_release(d.vpe);
    if (!same_input) { safe_release(d.vin_view); safe_release(d.vin); safe_release(d.vin_stage); d.vin_seq = 0; }
    D3D11_VIDEO_PROCESSOR_CONTENT_DESC cd = {};
    cd.InputFrameFormat = D3D11_VIDEO_FRAME_FORMAT_PROGRESSIVE;
    cd.InputWidth = (UINT)w;
    cd.InputHeight = (UINT)h;
    cd.OutputWidth = (UINT)d.out_w;
    cd.OutputHeight = (UINT)d.out_h;
    cd.InputFrameRate = {60, 1};
    cd.OutputFrameRate = {60, 1};
    cd.Usage = D3D11_VIDEO_USAGE_OPTIMAL_QUALITY;
    if (FAILED(d.vdev->CreateVideoProcessorEnumerator(&cd, &d.vpe)) ||
        FAILED(d.vdev->CreateVideoProcessor(d.vpe, 0, &d.vp))) {
        why = "no se pudo crear el procesador de vídeo";
        return false;
    }
    if (!d.vin) {
        D3D11_TEXTURE2D_DESC td = {};
        td.Width = (UINT)w;
        td.Height = (UINT)h;
        td.MipLevels = 1;
        td.ArraySize = 1;
        td.Format = fmt == PF_YUY2 ? DXGI_FORMAT_YUY2 : DXGI_FORMAT_NV12;
        td.SampleDesc.Count = 1;
        td.Usage = D3D11_USAGE_STAGING;
        td.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
        if (FAILED(d.dev->CreateTexture2D(&td, nullptr, &d.vin_stage))) { why = "textura de entrada no admitida"; return false; }
        UINT support = 0;
        d.vpe->CheckVideoProcessorFormat(td.Format, &support);
        if (!(support & D3D11_VIDEO_PROCESSOR_FORMAT_SUPPORT_INPUT)) { why = "el procesador de vídeo no acepta la señal"; return false; }
        td.Usage = D3D11_USAGE_DEFAULT;
        td.CPUAccessFlags = 0;
        D3D11_VIDEO_PROCESSOR_INPUT_VIEW_DESC iv = {};
        iv.ViewDimension = D3D11_VPIV_DIMENSION_TEXTURE2D;
        HRESULT hv = E_FAIL;
        // Segun el driver, la textura de entrada tiene que poder ser de render o de descodificador
        for (UINT bind : {(UINT)D3D11_BIND_RENDER_TARGET, (UINT)D3D11_BIND_DECODER, (UINT)D3D11_BIND_SHADER_RESOURCE, 0u}) {
            safe_release(d.vin_view);
            safe_release(d.vin);
            td.BindFlags = bind;
            if (FAILED(d.dev->CreateTexture2D(&td, nullptr, &d.vin))) continue;
            hv = d.vdev->CreateVideoProcessorInputView(d.vin, d.vpe, &iv, &d.vin_view);
            if (SUCCEEDED(hv)) break;
        }
        if (FAILED(hv)) {
            pg_log("render: CreateVideoProcessorInputView 0x%08lx", (unsigned long)hv);
            why = "el procesador de vídeo no acepta la señal";
            return false;
        }
    }
    ID3D11Texture2D* back = nullptr;
    d.swap->GetBuffer(0, IID_PPV_ARGS(&back));
    D3D11_VIDEO_PROCESSOR_OUTPUT_VIEW_DESC ov = {};
    ov.ViewDimension = D3D11_VPOV_DIMENSION_TEXTURE2D;
    HRESULT hr = d.vdev->CreateVideoProcessorOutputView(back, d.vpe, &ov, &d.vout_view);
    back->Release();
    if (FAILED(hr)) { why = "el procesador de vídeo no puede dibujar en la ventana"; return false; }
    // Sin retoques automaticos del driver: solo escalado
    d.vctx->VideoProcessorSetStreamAutoProcessingMode(d.vp, 0, FALSE);
    d.vctx->VideoProcessorSetStreamFrameFormat(d.vp, 0, D3D11_VIDEO_FRAME_FORMAT_PROGRESSIVE);
    D3D11_VIDEO_COLOR black = {};
    black.RGBA.A = 1.f;
    d.vctx->VideoProcessorSetOutputBackgroundColor(d.vp, FALSE, &black);
    D3D11_VIDEO_PROCESSOR_COLOR_SPACE out_cs = {};
    out_cs.RGB_Range = 0;   // 0-255
    d.vctx->VideoProcessorSetOutputColorSpace(d.vp, &out_cs);
    NvidiaStreamExt ext = {1, 2, 1};
    hr = d.vctx->VideoProcessorSetStreamExtension(d.vp, 0, &kNvidiaPpeInterface, sizeof(ext), &ext);
    if (FAILED(hr)) { why = "el driver no admite RTX Video Super Resolution"; return false; }
    d.vp_in_w = w;
    d.vp_in_h = h;
    d.vp_in_fmt = fmt;
    d.vp_out_w = d.out_w;
    d.vp_out_h = d.out_h;
    pg_log("render: RTX Video Super Resolution activado (%dx%d -> ventana %dx%d)", w, h, d.out_w, d.out_h);
    return true;
}

// Copia el fotograma a la textura de entrada del procesador de video
void upload_vp(D3D& d, const Frame& f) {
    D3D11_MAPPED_SUBRESOURCE m;
    if (FAILED(d.ctx->Map(d.vin_stage, 0, D3D11_MAP_WRITE, 0, &m))) return;
    auto dst = (uint8_t*)m.pData;
    const uint8_t* src = f.data.data();
    if (f.format == PF_YUY2) {
        for (int r = 0; r < f.height; ++r) memcpy(dst + (size_t)r * m.RowPitch, src + (size_t)r * f.pitch, (size_t)f.width * 2);
    } else {
        for (int r = 0; r < f.height; ++r) memcpy(dst + (size_t)r * m.RowPitch, src + (size_t)r * f.pitch, (size_t)f.width);
        uint8_t* uv = dst + (size_t)m.RowPitch * f.height;
        const uint8_t* suv = src + (size_t)f.pitch * f.height;
        for (int r = 0; r < f.height / 2; ++r) memcpy(uv + (size_t)r * m.RowPitch, suv + (size_t)r * f.pitch, (size_t)f.width);
    }
    d.ctx->Unmap(d.vin_stage, 0);
    d.ctx->CopyResource(d.vin, d.vin_stage);
}

// Cuanto tarda la GPU en un VideoProcessorBlt (ms), con la superresolucion pedida o no.
// Sirve para saber si el driver la aplica de verdad: si esta apagada en la NVIDIA App,
// pedirla no cuesta nada y el tiempo es el mismo que sin ella.
// Nitidez (media del gradiente) de un recorte central de lo que saca el procesador de video,
// pidiendo la superresolucion o no. Si el driver la aplica, la imagen sale bastante mas nitida;
// si esta apagada en la NVIDIA App, las dos salen iguales. Se hace una sola vez (es barato).
double vp_sharpness(D3D& d, BOOL enable, const D3D11_VIDEO_PROCESSOR_STREAM& st, RECT dst) {
    constexpr int kCrop = 256;
    NvidiaStreamExt ext = {1, 2, (UINT)enable};
    d.vctx->VideoProcessorSetStreamExtension(d.vp, 0, &kNvidiaPpeInterface, sizeof(ext), &ext);
    double result = -1;
    ID3D11Texture2D *tex = nullptr, *stage = nullptr;
    ID3D11VideoProcessorOutputView* view = nullptr;
    D3D11_TEXTURE2D_DESC td = {};
    td.Width = (UINT)d.out_w;
    td.Height = (UINT)d.out_h;
    td.MipLevels = 1;
    td.ArraySize = 1;
    td.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
    td.SampleDesc.Count = 1;
    td.BindFlags = D3D11_BIND_RENDER_TARGET;
    D3D11_VIDEO_PROCESSOR_OUTPUT_VIEW_DESC ov = {};
    ov.ViewDimension = D3D11_VPOV_DIMENSION_TEXTURE2D;
    if (SUCCEEDED(d.dev->CreateTexture2D(&td, nullptr, &tex)) &&
        SUCCEEDED(d.vdev->CreateVideoProcessorOutputView(tex, d.vpe, &ov, &view))) {
        td.Width = td.Height = kCrop;
        td.BindFlags = 0;
        td.Usage = D3D11_USAGE_STAGING;
        td.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
        if (SUCCEEDED(d.dev->CreateTexture2D(&td, nullptr, &stage)) &&
            SUCCEEDED(d.vctx->VideoProcessorBlt(d.vp, view, 0, 1, &st))) {
            LONG cx = (dst.left + dst.right) / 2 - kCrop / 2, cy = (dst.top + dst.bottom) / 2 - kCrop / 2;
            D3D11_BOX box = {(UINT)std::max<LONG>(cx, 0), (UINT)std::max<LONG>(cy, 0), 0, 0, 0, 1};
            box.right = box.left + kCrop;
            box.bottom = box.top + kCrop;
            if (box.right <= (UINT)d.out_w && box.bottom <= (UINT)d.out_h) {
                d.ctx->CopySubresourceRegion(stage, 0, 0, 0, 0, tex, 0, &box);
                D3D11_MAPPED_SUBRESOURCE m;
                if (SUCCEEDED(d.ctx->Map(stage, 0, D3D11_MAP_READ, 0, &m))) {
                    double sum = 0;
                    for (int y = 0; y < kCrop - 1; ++y) {
                        auto row = (const uint8_t*)m.pData + (size_t)y * m.RowPitch;
                        auto next = row + m.RowPitch;
                        for (int x = 0; x < kCrop - 1; ++x) {
                            int g = row[x * 4 + 1], gx = row[(x + 1) * 4 + 1], gy = next[x * 4 + 1];
                            sum += std::abs(g - gx) + std::abs(g - gy);
                        }
                    }
                    d.ctx->Unmap(stage, 0);
                    result = sum / ((kCrop - 1) * (kCrop - 1) * 2.0);
                }
            }
        }
    }
    safe_release(view); safe_release(stage); safe_release(tex);
    ext.enable = 1;
    d.vctx->VideoProcessorSetStreamExtension(d.vp, 0, &kNvidiaPpeInterface, sizeof(ext), &ext);
    return result;
}

// Diagnostico: PG_DUMP_FRAME=ruta.bmp guarda lo que se ve en la ventana tras ~2 s
void dump_backbuffer(D3D& d, const char* path) {
    ID3D11Texture2D* back = nullptr;
    d.swap->GetBuffer(0, IID_PPV_ARGS(&back));
    D3D11_TEXTURE2D_DESC td;
    back->GetDesc(&td);
    td.Usage = D3D11_USAGE_STAGING;
    td.BindFlags = 0;
    td.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    td.MiscFlags = 0;
    ID3D11Texture2D* st = nullptr;
    if (SUCCEEDED(d.dev->CreateTexture2D(&td, nullptr, &st))) {
        d.ctx->CopyResource(st, back);
        D3D11_MAPPED_SUBRESOURCE m;
        FILE* f = nullptr;
        if (SUCCEEDED(d.ctx->Map(st, 0, D3D11_MAP_READ, 0, &m)) && fopen_s(&f, path, "wb") == 0 && f) {
            BITMAPFILEHEADER fh = {};
            BITMAPINFOHEADER ih = {};
            ih.biSize = sizeof(ih);
            ih.biWidth = (LONG)td.Width;
            ih.biHeight = -(LONG)td.Height;
            ih.biPlanes = 1;
            ih.biBitCount = 32;
            fh.bfType = 0x4D42;
            fh.bfOffBits = sizeof(fh) + sizeof(ih);
            fh.bfSize = fh.bfOffBits + td.Width * td.Height * 4;
            fwrite(&fh, sizeof(fh), 1, f);
            fwrite(&ih, sizeof(ih), 1, f);
            for (UINT r = 0; r < td.Height; ++r) fwrite((uint8_t*)m.pData + (size_t)r * m.RowPitch, 4, td.Width, f);
            fclose(f);
            d.ctx->Unmap(st, 0);
            pg_log("render: fotograma guardado en %s", path);
        }
        st->Release();
    }
    back->Release();
}

}  // namespace

bool Renderer::start(HWND hwnd, FrameMailbox* box, RenderOptions* opts) {
    stop();
    hwnd_ = hwnd;
    box_ = box;
    opts_ = opts;
    stop_ = false;
    stats_.presented = 0;
    wake_ = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    RECT rc{};
    GetClientRect(hwnd, &rc);
    req_w_ = std::max<LONG>(rc.right - rc.left, 16);
    req_h_ = std::max<LONG>(rc.bottom - rc.top, 16);
    thread_ = std::thread(&Renderer::run, this);
    return true;
}

void Renderer::stop() {
    stop_ = true;
    if (wake_) SetEvent(wake_);
    if (thread_.joinable()) thread_.join();
    if (wake_) { CloseHandle(wake_); wake_ = nullptr; }
}

void Renderer::resize(int w, int h) {
    req_w_ = std::max(w, 16);
    req_h_ = std::max(h, 16);
    if (wake_) SetEvent(wake_);
}

void Renderer::run() {
    CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    DWORD task = 0;
    HANDLE avrt = AvSetMmThreadCharacteristicsW(L"Games", &task);
    D3D d;
    std::string err;
    auto fail = [&](const std::string& msg) {
        std::lock_guard<std::mutex> lock(stats_.text_mutex);
        stats_.error = msg;
        pg_log("render: %s", msg.c_str());
    };

    do {
        // GPU de alto rendimiento (en portatiles, la dedicada: la necesitaran el reescalado y la interpolacion)
        IDXGIFactory6* f6 = nullptr;
        IDXGIAdapter1* adapter = nullptr;
        if (SUCCEEDED(CreateDXGIFactory2(0, IID_PPV_ARGS(&f6)))) {
            f6->EnumAdapterByGpuPreference(0, DXGI_GPU_PREFERENCE_HIGH_PERFORMANCE, IID_PPV_ARGS(&adapter));
            BOOL tearing = FALSE;
            f6->CheckFeatureSupport(DXGI_FEATURE_PRESENT_ALLOW_TEARING, &tearing, sizeof(tearing));
            stats_.tearing_supported = tearing == TRUE;
            f6->Release();
        }
        D3D_FEATURE_LEVEL levels[] = {D3D_FEATURE_LEVEL_11_1, D3D_FEATURE_LEVEL_11_0};
        // VIDEO_SUPPORT hace falta para el procesador de video (RTX Video Super Resolution)
        HRESULT hr = D3D11CreateDevice(adapter, adapter ? D3D_DRIVER_TYPE_UNKNOWN : D3D_DRIVER_TYPE_HARDWARE, nullptr,
                                       D3D11_CREATE_DEVICE_BGRA_SUPPORT | D3D11_CREATE_DEVICE_VIDEO_SUPPORT, levels, 2,
                                       D3D11_SDK_VERSION, &d.dev, nullptr, &d.ctx);
        if (FAILED(hr))
            hr = D3D11CreateDevice(adapter, adapter ? D3D_DRIVER_TYPE_UNKNOWN : D3D_DRIVER_TYPE_HARDWARE, nullptr,
                                   D3D11_CREATE_DEVICE_BGRA_SUPPORT, levels, 2, D3D11_SDK_VERSION, &d.dev, nullptr, &d.ctx);
        if (adapter) {
            DXGI_ADAPTER_DESC1 desc{};
            adapter->GetDesc1(&desc);
            d.vendor = desc.VendorId;
            std::lock_guard<std::mutex> lock(stats_.text_mutex);
            stats_.adapter = to_utf8(desc.Description);
            adapter->Release();
        }
        if (FAILED(hr)) {   // sin GPU utilizable (maquinas virtuales, CI): renderizador por software de Windows
            hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_WARP, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT, levels, 2,
                                   D3D11_SDK_VERSION, &d.dev, nullptr, &d.ctx);
            std::lock_guard<std::mutex> lock(stats_.text_mutex);
            stats_.adapter = "Microsoft WARP (software)";
        }
        if (FAILED(hr)) { fail("No se pudo iniciar Direct3D 11"); break; }
        d.dev->QueryInterface(IID_PPV_ARGS(&d.vdev));
        d.ctx->QueryInterface(IID_PPV_ARGS(&d.vctx));
        stats_.vsr_available = d.vendor == kVendorNvidia && d.vdev && d.vctx;

        IDXGIDevice* dxdev = nullptr;
        IDXGIAdapter* dxad = nullptr;
        IDXGIFactory2* factory = nullptr;
        d.dev->QueryInterface(IID_PPV_ARGS(&dxdev));
        dxdev->GetAdapter(&dxad);
        dxad->GetParent(IID_PPV_ARGS(&factory));
        DXGI_SWAP_CHAIN_DESC1 sd = {};
        sd.Width = (UINT)req_w_.load();
        sd.Height = (UINT)req_h_.load();
        sd.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
        sd.SampleDesc.Count = 1;
        sd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
        sd.BufferCount = 2;
        sd.Scaling = DXGI_SCALING_STRETCH;
        sd.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
        sd.AlphaMode = DXGI_ALPHA_MODE_IGNORE;
        d.swap_flags = DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT |
                       (stats_.tearing_supported ? DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING : 0);
        sd.Flags = d.swap_flags;
        IDXGISwapChain1* sc1 = nullptr;
        hr = factory->CreateSwapChainForHwnd(d.dev, hwnd_, &sd, nullptr, nullptr, &sc1);
        if (SUCCEEDED(hr)) {
            factory->MakeWindowAssociation(hwnd_, DXGI_MWA_NO_ALT_ENTER);
            sc1->QueryInterface(IID_PPV_ARGS(&d.swap));
            sc1->Release();
        }
        safe_release(factory);
        safe_release(dxad);
        safe_release(dxdev);
        if (!d.swap) { fail("No se pudo crear la superficie de vídeo"); break; }
        d.swap->SetMaximumFrameLatency(1);
        d.waitable = d.swap->GetFrameLatencyWaitableObject();
        d.out_w = (int)sd.Width;
        d.out_h = (int)sd.Height;

        ID3DBlob* blob = nullptr;
        bool ok = SUCCEEDED(compile("vs_main", "vs_5_0", &blob, err)) &&
                  SUCCEEDED(d.dev->CreateVertexShader(blob->GetBufferPointer(), blob->GetBufferSize(), nullptr, &d.vs));
        safe_release(blob);
        const char* names[3] = {"ps_yuy2", "ps_nv12", "ps_copy"};
        ID3D11PixelShader** targets[3] = {&d.ps_yuy2, &d.ps_nv12, &d.ps_copy};
        for (int i = 0; i < 3 && ok; ++i) {
            ok = SUCCEEDED(compile(names[i], "ps_5_0", &blob, err)) &&
                 SUCCEEDED(d.dev->CreatePixelShader(blob->GetBufferPointer(), blob->GetBufferSize(), nullptr, targets[i]));
            safe_release(blob);
        }
        if (!ok) { fail("No se pudieron compilar los shaders: " + err); break; }
        // FSR 1 ya viene compilado dentro de la DLL
        d.dev->CreatePixelShader(g_fsr_easu, sizeof(g_fsr_easu), nullptr, &d.ps_easu);
        d.dev->CreatePixelShader(g_fsr_rcas, sizeof(g_fsr_rcas), nullptr, &d.ps_rcas);
        {
            D3D11_BUFFER_DESC fb = {};
            fb.ByteWidth = sizeof(FsrConstants);
            fb.Usage = D3D11_USAGE_DEFAULT;   // solo cambia al cambiar de tamano
            fb.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
            d.dev->CreateBuffer(&fb, nullptr, &d.fsr_cb);
        }
        D3D11_SAMPLER_DESC smp = {};
        smp.Filter = D3D11_FILTER_MIN_MAG_MIP_LINEAR;
        smp.AddressU = smp.AddressV = smp.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP;
        smp.MaxLOD = D3D11_FLOAT32_MAX;
        d.dev->CreateSamplerState(&smp, &d.linear);
        smp.Filter = D3D11_FILTER_MIN_MAG_MIP_POINT;
        d.dev->CreateSamplerState(&smp, &d.point);
        D3D11_BUFFER_DESC bd = {};
        bd.ByteWidth = sizeof(Params);
        bd.Usage = D3D11_USAGE_DYNAMIC;
        bd.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
        bd.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
        d.dev->CreateBuffer(&bd, nullptr, &d.cb);

        auto make_back_rtv = [&]() {
            ID3D11Texture2D* back = nullptr;
            d.swap->GetBuffer(0, IID_PPV_ARGS(&back));
            d.dev->CreateRenderTargetView(back, nullptr, &d.back_rtv);
            back->Release();
        };
        make_back_rtv();
        stats_.out_width = d.out_w;
        stats_.out_height = d.out_h;

        // Generacion de fotogramas (solo reserva memoria cuando se activa y llega senal)
        FrameGen fg;
        const bool fg_ok = fg.init(d.dev, d.vs, d.linear);
        if (!fg_ok) pg_log("render: la generacion de fotogramas no esta disponible en esta grafica");
        auto read_refresh = [&]() {
            DWM_TIMING_INFO ti = {};
            ti.cbSize = sizeof(ti);
            double hz = 60.0;
            if (SUCCEEDED(DwmGetCompositionTimingInfo(nullptr, &ti)) && ti.rateRefresh.uiDenominator)
                hz = (double)ti.rateRefresh.uiNumerator / ti.rateRefresh.uiDenominator;
            stats_.refresh_hz = hz;
        };
        read_refresh();
        auto ms_to_ticks = [](double ms) { return (int64_t)(ms / qpc_ms(1)); };
        double interval_ms = 0;          // separacion media entre fotogramas reales del juego
        int64_t last_unique = 0, last_unique_raw = 0;
        bool fg_was_on = false;
        int64_t fg_clock = 0;            // ultimo instante mostrado con generacion (ritmo uniforme)
        double fg_need_ms = 0;           // edad maxima del fotograma real mas nuevo al dibujar (maximo que decae)
        double fg_ages[120] = {};        // edades de los ultimos ~2 s (Galope usa el percentil 70)
        int fg_age_n = 0;
        // Vigilancia de refrescos perdidos con generacion: si la grafica no llega, Galope pasa a modo ligero
        UINT fs_present = 0, fs_refresh = 0;
        int fg_misses = 0;
        int64_t fg_window = 0;

        // AMD FSR 3 (experimental): se arranca solo la primera vez que se elige
        Fsr3Fg fsr3;
        const bool fsr3_only_mid = GetEnvironmentVariableA("PG_FG_ONLY_GENERATED", nullptr, 0) > 0;
        bool fsr3_tried = false, fsr3_ok = false, fsr3_reset = true, fsr3_have = false;

        // DLSS: se arranca solo la primera vez que se elige; el movimiento lo pone Galope
        Dlss dlss;
        FrameGen mvgen;
        bool dlss_tried = false, dlss_ok = false, dlss_reset = true, dlss_need = true, dlss_have = false;
        std::string dlss_why, dlss_mode;
        ID3D11Texture2D *mv_tex = nullptr, *dlss_out = nullptr;
        ID3D11RenderTargetView* mv_rtv = nullptr;
        ID3D11ShaderResourceView* dlss_srv = nullptr;
        int dlss_w = 0, dlss_h = 0, mv_w = 0, mv_h = 0;
        auto release_dlss_targets = [&]() {
            safe_release(mv_rtv); safe_release(mv_tex); safe_release(dlss_srv); safe_release(dlss_out);
            dlss_w = dlss_h = mv_w = mv_h = 0;
            dlss_have = false;
        };
        auto ensure_dlss_targets = [&](int fw, int fh, int sw, int sh) -> bool {
            if (mv_tex && dlss_out && fw == dlss_w && fh == dlss_h && sw == mv_w && sh == mv_h) return true;
            release_dlss_targets();
            D3D11_TEXTURE2D_DESC td = {};
            td.MipLevels = 1;
            td.ArraySize = 1;
            td.SampleDesc.Count = 1;
            td.Width = (UINT)sw;
            td.Height = (UINT)sh;
            td.Format = DXGI_FORMAT_R16G16_FLOAT;
            td.BindFlags = D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE;
            if (FAILED(d.dev->CreateTexture2D(&td, nullptr, &mv_tex)) ||
                FAILED(d.dev->CreateRenderTargetView(mv_tex, nullptr, &mv_rtv))) { release_dlss_targets(); return false; }
            td.Width = (UINT)fw;
            td.Height = (UINT)fh;
            td.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
            td.BindFlags = D3D11_BIND_UNORDERED_ACCESS | D3D11_BIND_SHADER_RESOURCE;
            if (FAILED(d.dev->CreateTexture2D(&td, nullptr, &dlss_out)) ||
                FAILED(d.dev->CreateShaderResourceView(dlss_out, nullptr, &dlss_srv))) { release_dlss_targets(); return false; }
            dlss_w = fw; dlss_h = fh; mv_w = sw; mv_h = sh;
            dlss_need = true;
            dlss_reset = true;
            return true;
        };

        FgTrace trace;
        if (trace.start()) pg_log("trace: midiendo la fluidez (PG_FG_TRACE)");

        Frame frame;
        uint64_t last_seq = 0;
        std::string scaler_shown;
        char dump_path[MAX_PATH] = {};
        bool dump_pending = GetEnvironmentVariableA("PG_DUMP_FRAME", dump_path, MAX_PATH) > 0;
        int64_t vsr_check_at = 0;
        bool have_frame = false;
        double avg = 0;
        HANDLE waits[2] = {box_->event(), wake_};
        bool redraw = true;

        while (!stop_) {
            const int fg_mode = fg_ok ? opts_->framegen.load() : 0;
            if (fg_mode) {
                // Con generacion de fotogramas manda la pantalla: se dibuja uno en cada refresco
                WaitForSingleObjectEx(d.waitable, 100, TRUE);
                fg_was_on = true;
            } else {
                WaitForMultipleObjects(2, waits, FALSE, 250);
                if (fg_was_on) {   // al apagarla se libera su memoria
                    fg_was_on = false;
                    fg.reset();
                    fg.set_light(false);
                    stats_.fg_light = false;
                    fg_misses = 0;
                    fg_window = 0;
                    fs_present = 0;
                    stats_.fg_active = false;
                }
                if (fsr3_tried) { fsr3.shutdown(); fsr3_tried = fsr3_ok = fsr3_have = false; }
            }
            if (stop_) break;
            // Cambio de tamano de la ventana
            int rw = req_w_.load(), rh = req_h_.load();
            if (rw != d.out_w || rh != d.out_h) {
                d.ctx->OMSetRenderTargets(0, nullptr, nullptr);
                safe_release(d.back_rtv);
                safe_release(d.vout_view);
                d.ctx->Flush();
                if (SUCCEEDED(d.swap->ResizeBuffers(0, (UINT)rw, (UINT)rh, DXGI_FORMAT_UNKNOWN, d.swap_flags))) {
                    d.out_w = rw;
                    d.out_h = rh;
                }
                make_back_rtv();
                stats_.out_width = d.out_w;
                stats_.out_height = d.out_h;
                read_refresh();
                redraw = true;
            }
            if (!fg_mode && box_->published() == last_seq && !redraw) continue;

            // Primero se espera a que la pantalla admita otro fotograma y SOLO DESPUES se coge
            // el mas nuevo: si durante la espera llega otro, se muestra ese (un fotograma menos de retraso).
            if (!fg_mode) WaitForSingleObjectEx(d.waitable, 100, TRUE);
            bool fresh = box_->take(frame, last_seq);
            if (fresh) {
                last_seq = frame.seq;
                have_frame = true;
            }
            if (!fresh && !redraw && !fg_mode) continue;

            if (have_frame && fresh) {
                // (Re)crear texturas si cambia el formato o el tamano de la senal
                if (frame.width != d.src_w || frame.height != d.src_h || frame.format != d.src_fmt) {
                    d.release_source();
                    bool okt;
                    if (frame.format == PF_YUY2)
                        okt = make_texture(d.dev, frame.width / 2, frame.height, DXGI_FORMAT_R8G8B8A8_UNORM, &d.src0, &d.src0_srv);
                    else
                        okt = make_texture(d.dev, frame.width, frame.height, DXGI_FORMAT_R8_UNORM, &d.src0, &d.src0_srv) &&
                              make_texture(d.dev, frame.width / 2, frame.height / 2, DXGI_FORMAT_R8G8_UNORM, &d.src1, &d.src1_srv);
                    D3D11_TEXTURE2D_DESC td = {};
                    td.Width = (UINT)frame.width;
                    td.Height = (UINT)frame.height;
                    td.MipLevels = 1;
                    td.ArraySize = 1;
                    td.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
                    td.SampleDesc.Count = 1;
                    td.BindFlags = D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE;
                    okt = okt && SUCCEEDED(d.dev->CreateTexture2D(&td, nullptr, &d.rgb)) &&
                          SUCCEEDED(d.dev->CreateRenderTargetView(d.rgb, nullptr, &d.rgb_rtv)) &&
                          SUCCEEDED(d.dev->CreateShaderResourceView(d.rgb, nullptr, &d.rgb_srv));
                    if (!okt) { fail("No se pudieron crear las texturas de vídeo"); break; }
                    d.src_w = frame.width;
                    d.src_h = frame.height;
                    d.src_fmt = frame.format;
                }
                if (frame.format == PF_YUY2) {
                    upload(d.ctx, d.src0, frame.data.data(), frame.width * 2, frame.height, frame.pitch);
                } else {
                    upload(d.ctx, d.src0, frame.data.data(), frame.width, frame.height, frame.pitch);
                    upload(d.ctx, d.src1, frame.data.data() + (size_t)frame.pitch * frame.height, frame.width,
                           frame.height / 2, frame.pitch);
                }
                // Matriz y rango: lo elegido por el usuario o, en Auto, lo de la senal
                int range = opts_->range.load();
                int matrix = opts_->matrix.load();
                if (range == 0) range = frame.range != NR_UNKNOWN ? frame.range : NR_LIMITED;
                else range = range == 2 ? NR_FULL : NR_LIMITED;
                if (matrix == 0) matrix = frame.matrix ? frame.matrix : (frame.height >= 720 ? 1 : 2);
                stats_.eff_range = range;
                stats_.eff_matrix = matrix;
                Params p;
                fill_params(p, matrix, range, frame.width, frame.height);
                D3D11_MAPPED_SUBRESOURCE m;
                if (SUCCEEDED(d.ctx->Map(d.cb, 0, D3D11_MAP_WRITE_DISCARD, 0, &m))) {
                    memcpy(m.pData, &p, sizeof(p));
                    d.ctx->Unmap(d.cb, 0);
                }
                // Pasada 1: YCbCr -> RGB a resolucion nativa
                D3D11_VIEWPORT vp = {0, 0, (float)frame.width, (float)frame.height, 0, 1};
                d.ctx->RSSetViewports(1, &vp);
                d.ctx->OMSetRenderTargets(1, &d.rgb_rtv, nullptr);
                d.ctx->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
                d.ctx->IASetInputLayout(nullptr);
                d.ctx->VSSetShader(d.vs, nullptr, 0);
                d.ctx->PSSetShader(frame.format == PF_YUY2 ? d.ps_yuy2 : d.ps_nv12, nullptr, 0);
                ID3D11ShaderResourceView* srvs[2] = {d.src0_srv, d.src1_srv};
                d.ctx->PSSetShaderResources(0, 2, srvs);
                d.ctx->PSSetSamplers(0, 1, &d.linear);
                d.ctx->PSSetConstantBuffers(0, 1, &d.cb);
                d.ctx->Draw(3, 0);
                ID3D11ShaderResourceView* none[2] = {nullptr, nullptr};
                d.ctx->PSSetShaderResources(0, 2, none);
            }

            // Fotogramas reales del juego: las repeticiones de la consola (juego a 30 en senal de 60) no cuentan
            if (fresh && have_frame && !frame.repeat) {
                int64_t ts = frame.arrival;
                if (last_unique_raw) {
                    double dt = qpc_ms(frame.arrival - last_unique_raw);
                    if (dt > 150) {   // pausa o carga: no se mezcla a traves del corte
                        fg.reset();
                        dlss_reset = true;
                        fsr3_reset = true;
                        interval_ms = 0;
                        fg_need_ms = 0;
                        fg_age_n = 0;
                    } else {
                        interval_ms = interval_ms == 0 ? dt : interval_ms * 0.9 + dt * 0.1;
                        // Suaviza el temblor de llegada por USB: se acerca al ritmo esperado
                        int64_t pred = last_unique + ms_to_ticks(interval_ms);
                        double jitter = qpc_ms(frame.arrival - pred);
                        if (std::abs(jitter) < interval_ms * 0.5) ts = pred + ms_to_ticks(jitter * 0.3);
                    }
                }
                last_unique_raw = frame.arrival;
                last_unique = ts;
                stats_.game_fps = interval_ms > 0 ? 1000.0 / interval_ms : 0.0;
                const int engine = opts_->fg_engine.load();
                if (fg_mode && engine == 1 && !fsr3_tried) {
                    fsr3_tried = true;
                    std::string why;
                    fsr3_ok = fsr3.init(d.dev, why);
                    if (!fsr3_ok) pg_log("render: AMD FSR 3 no disponible: %s", why.c_str());
                }
                if (engine != 1 && fsr3_tried) {   // se cambio a Galope: se suelta la memoria de FSR 3
                    fsr3.shutdown();
                    fsr3_tried = fsr3_ok = fsr3_have = false;
                }
                const bool use_fsr3 = engine == 1 && fsr3_ok;
                fg.set_forward(!use_fsr3);   // FSR 3 solo necesita el movimiento hacia atras
                if (fg_mode && d.rgb) fg.push(d.ctx, d.rgb, d.src_w, d.src_h, ts);
                if (fg_mode && use_fsr3 && d.rgb && fsr3.ensure(d.src_w, d.src_h)) {
                    bool motion = fg.motion(d.ctx, fsr3.motion_rtv(), d.src_w, d.src_h);
                    fsr3_have = fsr3.generate(d.ctx, d.rgb, motion, fsr3_reset, (float)interval_ms) && motion;
                    fsr3_reset = !motion;
                    if (!fsr3_have && motion) { fsr3_ok = false; pg_log("render: FSR 3 desactivado; vuelve Galope"); }
                }
            }
            // Generacion de fotogramas: solo si el juego va mas lento que la pantalla
            const double refresh_ms = 1000.0 / std::max(1.0, stats_.refresh_hz.load());
            const double target_ms = fg_mode == 1 ? std::max(refresh_ms, 1000.0 / 60.0) : refresh_ms;
            bool fg_active = fg_mode && interval_ms > target_ms * 1.15 && fg.frames() == 2;
            ID3D11ShaderResourceView* src_srv = d.rgb_srv;
            int64_t t_shown = frame.arrival;
            double trace_aux = -1;
            if (fg_active) {
                // Se muestra un instante algo pasado para que siempre haya un fotograma real "despues"
                // con el que interpolar. El retraso justo depende de cuando llegan los fotogramas
                // respecto al refresco: se mide la edad del fotograma real mas nuevo en cada dibujo y
                // se usa su maximo reciente (si fuera menor, la imagen se quedaria quieta a ratos).
                const int64_t now_fg = qpc_now();
                // Un tiron aislado (p. ej. al cargar FSR 3) no debe dejar el retraso alto: la edad util
                // nunca pasa de la separacion entre fotogramas, y el maximo baja ~3 ms por segundo
                const double age = std::min(qpc_ms(now_fg - fg.ts(0)), interval_ms + 2.0);
                fg_need_ms = std::max(age, fg_need_ms - 0.05);
                fg_ages[fg_age_n++ % 120] = age;
                double need = fg_need_ms;
                if (opts_->fg_engine.load() != 1 && fg_age_n >= 30) {
                    // Galope: basta con cubrir 7 de cada 10 llegadas; si el real se retrasa, proyecta el
                    // movimiento un poco en vez de pararse. Con capturadoras USB irregulares ahorra mucho retraso.
                    const int n = std::min(fg_age_n, 120);
                    double tmp[120];
                    std::copy(fg_ages, fg_ages + n, tmp);
                    static const int pct = [] {   // PG_FG_PCT: percentil para pruebas (por defecto 70)
                        char v[8] = {};
                        int x = GetEnvironmentVariableA("PG_FG_PCT", v, sizeof(v)) ? atoi(v) : 70;
                        return x >= 50 && x <= 100 ? x : 70;
                    }();
                    const int k = std::min(n - 1, n * pct / 100);
                    std::nth_element(tmp, tmp + k, tmp + n);
                    need = std::min(need, tmp[k]);
                }
                double delay = std::clamp(need + 1.0, 4.0, interval_ms + 3.0);
                int64_t ideal = now_fg - ms_to_ticks(delay);
                // Cada Present espera al refresco, asi que el instante mostrado debe avanzar en pasos
                // identicos: el temblor de despertar del hilo no llega a la imagen (mas fluidez)
                double hz = std::max(1.0, stats_.refresh_hz.load());
                UINT skip = (fg_mode == 1 && hz > 90) ? (UINT)std::max(1L, std::lround(hz / 60.0)) : 1;
                int64_t step = ms_to_ticks(1000.0 / hz * skip);
                int64_t t_out = fg_clock + step;
                if (!fg_clock || std::llabs(t_out - ideal) > step / 2) t_out = ideal;   // arranque o desfase
                else t_out += (ideal - t_out) / 32;   // corrige poco a poco la deriva del reloj de la pantalla
                fg_clock = t_out;
                const int engine = opts_->fg_engine.load();
                stats_.fg_engine = engine == 1 ? (fsr3_ok ? 1 : -1) : 0;
                if (engine == 1 && fsr3_ok && fsr3_have) {
                    // FSR 3 solo hace el fotograma de en medio: anterior, medio o nuevo segun el instante
                    int64_t ta = fg.ts(1), tb = fg.ts(0);
                    double t = tb > ta ? (double)(t_out - ta) / (double)(tb - ta) : 1.0;
                    src_srv = t < 0.25 ? fg.real(1) : t < 0.75 ? fsr3.output() : fg.real(0);
                    trace_aux = t;
                    if (fsr3_only_mid) src_srv = fsr3.output();   // diagnostico: PG_FG_ONLY_GENERATED
                    t_shown = t_out;
                    stats_.fg_delay_ms = delay;
                } else if (fg.render(d.ctx, t_out, nullptr)) {
                    src_srv = fg.output();
                    t_shown = t_out;
                    stats_.fg_delay_ms = delay;
                } else {
                    fg_active = false;
                }
            }
            if (!fg_active) { stats_.fg_delay_ms = 0; fg_clock = 0; fg_need_ms = 0; fg_age_n = 0; }
            stats_.fg_active = fg_active;

            // Pasada 2: a la ventana, centrado y sin deformar
            int scaling = opts_->scaling.load();
            const int scaling_wanted = scaling;
            // VSR y DLSS leen el fotograma original, no el generado: con generacion se usa AMD FSR
            const bool vsr_blocked = fg_active && (scaling == 2 || scaling == 5);
            if (vsr_blocked) scaling = 3;
            bool use_vsr = false;
            std::string scaler = scaling == 0 ? "Píxel exacto" : scaling == 4 ? "Sin reescalado (tamaño original)"
                                                                               : "Suave (bilineal)";
            bool use_fsr = false;
            double sx = d.src_w ? (double)d.out_w / d.src_w : 1, sy = d.src_h ? (double)d.out_h / d.src_h : 1;
            double sc = std::min(sx, sy);
            if (scaling == 4) sc = std::min(sc, 1.0);   // sin reescalado: se ve a su tamano real (solo se reduce si no cabe)
            float vw = (float)(d.src_w * sc), vh = (float)(d.src_h * sc);
            if (scaling == 2 && have_frame) {
                std::string why;
                if (!stats_.vsr_available) why = "necesita una gráfica NVIDIA RTX";
                else if (d.vp_failed) why = "no disponible en esta gráfica";
                else if (sc <= 1.0) why = "en espera: solo actúa al agrandar la imagen";
                else if (!prepare_vp(d, frame.width, frame.height, frame.format, why)) {
                    d.vp_failed = true;
                    d.release_vp();
                    pg_log("render: RTX VSR desactivado: %s", why.c_str());
                } else use_vsr = true;
                scaler = !use_vsr ? "Suave (RTX VSR " + why + ")"
                         : stats_.vsr_state == 2 ? "RTX VSR apagado en la NVIDIA App (escalado normal)"
                                                 : "RTX Video Super Resolution";
            }
            if (scaling == 3 && have_frame) {
                if (!d.ps_easu || !d.ps_rcas || !d.fsr_cb) scaler = "Suave (AMD FSR no disponible)";
                else if (sc <= 1.0) scaler = "Suave (AMD FSR en espera: solo actúa al agrandar la imagen)";
                else {
                    use_fsr = true;
                    scaler = "AMD FSR 1";
                }
            }
            bool use_dlss = false;
            if (scaling == 5 && have_frame) {
                if (!dlss_tried) {
                    dlss_tried = true;
                    dlss_ok = dlss.init(d.dev, dlss_why) && mvgen.init(d.dev, d.vs, d.linear);
                    if (dlss_ok) mvgen.set_forward(false);
                    else pg_log("render: DLSS no disponible: %s", dlss_why.c_str());
                }
                if (!dlss_ok) scaler = "Suave (DLSS: " + dlss_why + ")";
                else if (sc <= 1.0) scaler = "Suave (DLSS en espera: solo actúa al agrandar la imagen)";
                else {
                    use_dlss = true;
                    scaler = "NVIDIA DLSS" + (dlss_mode.empty() ? std::string() : " · " + dlss_mode);
                }
            }
            if (!use_dlss && (mv_tex || dlss_out)) {   // no ocupar memoria si no se usa
                release_dlss_targets();
                mvgen.reset();
                dlss.release_feature();
                dlss_mode.clear();
            }
            if (!use_fsr && d.fsr_tex) d.release_fsr_target();   // no ocupar memoria si no se usa
            if (!use_vsr && d.vp) { d.release_vp(); stats_.vsr_state = 0; }
            if (vsr_blocked) scaler += scaling_wanted == 5 ? " (DLSS no se combina con la generación de fotogramas)"
                                                           : " (RTX VSR no se combina con la generación de fotogramas)";
            if (scaler != scaler_shown) {
                scaler_shown = scaler;
                std::lock_guard<std::mutex> lock(stats_.text_mutex);
                stats_.scaler = scaler;
            }
            if (use_vsr) {
                if (d.vin_seq != last_seq) {
                    upload_vp(d, frame);
                    d.vin_seq = last_seq;
                }
                D3D11_VIDEO_PROCESSOR_COLOR_SPACE in_cs = {};
                in_cs.YCbCr_Matrix = stats_.eff_matrix.load() == 1 ? 1 : 0;   // 1 = BT.709, 0 = BT.601
                in_cs.Nominal_Range = stats_.eff_range.load() == NR_FULL ? D3D11_VIDEO_PROCESSOR_NOMINAL_RANGE_0_255
                                                                         : D3D11_VIDEO_PROCESSOR_NOMINAL_RANGE_16_235;
                d.vctx->VideoProcessorSetStreamColorSpace(d.vp, 0, &in_cs);
                RECT src_rc = {0, 0, frame.width, frame.height};
                LONG x0 = (LONG)((d.out_w - vw) * 0.5f), y0 = (LONG)((d.out_h - vh) * 0.5f);
                RECT dst_rc = {x0, y0, x0 + (LONG)(vw + 0.5f), y0 + (LONG)(vh + 0.5f)};
                RECT full = {0, 0, d.out_w, d.out_h};
                d.vctx->VideoProcessorSetStreamSourceRect(d.vp, 0, TRUE, &src_rc);
                d.vctx->VideoProcessorSetStreamDestRect(d.vp, 0, TRUE, &dst_rc);
                d.vctx->VideoProcessorSetOutputTargetRect(d.vp, TRUE, &full);
                D3D11_VIDEO_PROCESSOR_STREAM st = {};
                st.Enable = TRUE;
                st.pInputSurface = d.vin_view;
                if (!d.vp_checked && qpc_ms(qpc_now() - vsr_check_at) > 1000) {
                    vsr_check_at = qpc_now();
                    double off = vp_sharpness(d, FALSE, st, dst_rc), on = vp_sharpness(d, TRUE, st, dst_rc);
                    // Pantallas casi lisas (negro, menus vacios) no sirven para saberlo: se reintenta luego
                    if (off > 1.0 && on > 0) {
                        d.vp_checked = true;
                        int state = on > off * 1.12 ? 1 : 2;
                        stats_.vsr_state = state;
                        pg_log("render: RTX VSR %s (nitidez %.2f con ella, %.2f sin ella)",
                               state == 1 ? "activo" : "APAGADO en la NVIDIA App", on, off);
                    }
                }
                if (FAILED(d.vctx->VideoProcessorBlt(d.vp, d.vout_view, 0, 1, &st))) {
                    d.vp_failed = true;
                    d.release_vp();
                    pg_log("render: RTX VSR fallo al dibujar; se vuelve al escalado normal");
                    use_vsr = false;
                }
            }
            float black[4] = {0, 0, 0, 1};
            d.ctx->OMSetRenderTargets(1, &d.back_rtv, nullptr);
            if (!use_vsr) d.ctx->ClearRenderTargetView(d.back_rtv, black);
            if (use_dlss) {
                int fw = (int)(vw + 0.5f), fh = (int)(vh + 0.5f);
                int ox = (int)((d.out_w - fw) / 2), oy = (int)((d.out_h - fh) / 2);
                if (!ensure_dlss_targets(fw, fh, d.src_w, d.src_h)) {
                    use_dlss = false;
                } else if ((fresh && !frame.repeat) || dlss_need) {
                    // Solo con fotogramas nuevos del juego: las repeticiones reutilizan el resultado
                    mvgen.push(d.ctx, d.rgb, d.src_w, d.src_h, frame.arrival);
                    bool reset = dlss_reset;
                    if (!mvgen.motion(d.ctx, mv_rtv, d.src_w, d.src_h)) {
                        float zero[4] = {0, 0, 0, 0};
                        d.ctx->ClearRenderTargetView(mv_rtv, zero);
                        reset = true;
                    }
                    ID3D11RenderTargetView* no_rtv = nullptr;
                    d.ctx->OMSetRenderTargets(1, &no_rtv, nullptr);
                    std::string mode;
                    if (dlss.evaluate(d.ctx, d.rgb, d.src_w, d.src_h, mv_tex, dlss_out, fw, fh, reset, mode)) {
                        dlss_reset = false;
                        dlss_have = true;
                        dlss_mode = mode;
                    } else {
                        pg_log("render: DLSS fallo al agrandar %dx%d -> %dx%d", d.src_w, d.src_h, fw, fh);
                        dlss_ok = false;
                        dlss_why = "falló al agrandar la imagen";
                        use_dlss = false;
                    }
                    dlss_need = false;
                    d.ctx->OMSetRenderTargets(1, &d.back_rtv, nullptr);
                }
                if (use_dlss && dlss_have) {   // resultado a su tamano exacto: sin volver a filtrar
                    D3D11_VIEWPORT vp = {(float)ox, (float)oy, (float)fw, (float)fh, 0, 1};
                    d.ctx->RSSetViewports(1, &vp);
                    d.ctx->VSSetShader(d.vs, nullptr, 0);
                    d.ctx->PSSetShader(d.ps_copy, nullptr, 0);
                    d.ctx->PSSetShaderResources(0, 1, &dlss_srv);
                    d.ctx->PSSetSamplers(0, 1, &d.point);
                    d.ctx->Draw(3, 0);
                    ID3D11ShaderResourceView* none = nullptr;
                    d.ctx->PSSetShaderResources(0, 1, &none);
                } else {
                    use_dlss = false;
                }
            }
            if (use_fsr && src_srv) {
                int fw = (int)(vw + 0.5f), fh = (int)(vh + 0.5f);
                int ox = (int)((d.out_w - fw) / 2), oy = (int)((d.out_h - fh) / 2);
                if (fw != d.fsr_w || fh != d.fsr_h) {   // textura intermedia: solo se recrea al cambiar de tamano
                    d.release_fsr_target();
                    D3D11_TEXTURE2D_DESC td = {};
                    td.Width = (UINT)fw;
                    td.Height = (UINT)fh;
                    td.MipLevels = 1;
                    td.ArraySize = 1;
                    td.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
                    td.SampleDesc.Count = 1;
                    td.BindFlags = D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE;
                    if (SUCCEEDED(d.dev->CreateTexture2D(&td, nullptr, &d.fsr_tex)) &&
                        SUCCEEDED(d.dev->CreateRenderTargetView(d.fsr_tex, nullptr, &d.fsr_rtv)) &&
                        SUCCEEDED(d.dev->CreateShaderResourceView(d.fsr_tex, nullptr, &d.fsr_srv))) {
                        d.fsr_w = fw;
                        d.fsr_h = fh;
                    } else {
                        d.release_fsr_target();
                    }
                }
                FsrConstants c;
                fsr_constants(c, (float)d.src_w, (float)d.src_h, (float)fw, (float)fh, 0.25f, ox, oy);
                if (!d.fsr_c_valid || memcmp(&c, &d.fsr_c, sizeof(c)) != 0) {
                    d.ctx->UpdateSubresource(d.fsr_cb, 0, nullptr, &c, 0, 0);
                    d.fsr_c = c;
                    d.fsr_c_valid = true;
                }
                if (d.fsr_tex) {
                    // EASU: imagen nativa -> tamano final
                    ID3D11ShaderResourceView* none = nullptr;
                    D3D11_VIEWPORT ve = {0, 0, (float)fw, (float)fh, 0, 1};
                    d.ctx->OMSetRenderTargets(1, &d.fsr_rtv, nullptr);
                    d.ctx->RSSetViewports(1, &ve);
                    d.ctx->VSSetShader(d.vs, nullptr, 0);
                    d.ctx->PSSetShader(d.ps_easu, nullptr, 0);
                    d.ctx->PSSetShaderResources(0, 1, &src_srv);
                    d.ctx->PSSetSamplers(0, 1, &d.linear);
                    d.ctx->PSSetConstantBuffers(0, 1, &d.fsr_cb);
                    d.ctx->Draw(3, 0);
                    d.ctx->PSSetShaderResources(0, 1, &none);
                    // RCAS: afilado -> ventana
                    D3D11_VIEWPORT vr = {(float)ox, (float)oy, (float)fw, (float)fh, 0, 1};
                    d.ctx->OMSetRenderTargets(1, &d.back_rtv, nullptr);
                    d.ctx->RSSetViewports(1, &vr);
                    d.ctx->PSSetShader(d.ps_rcas, nullptr, 0);
                    d.ctx->PSSetShaderResources(0, 1, &d.fsr_srv);
                    d.ctx->Draw(3, 0);
                    d.ctx->PSSetShaderResources(0, 1, &none);
                    d.ctx->PSSetConstantBuffers(0, 1, &d.cb);
                } else {
                    use_fsr = false;
                }
            }
            if (!use_vsr && !use_fsr && !use_dlss && have_frame && src_srv) {
                D3D11_VIEWPORT vp = {(d.out_w - vw) * 0.5f, (d.out_h - vh) * 0.5f, vw, vh, 0, 1};
                d.ctx->RSSetViewports(1, &vp);
                d.ctx->VSSetShader(d.vs, nullptr, 0);
                d.ctx->PSSetShader(d.ps_copy, nullptr, 0);
                d.ctx->PSSetShaderResources(0, 1, &src_srv);
                ID3D11SamplerState* smp_used = (scaling == 0 || (scaling == 4 && sc == 1.0)) ? d.point : d.linear;
                d.ctx->PSSetSamplers(0, 1, &smp_used);
                d.ctx->Draw(3, 0);
                ID3D11ShaderResourceView* none = nullptr;
                d.ctx->PSSetShaderResources(0, 1, &none);
            }
            if (dump_pending && stats_.presented >= 120) {   // antes de Present: luego el back buffer se descarta
                dump_pending = false;
                dump_backbuffer(d, dump_path);
                if ((use_vsr || use_fsr) && src_srv) {   // el mismo fotograma con el escalado normal, para comparar
                    d.ctx->OMSetRenderTargets(1, &d.back_rtv, nullptr);
                    d.ctx->ClearRenderTargetView(d.back_rtv, black);
                    D3D11_VIEWPORT vp = {(d.out_w - vw) * 0.5f, (d.out_h - vh) * 0.5f, vw, vh, 0, 1};
                    d.ctx->RSSetViewports(1, &vp);
                    d.ctx->VSSetShader(d.vs, nullptr, 0);
                    d.ctx->PSSetShader(d.ps_copy, nullptr, 0);
                    d.ctx->PSSetShaderResources(0, 1, &src_srv);
                    d.ctx->PSSetSamplers(0, 1, &d.linear);
                    d.ctx->Draw(3, 0);
                    ID3D11ShaderResourceView* none = nullptr;
                    d.ctx->PSSetShaderResources(0, 1, &none);
                    dump_backbuffer(d, (std::string(dump_path) + ".bilineal.bmp").c_str());
                }
            }
            bool vsync = opts_->vsync.load() != 0;
            UINT flags = (!vsync && stats_.tearing_supported) ? DXGI_PRESENT_ALLOW_TEARING : 0;
            UINT sync = vsync ? 1 : 0;
            if (fg_mode) {   // ritmo fijo de la pantalla; "fijar a 60" en pantallas de 120/144 Hz salta refrescos
                flags = 0;
                double hz = stats_.refresh_hz.load();
                sync = (fg_mode == 1 && hz > 90) ? (UINT)std::max(1L, std::lround(hz / 60.0)) : 1;
            }
            const int64_t t_call = qpc_now();
            hr = d.swap->Present(sync, flags);
            if (trace.on()) {
                FgTrace::Rec tr;
                tr.t_call = t_call;
                tr.t_content = fg_active ? t_shown : frame.arrival;
                tr.gen = fg_active && src_srv != d.rgb_srv && src_srv != fg.real(0) && src_srv != fg.real(1);
                tr.fresh = fresh ? 1 : 0;
                tr.interval = interval_ms;
                tr.aux = trace_aux;
                trace.after_present(d.dev, d.ctx, d.swap, src_srv, d.src_w, d.src_h, tr);
            }
            if (hr == DXGI_ERROR_DEVICE_REMOVED || hr == DXGI_ERROR_DEVICE_RESET) {
                fail("La tarjeta gráfica se reinició; vuelve a abrir el Gaming Mode");
                break;
            }
            redraw = false;
            ++stats_.shown;
            if (fg_active && fg_mode) {
                DXGI_FRAME_STATISTICS fs = {};
                if (SUCCEEDED(d.swap->GetFrameStatistics(&fs)) && fs.PresentCount) {
                    if (fs_present && fs.PresentCount > fs_present) {
                        const UINT dp = fs.PresentCount - fs_present, dr = fs.PresentRefreshCount - fs_refresh;
                        if (dr > dp * sync) fg_misses += (int)(dr - dp * sync);
                    }
                    fs_present = fs.PresentCount;
                    fs_refresh = fs.PresentRefreshCount;
                }
                const int64_t now_w = qpc_now();
                if (!fg_window) fg_window = now_w;
                if (qpc_ms(now_w - fg_window) > 3000) {   // cada 3 s: mas de 3 refrescos perdidos = no llega
                    static const int light_at = [] {   // PG_FG_LIGHT_AT: umbral para pruebas
                        char v[8] = {};
                        return GetEnvironmentVariableA("PG_FG_LIGHT_AT", v, sizeof(v)) ? atoi(v) : 3;
                    }();
                    if (fg_misses > light_at && !fg.light() && opts_->fg_engine.load() == 0) {
                        fg.set_light(true);
                        stats_.fg_light = true;
                        pg_log("render: Galope pierde refrescos (%d en 3 s): pasa a modo ligero", fg_misses);
                    }
                    fg_misses = 0;
                    fg_window = now_w;
                }
            }
            if (fg_active) {   // retraso real de lo que se ve: el instante mostrado frente a ahora
                double lat = qpc_ms(qpc_now() - t_shown);
                avg = avg * 0.95 + lat * 0.05;
                stats_.last_latency_ms = lat;
                stats_.avg_latency_ms = avg;
                if (fresh) ++stats_.presented;
            } else if (fresh) {
                double lat = qpc_ms(qpc_now() - frame.arrival);
                avg = stats_.presented == 0 ? lat : avg * 0.95 + lat * 0.05;
                stats_.last_latency_ms = lat;
                stats_.avg_latency_ms = avg;
                ++stats_.presented;
            }
        }
        trace.finish(d.ctx);
        release_dlss_targets();   // antes de soltar el dispositivo
        fsr3.shutdown();
        mvgen.release();
        dlss.shutdown();
    } while (false);

    d.release();
    if (avrt) AvRevertMmThreadCharacteristics(avrt);
    CoUninitialize();
}
