// Generacion de fotogramas del Gaming Mode de Ponyta: flujo optico propio + interpolacion.
// Kimera Studio - Licencia GPL-3.0
//
// Por cada fotograma REAL nuevo del juego (las repeticiones de la consola no cuentan):
//   1. se guarda su imagen RGB y una piramide de luma (1/2 ... 1/32), ~0,1 ms;
//   2. se busca el movimiento entre el anterior y este, de grueso a fino, en los dos sentidos.
// Por cada refresco de la pantalla:
//   3. se dibuja el instante que toca mezclando los dos fotogramas desplazados segun el movimiento.
// Todo menos el paso 3 trabaja a 1/4 de resolucion o menos, para no cargar la grafica.
#include "pg_framegen.h"
#include "pg_internal.h"

#include <algorithm>

#include "pg_fg_luma.h"   // generados por fxc desde shaders/pg_fg.hlsl
#include "pg_fg_down.h"
#include "pg_fg_flow.h"
#include "pg_fg_smooth.h"
#include "pg_fg_interp.h"
#include "pg_fg_mv.h"

namespace {
struct FgConstants {
    int32_t level_size[2];
    int32_t radius;
    int32_t coarsest;
    float lambda;
    float t;
    float flow_scale;
    float pad0;
    float src_size[2];
    float flow_size[2];
};
static_assert(sizeof(FgConstants) == 48, "debe coincidir con el cbuffer del shader");

constexpr int kLevels = 5;      // mips de la piramide de luma
// El flujo final se queda a 1/4 de resolucion (PG_FG_LEVEL=2 lo baja a 1/8, solo para pruebas)
static const int kBaseLevel = [] {
    char v[8] = {};
    int l = GetEnvironmentVariableA("PG_FG_LEVEL", v, sizeof(v)) ? atoi(v) : 1;
    return l >= 1 && l <= 3 ? l : 1;
}();

int mip_size(int full, int mip) { return std::max(1, full >> (mip + 1)); }
}  // namespace

bool FrameGen::init(ID3D11Device* dev, ID3D11VertexShader* vs, ID3D11SamplerState* linear) {
    release();
    dev_ = dev;
    vs_ = vs;
    linear_ = linear;
    bool ok = SUCCEEDED(dev->CreatePixelShader(g_fg_luma, sizeof(g_fg_luma), nullptr, &ps_luma_)) &&
              SUCCEEDED(dev->CreatePixelShader(g_fg_down, sizeof(g_fg_down), nullptr, &ps_down_)) &&
              SUCCEEDED(dev->CreatePixelShader(g_fg_flow, sizeof(g_fg_flow), nullptr, &ps_flow_)) &&
              SUCCEEDED(dev->CreatePixelShader(g_fg_smooth, sizeof(g_fg_smooth), nullptr, &ps_smooth_)) &&
              SUCCEEDED(dev->CreatePixelShader(g_fg_interp, sizeof(g_fg_interp), nullptr, &ps_interp_)) &&
              SUCCEEDED(dev->CreatePixelShader(g_fg_mv, sizeof(g_fg_mv), nullptr, &ps_mv_));
    D3D11_BUFFER_DESC bd = {};
    bd.ByteWidth = sizeof(FgConstants);
    bd.Usage = D3D11_USAGE_DEFAULT;
    bd.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
    ok = ok && SUCCEEDED(dev->CreateBuffer(&bd, nullptr, &cb_));
    if (!ok) release();
    return ok;
}

void FrameGen::release() {
    release_slots();
    safe_release(cb_);
    safe_release(ps_mv_); safe_release(ps_interp_); safe_release(ps_smooth_); safe_release(ps_flow_); safe_release(ps_down_);
    safe_release(ps_luma_);
    dev_ = nullptr;
}

void FrameGen::reset() {
    count_ = 0;
    flow_ready_ = false;
}

void FrameGen::release_slots() {
    for (auto& s : slot_) {
        for (int m = 0; m < kLevels; ++m) { safe_release(s.luma_srv[m]); safe_release(s.luma_rtv[m]); }
        safe_release(s.luma); safe_release(s.rgb_srv); safe_release(s.rgb);
    }
    for (auto* lv : {fwd_, bwd_})
        for (int k = 0; k < kLevels; ++k)
            for (int j = 0; j < 2; ++j) { safe_release(lv[k].srv[j]); safe_release(lv[k].rtv[j]); safe_release(lv[k].tex[j]); }
    safe_release(out_srv_); safe_release(out_rtv_); safe_release(out_);
    w_ = h_ = 0;
    reset();
}

