// Kimera Studio - Licencia GPL-3.0 con excepcion para usar los binarios de AMD FidelityFX.
#include "pg_fsr3fg.h"
#include "pg_internal.h"

#ifdef PG_HAVE_FSR3
#include <d3d11_4.h>
#include <d3d12.h>
#include <dxgi1_6.h>
#include <vector>
#ifndef _WINDOWS
#define _WINDOWS
#endif
#include "../third_party/fidelityfx-sdk/api/include/ffx_api.h"
#include "../third_party/fidelityfx-sdk/api/include/ffx_api_loader.h"
#include "../third_party/fidelityfx-sdk/api/include/dx12/ffx_api_dx12.h"
#include "../third_party/fidelityfx-sdk/framegeneration/include/ffx_framegeneration.h"

namespace {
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

struct Shared {   // textura creada en D3D11 y abierta en D3D12
    ID3D11Texture2D* t11 = nullptr;
    ID3D12Resource* t12 = nullptr;
    void release() { safe_release(t12); safe_release(t11); }
};
}  // namespace

struct Fsr3Fg::Impl {
    HMODULE loader = nullptr, fgdll = nullptr;
    ffxFunctions fx = {};
    ID3D11Device5* dev11 = nullptr;
    ID3D12Device* dev12 = nullptr;
    ID3D12CommandQueue* queue = nullptr;
    ID3D12CommandAllocator* alloc = nullptr;
    ID3D12GraphicsCommandList* list = nullptr;
    ID3D12Fence* fence12 = nullptr;
    ID3D11Fence* fence11 = nullptr;
    HANDLE fence_event = nullptr;
    uint64_t fence_value = 0;
    ffxContext ctx = nullptr;
    uint64_t version_id = 0;
    uint64_t frame_id = 0;
    int w = 0, h = 0;
    Shared color, mv, depth, out;

    bool make_shared(Shared& s, DXGI_FORMAT fmt, UINT bind, const void* init, UINT pitch) {
        D3D11_TEXTURE2D_DESC td = {};
        td.Width = (UINT)w;
        td.Height = (UINT)h;
        td.MipLevels = 1;
        td.ArraySize = 1;
        td.Format = fmt;
        td.SampleDesc.Count = 1;
        td.BindFlags = bind;
        td.MiscFlags = D3D11_RESOURCE_MISC_SHARED_NTHANDLE | D3D11_RESOURCE_MISC_SHARED;
        D3D11_SUBRESOURCE_DATA data = {init, pitch, 0};
        if (FAILED(dev11->CreateTexture2D(&td, init ? &data : nullptr, &s.t11))) return false;
        IDXGIResource1* r = nullptr;
        HANDLE hnd = nullptr;
        bool ok = SUCCEEDED(s.t11->QueryInterface(IID_PPV_ARGS(&r))) &&
                  SUCCEEDED(r->CreateSharedHandle(nullptr, DXGI_SHARED_RESOURCE_READ | DXGI_SHARED_RESOURCE_WRITE,
                                                  nullptr, &hnd)) &&
                  SUCCEEDED(dev12->OpenSharedHandle(hnd, IID_PPV_ARGS(&s.t12)));
        safe_release(r);
        if (hnd) CloseHandle(hnd);
        return ok;
    }
    void wait_gpu() {   // la CPU espera a que D3D12 termine lo ultimo que se le mando
        if (fence12 && fence12->GetCompletedValue() < fence_value) {
            fence12->SetEventOnCompletion(fence_value, fence_event);
            WaitForSingleObject(fence_event, 1000);
        }
    }
    void destroy_context() {
        if (ctx) {
            wait_gpu();
            fx.DestroyContext(&ctx, nullptr);
            ctx = nullptr;
        }
        color.release(); mv.release(); depth.release(); out.release();
        w = h = 0;
    }
};

