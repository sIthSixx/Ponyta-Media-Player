// Render Direct3D 11: YCbCr -> RGB con la matriz y el rango correctos, y presentacion
// "justo a tiempo" (swapchain flip con latencia maxima de 1 fotograma).
// Kimera Studio - Licencia GPL-3.0
#include "pg_internal.h"

#include <avrt.h>
#include <d3d11_1.h>
#include <d3dcompiler.h>
#include <dxgi1_6.h>
#include <algorithm>

namespace {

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

    void release_source() {
        safe_release(src0_srv); safe_release(src1_srv); safe_release(src0); safe_release(src1);
        safe_release(rgb_srv); safe_release(rgb_rtv); safe_release(rgb);
        src_w = src_h = 0;
        src_fmt = -1;
    }
    void release() {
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
        HRESULT hr = D3D11CreateDevice(adapter, adapter ? D3D_DRIVER_TYPE_UNKNOWN : D3D_DRIVER_TYPE_HARDWARE, nullptr,
                                       D3D11_CREATE_DEVICE_BGRA_SUPPORT, levels, 2, D3D11_SDK_VERSION, &d.dev, nullptr,
                                       &d.ctx);
        if (adapter) {
            DXGI_ADAPTER_DESC1 desc{};
            adapter->GetDesc1(&desc);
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

        Frame frame;
        uint64_t last_seq = 0;
        bool have_frame = false;
        double avg = 0;
        HANDLE waits[2] = {box_->event(), wake_};
        bool redraw = true;

        while (!stop_) {
            DWORD r = WaitForMultipleObjects(2, waits, FALSE, 250);
            if (stop_) break;
            (void)r;
            // Cambio de tamano de la ventana
            int rw = req_w_.load(), rh = req_h_.load();
            if (rw != d.out_w || rh != d.out_h) {
                d.ctx->OMSetRenderTargets(0, nullptr, nullptr);
                safe_release(d.back_rtv);
                d.ctx->Flush();
                if (SUCCEEDED(d.swap->ResizeBuffers(0, (UINT)rw, (UINT)rh, DXGI_FORMAT_UNKNOWN, d.swap_flags))) {
                    d.out_w = rw;
                    d.out_h = rh;
                }
                make_back_rtv();
                stats_.out_width = d.out_w;
                stats_.out_height = d.out_h;
                redraw = true;
            }
            if (box_->published() == last_seq && !redraw) continue;

            // Primero se espera a que la pantalla admita otro fotograma y SOLO DESPUES se coge
            // el mas nuevo: si durante la espera llega otro, se muestra ese (un fotograma menos de retraso).
            WaitForSingleObjectEx(d.waitable, 100, TRUE);
            bool fresh = box_->take(frame, last_seq);
            if (fresh) {
                last_seq = frame.seq;
                have_frame = true;
            }
            if (!fresh && !redraw) continue;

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

            // Pasada 2: a la ventana, centrado y sin deformar
            float black[4] = {0, 0, 0, 1};
            d.ctx->OMSetRenderTargets(1, &d.back_rtv, nullptr);
            d.ctx->ClearRenderTargetView(d.back_rtv, black);
            if (have_frame && d.rgb_srv) {
                double sx = (double)d.out_w / d.src_w, sy = (double)d.out_h / d.src_h;
                double s = std::min(sx, sy);
                float vw = (float)(d.src_w * s), vh = (float)(d.src_h * s);
                D3D11_VIEWPORT vp = {(d.out_w - vw) * 0.5f, (d.out_h - vh) * 0.5f, vw, vh, 0, 1};
                d.ctx->RSSetViewports(1, &vp);
                d.ctx->VSSetShader(d.vs, nullptr, 0);
                d.ctx->PSSetShader(d.ps_copy, nullptr, 0);
                d.ctx->PSSetShaderResources(0, 1, &d.rgb_srv);
                ID3D11SamplerState* smp_used = opts_->scaling.load() == 0 ? d.point : d.linear;
                d.ctx->PSSetSamplers(0, 1, &smp_used);
                d.ctx->Draw(3, 0);
                ID3D11ShaderResourceView* none = nullptr;
                d.ctx->PSSetShaderResources(0, 1, &none);
            }
            bool vsync = opts_->vsync.load() != 0;
            UINT flags = (!vsync && stats_.tearing_supported) ? DXGI_PRESENT_ALLOW_TEARING : 0;
            hr = d.swap->Present(vsync ? 1 : 0, flags);
            if (hr == DXGI_ERROR_DEVICE_REMOVED || hr == DXGI_ERROR_DEVICE_RESET) {
                fail("La tarjeta gráfica se reinició; vuelve a abrir el Gaming Mode");
                break;
            }
            redraw = false;
            if (fresh) {
                double lat = qpc_ms(qpc_now() - frame.arrival);
                avg = stats_.presented == 0 ? lat : avg * 0.95 + lat * 0.05;
                stats_.last_latency_ms = lat;
                stats_.avg_latency_ms = avg;
                ++stats_.presented;
            }
        }
    } while (false);

    d.release();
    if (avrt) AvRevertMmThreadCharacteristics(avrt);
    CoUninitialize();
}