bool FrameGen::make_slots(int w, int h) {
    release_slots();
    D3D11_TEXTURE2D_DESC td = {};
    td.Width = (UINT)w;
    td.Height = (UINT)h;
    td.MipLevels = 1;
    td.ArraySize = 1;
    td.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    td.SampleDesc.Count = 1;
    td.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    for (auto& s : slot_) {
        td.Width = (UINT)w;
        td.Height = (UINT)h;
        td.MipLevels = 1;
        td.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
        td.BindFlags = D3D11_BIND_SHADER_RESOURCE;
        if (FAILED(dev_->CreateTexture2D(&td, nullptr, &s.rgb)) ||
            FAILED(dev_->CreateShaderResourceView(s.rgb, nullptr, &s.rgb_srv)))
            return false;
        D3D11_TEXTURE2D_DESC ld = td;
        ld.Width = (UINT)mip_size(w, 0);
        ld.Height = (UINT)mip_size(h, 0);
        ld.MipLevels = kLevels;
        ld.Format = DXGI_FORMAT_R16_FLOAT;
        ld.BindFlags = D3D11_BIND_SHADER_RESOURCE | D3D11_BIND_RENDER_TARGET;
        if (FAILED(dev_->CreateTexture2D(&ld, nullptr, &s.luma))) return false;
        for (int m = 0; m < kLevels; ++m) {
            D3D11_SHADER_RESOURCE_VIEW_DESC sv = {};
            sv.Format = ld.Format;
            sv.ViewDimension = D3D11_SRV_DIMENSION_TEXTURE2D;
            sv.Texture2D.MostDetailedMip = (UINT)m;
            sv.Texture2D.MipLevels = 1;
            D3D11_RENDER_TARGET_VIEW_DESC rv = {};
            rv.Format = ld.Format;
            rv.ViewDimension = D3D11_RTV_DIMENSION_TEXTURE2D;
            rv.Texture2D.MipSlice = (UINT)m;
            if (FAILED(dev_->CreateShaderResourceView(s.luma, &sv, &s.luma_srv[m])) ||
                FAILED(dev_->CreateRenderTargetView(s.luma, &rv, &s.luma_rtv[m])))
                return false;
        }
    }
    for (auto* lv : {fwd_, bwd_})
        for (int k = 1; k < kLevels; ++k) {   // se reservan todos: el modo ligero solo para antes
            D3D11_TEXTURE2D_DESC fd = td;
            fd.Width = (UINT)mip_size(w, k);
            fd.Height = (UINT)mip_size(h, k);
            fd.MipLevels = 1;
            fd.Format = DXGI_FORMAT_R16G16B16A16_FLOAT;
            fd.BindFlags = D3D11_BIND_SHADER_RESOURCE | D3D11_BIND_RENDER_TARGET;
            lv[k].w = (int)fd.Width;
            lv[k].h = (int)fd.Height;
            for (int j = 0; j < 2; ++j)
                if (FAILED(dev_->CreateTexture2D(&fd, nullptr, &lv[k].tex[j])) ||
                    FAILED(dev_->CreateShaderResourceView(lv[k].tex[j], nullptr, &lv[k].srv[j])) ||
                    FAILED(dev_->CreateRenderTargetView(lv[k].tex[j], nullptr, &lv[k].rtv[j])))
                    return false;
        }
    td.Width = (UINT)w;
    td.Height = (UINT)h;
    td.MipLevels = 1;
    td.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    td.BindFlags = D3D11_BIND_SHADER_RESOURCE | D3D11_BIND_RENDER_TARGET;
    if (FAILED(dev_->CreateTexture2D(&td, nullptr, &out_)) ||
        FAILED(dev_->CreateRenderTargetView(out_, nullptr, &out_rtv_)) ||
        FAILED(dev_->CreateShaderResourceView(out_, nullptr, &out_srv_)))
        return false;
    w_ = w;
    h_ = h;
    return true;
}

void FrameGen::set_constants(ID3D11DeviceContext* ctx, const void* data) {
    ctx->UpdateSubresource(cb_, 0, nullptr, data, 0, 0);
}

void FrameGen::draw(ID3D11DeviceContext* ctx, ID3D11RenderTargetView* rtv, int w, int h, ID3D11PixelShader* ps,
                    ID3D11ShaderResourceView* const* srvs, int nsrv) {
    D3D11_VIEWPORT vp = {0, 0, (float)w, (float)h, 0, 1};
    ctx->OMSetRenderTargets(1, &rtv, nullptr);
    ctx->RSSetViewports(1, &vp);
    ctx->VSSetShader(vs_, nullptr, 0);
    ctx->PSSetShader(ps, nullptr, 0);
    ctx->PSSetShaderResources(0, (UINT)nsrv, srvs);
    ctx->PSSetSamplers(0, 1, &linear_);
    ctx->PSSetConstantBuffers(0, 1, &cb_);
    ctx->Draw(3, 0);
    ID3D11ShaderResourceView* none[4] = {};
    ctx->PSSetShaderResources(0, 4, none);
    ctx->OMSetRenderTargets(0, nullptr, nullptr);
}