bool Fsr3Fg::init(ID3D11Device* dev, std::string& why) {
    shutdown();
    p_ = new Impl();
    Impl& m = *p_;
    std::wstring dir = module_dir();
    // Se cargan por ruta completa: el cargador de AMD busca su DLL por nombre y asi la encuentra ya abierta
    m.fgdll = LoadLibraryW((dir + L"\\amd_fidelityfx_framegeneration_dx12.dll").c_str());
    m.loader = LoadLibraryW((dir + L"\\amd_fidelityfx_loader_dx12.dll").c_str());
    if (!m.loader || !m.fgdll) { why = "faltan los archivos de AMD FSR 3"; shutdown(); return false; }
    ffxLoadFunctions(&m.fx, m.loader);
    if (!m.fx.CreateContext || !m.fx.Dispatch) { why = "los archivos de AMD FSR 3 no son válidos"; shutdown(); return false; }
    if (FAILED(dev->QueryInterface(IID_PPV_ARGS(&m.dev11)))) { why = "Windows demasiado antiguo para compartir texturas"; shutdown(); return false; }
    // Misma grafica que el motor
    IDXGIDevice* xd = nullptr;
    IDXGIAdapter* ad = nullptr;
    DXGI_ADAPTER_DESC desc = {};
    if (SUCCEEDED(dev->QueryInterface(IID_PPV_ARGS(&xd))) && SUCCEEDED(xd->GetAdapter(&ad))) ad->GetDesc(&desc);
    safe_release(xd);
    IDXGIFactory4* fac = nullptr;
    IDXGIAdapter1* ad12 = nullptr;
    if (SUCCEEDED(CreateDXGIFactory1(IID_PPV_ARGS(&fac)))) fac->EnumAdapterByLuid(desc.AdapterLuid, IID_PPV_ARGS(&ad12));
    safe_release(fac);
    safe_release(ad);
    HRESULT hr = D3D12CreateDevice(ad12, D3D_FEATURE_LEVEL_12_0, IID_PPV_ARGS(&m.dev12));
    safe_release(ad12);
    if (FAILED(hr)) { why = "la gráfica no tiene DirectX 12"; shutdown(); return false; }
    D3D12_COMMAND_QUEUE_DESC qd = {};
    qd.Type = D3D12_COMMAND_LIST_TYPE_DIRECT;
    HANDLE fh = nullptr;
    if (FAILED(m.dev12->CreateCommandQueue(&qd, IID_PPV_ARGS(&m.queue))) ||
        FAILED(m.dev12->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT, IID_PPV_ARGS(&m.alloc))) ||
        FAILED(m.dev12->CreateCommandList(0, D3D12_COMMAND_LIST_TYPE_DIRECT, m.alloc, nullptr, IID_PPV_ARGS(&m.list))) ||
        FAILED(m.dev12->CreateFence(0, D3D12_FENCE_FLAG_SHARED, IID_PPV_ARGS(&m.fence12))) ||
        FAILED(m.dev12->CreateSharedHandle(m.fence12, nullptr, GENERIC_ALL, nullptr, &fh)) ||
        FAILED(m.dev11->OpenSharedFence(fh, IID_PPV_ARGS(&m.fence11)))) {
        if (fh) CloseHandle(fh);
        why = "no se pudo enlazar DirectX 11 con DirectX 12";
        shutdown();
        return false;
    }
    CloseHandle(fh);
    m.list->Close();
    m.fence_event = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    // Versiones de la generacion de AMD en esta grafica: se elige FSR 3 (la de IA, FSR 4, es solo Radeon)
    ffxQueryDescGetVersions q = {};
    q.header.type = FFX_API_QUERY_DESC_TYPE_GET_VERSIONS;
    q.createDescType = FFX_API_CREATE_CONTEXT_DESC_TYPE_FRAMEGENERATION;
    q.device = m.dev12;
    uint64_t count = 0;
    q.outputCount = &count;
    m.fx.Query(nullptr, &q.header);
    std::vector<uint64_t> ids((size_t)count);
    std::vector<const char*> names((size_t)count);
    q.versionIds = ids.data();
    q.versionNames = names.data();
    if (count) m.fx.Query(nullptr, &q.header);
    for (size_t i = 0; i < (size_t)count; ++i) {
        pg_log("render: AMD ofrece generacion %s", names[i] ? names[i] : "?");
        if (names[i] && names[i][0] == '3' && !m.version_id) { m.version_id = ids[i]; version_ = names[i]; }
    }
    if (!m.version_id) { why = "esta gráfica no tiene la generación de FSR 3"; shutdown(); return false; }
    ok_ = true;
    return true;
}