int64_t FrameGen::ts(int age) const {
    if (age >= count_) return 0;
    return ts_[(cur_ + 2 - age) % 2];
}

void FrameGen::push(ID3D11DeviceContext* ctx, ID3D11Texture2D* rgb, int w, int h, int64_t ts) {
    if (!dev_ || !cb_) return;
    if (w != w_ || h != h_) {
        if (!make_slots(w, h)) { release_slots(); return; }
    }
    if (count_ > 0) cur_ = (cur_ + 1) % 2;
    Slot& s = slot_[cur_];
    ctx->CopyResource(s.rgb, rgb);
    ts_[cur_] = ts;
    count_ = std::min(count_ + 1, 2);
    // Piramide de luma
    FgConstants c = {};
    set_constants(ctx, &c);
    draw(ctx, s.luma_rtv[0], mip_size(w, 0), mip_size(h, 0), ps_luma_, &s.rgb_srv, 1);
    for (int m = 1; m < kLevels; ++m)
        draw(ctx, s.luma_rtv[m], mip_size(w, m), mip_size(h, m), ps_down_, &s.luma_srv[m - 1], 1);
    flow_ready_ = false;
    if (count_ == 2) {
        Slot& a = slot_[(cur_ + 1) % 2];
        if (need_fwd_) flow(ctx, a, s, fwd_);
        flow(ctx, s, a, bwd_);
        flow_ready_ = true;
    }
}

void FrameGen::flow(ID3D11DeviceContext* ctx, Slot& a, Slot& b, FlowLevel* levels) {
    for (int k = kLevels - 1; k >= level_; --k) {
        FlowLevel& lv = levels[k];
        FgConstants c = {};
        c.level_size[0] = lv.w;
        c.level_size[1] = lv.h;
        c.radius = k == kLevels - 1 ? 4 : k == kLevels - 2 ? 2 : 1;
        c.coarsest = k == kLevels - 1 ? 1 : 0;
        c.lambda = 1.0f;
        set_constants(ctx, &c);
        ID3D11ShaderResourceView* in[3] = {a.luma_srv[k], b.luma_srv[k], k + 1 < kLevels ? levels[k + 1].srv[1] : nullptr};
        draw(ctx, lv.rtv[0], lv.w, lv.h, ps_flow_, in, 3);
        draw(ctx, lv.rtv[1], lv.w, lv.h, ps_smooth_, &lv.srv[0], 1);
    }
}

bool FrameGen::motion(ID3D11DeviceContext* ctx, ID3D11RenderTargetView* rtv, int w, int h) {
    if (count_ < 2 || !flow_ready_ || !ps_mv_) return false;
    FgConstants c = {};
    c.flow_scale = (float)w_ / (float)bwd_[level_].w;
    set_constants(ctx, &c);
    draw(ctx, rtv, w, h, ps_mv_, &bwd_[level_].srv[1], 1);
    return true;
}

bool FrameGen::render(ID3D11DeviceContext* ctx, int64_t t_out, double* used_t) {
    if (count_ < 2 || !flow_ready_ || !out_) return false;
    const Slot& b = slot_[cur_];
    const Slot& a = slot_[(cur_ + 1) % 2];
    int64_t ta = ts_[(cur_ + 1) % 2], tb = ts_[cur_];
    double t = tb > ta ? (double)(t_out - ta) / (double)(tb - ta) : 1.0;
    t = std::clamp(t, 0.0, kMaxT);   // algo mas de 1: se proyecta el movimiento si el real se retrasa
    if (used_t) *used_t = t;
    if (t >= 0.995 && t <= 1.005) { ctx->CopyResource(out_, b.rgb); return true; }   // el real: nada que inventar
    if (t <= 0.005) { ctx->CopyResource(out_, a.rgb); return true; }
    FgConstants c = {};
    c.level_size[0] = fwd_[level_].w;
    c.level_size[1] = fwd_[level_].h;
    c.t = (float)t;
    c.flow_scale = (float)w_ / (float)fwd_[level_].w;
    c.src_size[0] = (float)w_;
    c.src_size[1] = (float)h_;
    c.flow_size[0] = (float)fwd_[level_].w;
    c.flow_size[1] = (float)fwd_[level_].h;
    set_constants(ctx, &c);
    ID3D11ShaderResourceView* in[4] = {a.rgb_srv, b.rgb_srv, fwd_[level_].srv[1], bwd_[level_].srv[1]};
    draw(ctx, out_rtv_, w_, h_, ps_interp_, in, 4);
    return true;
}

int FrameGen::base_level() { return kBaseLevel; }

void FrameGen::set_light(bool on) {
    const int want = on ? std::min(kBaseLevel + 1, kLevels - 2) : kBaseLevel;
    if (want == level_) return;
    level_ = want;
    flow_ready_ = false;   // el flujo guardado es del otro nivel: se rehace con el proximo fotograma
}