bool Fsr3Fg::ensure(int w, int h) {
    if (!ok_) return false;
    Impl& m = *p_;
    if (m.ctx && w == m.w && h == m.h) return true;
    m.destroy_context();
    safe_release(mv_rtv_);
    safe_release(out_srv_);
    m.w = w;
    m.h = h;
    std::vector<float> flat((size_t)w * h, 0.5f);   // profundidad plana
    if (!m.make_shared(m.color, DXGI_FORMAT_R8G8B8A8_UNORM, D3D11_BIND_SHADER_RESOURCE, nullptr, 0) ||
        !m.make_shared(m.mv, DXGI_FORMAT_R16G16_FLOAT, D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE, nullptr, 0) ||
        !m.make_shared(m.depth, DXGI_FORMAT_R32_FLOAT, D3D11_BIND_SHADER_RESOURCE, flat.data(), (UINT)(w * 4)) ||
        !m.make_shared(m.out, DXGI_FORMAT_R8G8B8A8_UNORM, D3D11_BIND_SHADER_RESOURCE | D3D11_BIND_UNORDERED_ACCESS,
                       nullptr, 0) ||
        FAILED(m.dev11->CreateRenderTargetView(m.mv.t11, nullptr, &mv_rtv_)) ||
        FAILED(m.dev11->CreateShaderResourceView(m.out.t11, nullptr, &out_srv_))) {
        pg_log("render: FSR 3: no se pudieron compartir las texturas %dx%d", w, h);
        m.destroy_context();
        return false;
    }
    ffxCreateBackendDX12Desc backend = {};
    backend.header.type = FFX_API_CREATE_CONTEXT_DESC_TYPE_BACKEND_DX12;
    backend.device = m.dev12;
    ffxOverrideVersion over = {};
    over.header.type = FFX_API_DESC_TYPE_OVERRIDE_VERSION;
    over.versionId = m.version_id;
    ffxCreateContextDescFrameGeneration cd = {};
    cd.header.type = FFX_API_CREATE_CONTEXT_DESC_TYPE_FRAMEGENERATION;
    cd.displaySize = {(uint32_t)w, (uint32_t)h};
    cd.maxRenderSize = {(uint32_t)w, (uint32_t)h};
    cd.backBufferFormat = FFX_API_SURFACE_FORMAT_R8G8B8A8_UNORM;
    cd.flags = FFX_FRAMEGENERATION_ENABLE_DISPLAY_RESOLUTION_MOTION_VECTORS;
    cd.header.pNext = &backend.header;
    backend.header.pNext = &over.header;
    ffxReturnCode_t rc = m.fx.CreateContext(&m.ctx, &cd.header, nullptr);
    if (rc != FFX_API_RETURN_OK) {
        pg_log("render: FSR 3: no se pudo crear (codigo %u)", rc);
        m.ctx = nullptr;
        m.destroy_context();
        return false;
    }
    m.frame_id = 0;
    pg_log("render: FSR 3 %s listo a %dx%d", version_.c_str(), w, h);
    return true;
}

bool Fsr3Fg::generate(ID3D11DeviceContext* ctx, ID3D11Texture2D* rgb, bool have_motion, bool reset, float dt_ms) {
    if (!ok_ || !p_->ctx) return false;
    Impl& m = *p_;
    m.wait_gpu();   // lo anterior de DirectX 12 ya termino (hace un fotograma): se puede reutilizar
    ID3D11DeviceContext4* ctx4 = nullptr;
    if (FAILED(ctx->QueryInterface(IID_PPV_ARGS(&ctx4)))) return false;
    static const bool dbg_zero_mv = GetEnvironmentVariableA("PG_FSR3_ZERO_MV", nullptr, 0) > 0;
    static const uint32_t dbg_flags = GetEnvironmentVariableA("PG_FSR3_DEBUG", nullptr, 0) > 0
                                          ? (uint32_t)FFX_FRAMEGENERATION_FLAG_DRAW_DEBUG_VIEW : 0u;
    if (!have_motion || dbg_zero_mv) {
        float zero[4] = {0, 0, 0, 0};
        ctx->ClearRenderTargetView(mv_rtv_, zero);
    }
    ctx->CopyResource(m.color.t11, rgb);
    // DirectX 11 avisa de que las entradas estan listas; DirectX 12 espera en la GPU, sin parar la CPU
    ctx4->Signal(m.fence11, ++m.fence_value);
    ctx->Flush();
    m.queue->Wait(m.fence12, m.fence_value);
    m.alloc->Reset();
    m.list->Reset(m.alloc, nullptr);
    const uint64_t id = ++m.frame_id;

    ffxConfigureDescFrameGeneration cfg = {};
    cfg.header.type = FFX_API_CONFIGURE_DESC_TYPE_FRAMEGENERATION;
    cfg.frameGenerationEnabled = true;
    cfg.generationRect = {0, 0, m.w, m.h};
    cfg.frameID = id;
    cfg.flags = FFX_FRAMEGENERATION_FLAG_NO_SWAPCHAIN_CONTEXT_NOTIFY | dbg_flags;
    m.fx.Configure(&m.ctx, &cfg.header);

    ffxDispatchDescFrameGenerationPrepareV2 prep = {};
    prep.header.type = FFX_API_DISPATCH_DESC_TYPE_FRAMEGENERATION_PREPARE_V2;
    prep.frameID = id;
    prep.flags = FFX_FRAMEGENERATION_FLAG_NO_SWAPCHAIN_CONTEXT_NOTIFY | dbg_flags;
    prep.commandList = m.list;
    prep.renderSize = {(uint32_t)m.w, (uint32_t)m.h};
    prep.motionVectorScale = {1.0f, 1.0f};
    prep.frameTimeDelta = dt_ms;
    prep.reset = reset;
    prep.cameraNear = 0.1f;   // un video no tiene camara: valores neutros
    prep.cameraFar = 1000.0f;
    prep.cameraFovAngleVertical = 1.0f;
    prep.viewSpaceToMetersFactor = 1.0f;
    prep.depth = ffxApiGetResourceDX12(m.depth.t12, FFX_API_RESOURCE_STATE_COMMON);
    prep.motionVectors = ffxApiGetResourceDX12(m.mv.t12, FFX_API_RESOURCE_STATE_COMMON);
    prep.cameraUp[1] = 1.0f;
    prep.cameraRight[0] = 1.0f;
    prep.cameraForward[2] = 1.0f;
    ffxReturnCode_t rc = m.fx.Dispatch(&m.ctx, &prep.header);

    ffxDispatchDescFrameGeneration fg = {};
    fg.header.type = FFX_API_DISPATCH_DESC_TYPE_FRAMEGENERATION;
    fg.commandList = m.list;
    fg.presentColor = ffxApiGetResourceDX12(m.color.t12, FFX_API_RESOURCE_STATE_COMMON);
    fg.outputs[0] = ffxApiGetResourceDX12(m.out.t12, FFX_API_RESOURCE_STATE_COMMON, FFX_API_RESOURCE_USAGE_UAV);
    fg.numGeneratedFrames = 1;
    fg.reset = reset;
    fg.backbufferTransferFunction = FFX_API_BACKBUFFER_TRANSFER_FUNCTION_SRGB;
    fg.minMaxLuminance[0] = 0.0f;
    fg.minMaxLuminance[1] = 100.0f;
    fg.generationRect = {0, 0, m.w, m.h};
    fg.frameID = id;
    if (rc == FFX_API_RETURN_OK) rc = m.fx.Dispatch(&m.ctx, &fg.header);
    m.list->Close();
    if (rc != FFX_API_RETURN_OK) {
        static bool logged = false;
        if (!logged) { logged = true; pg_log("render: FSR 3 fallo al generar (codigo %u)", rc); }
        ctx4->Release();
        return false;
    }
    ID3D12CommandList* lists[] = {m.list};
    m.queue->ExecuteCommandLists(1, lists);
    m.queue->Signal(m.fence12, ++m.fence_value);
    ctx4->Wait(m.fence11, m.fence_value);   // DirectX 11 no lee el resultado hasta que este hecho
    ctx4->Release();
    return true;
}

void Fsr3Fg::shutdown() {
    safe_release(mv_rtv_);
    safe_release(out_srv_);
    if (p_) {
        Impl& m = *p_;
        m.destroy_context();
        m.wait_gpu();
        safe_release(m.fence11); safe_release(m.fence12); safe_release(m.list); safe_release(m.alloc);
        safe_release(m.queue); safe_release(m.dev12); safe_release(m.dev11);
        if (m.fence_event) CloseHandle(m.fence_event);
        if (m.loader) FreeLibrary(m.loader);
        if (m.fgdll) FreeLibrary(m.fgdll);
        delete p_;
        p_ = nullptr;
    }
    ok_ = false;
}

#else   // sin el kit de AMD

struct Fsr3Fg::Impl {};
bool Fsr3Fg::init(ID3D11Device*, std::string& why) { why = "esta versión de Ponyta se compiló sin FSR 3"; return false; }
void Fsr3Fg::shutdown() { ok_ = false; }
bool Fsr3Fg::ensure(int, int) { return false; }
bool Fsr3Fg::generate(ID3D11DeviceContext*, ID3D11Texture2D*, bool, bool, float) { return false; }
#endif
