// Ponyta Media Player - motor nativo del Gaming Mode
// Kimera Studio - Licencia GPL-3.0
// Diagnostico de fluidez (solo con PG_FG_TRACE=ruta.csv): por cada fotograma mostrado guarda
// cuando se pidio, a que instante del juego corresponde, si era generado, en que refresco de la
// pantalla salio de verdad (estadisticas de DXGI) y donde esta el bloque blanco de la franja
// superior del patron de prueba (para comprobar que la interpolacion lo pone en su sitio).
#pragma once
#include "pg_internal.h"

#include <d3d11.h>
#include <dxgi1_3.h>

#include <cstdio>
#include <map>
#include <vector>

class FgTrace {
public:
    struct Rec {
        UINT present_id = 0;
        int64_t t_call = 0;      // justo antes de Present
        int64_t t_content = 0;   // instante del juego que se ve
        int gen = 0;             // 1 = fotograma generado
        int fresh = 0;           // llego un fotograma nuevo de la capturadora en esta vuelta
        double interval = 0;     // separacion media entre fotogramas del juego (ms)
        int x0 = -1, x1 = -1;    // bordes del bloque blanco en la fila de muestra
        int ghost = 0;           // pixeles a medias (mezcla en lugar de movimiento)
        double aux = -1;         // dato libre para depurar (p. ej. la t de interpolacion)
    };

    bool start() {
        char p[MAX_PATH] = {};
        if (GetEnvironmentVariableA("PG_FG_TRACE", p, MAX_PATH) == 0) return false;
        path_ = p;
        on_ = true;
        recs_.reserve(20000);
        return true;
    }
    bool on() const { return on_; }

    // Tras Present: guarda el registro y copia una fila del fotograma mostrado para leerla luego
    void after_present(ID3D11Device* dev, ID3D11DeviceContext* ctx, IDXGISwapChain2* swap,
                       ID3D11ShaderResourceView* shown, int src_w, int src_h, Rec r) {
        if (!on_) return;
        UINT id = 0;
        swap->GetLastPresentCount(&id);
        r.present_id = id;
        DXGI_FRAME_STATISTICS fs = {};
        if (SUCCEEDED(swap->GetFrameStatistics(&fs)) && fs.PresentCount)
            sync_[fs.PresentCount] = {fs.PresentRefreshCount, fs.SyncQPCTime.QuadPart};
        size_t idx = recs_.size();
        recs_.push_back(r);
        // Ring de copias: se lee la de hace 3 vueltas para no frenar la grafica
        const int slot = (int)(idx % kRing);
        collect(ctx, slot);
        if (!shown || src_w <= 0 || src_h < 64) return;
        if (src_w != w_) {
            for (auto& s : stage_) safe_release(s);
            D3D11_TEXTURE2D_DESC td = {};
            td.Width = (UINT)src_w;
            td.Height = 1;
            td.MipLevels = 1;
            td.ArraySize = 1;
            td.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
            td.SampleDesc.Count = 1;
            td.Usage = D3D11_USAGE_STAGING;
            td.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
            for (auto& s : stage_)
                if (FAILED(dev->CreateTexture2D(&td, nullptr, &s))) return;
            w_ = src_w;
        }
        ID3D11Resource* res = nullptr;
        shown->GetResource(&res);
        if (!res) return;
        D3D11_BOX box = {0, 32, 0, (UINT)src_w, 33, 1};
        ctx->CopySubresourceRegion(stage_[slot], 0, 0, 0, 0, res, 0, &box);
        res->Release();
        pending_[slot] = (long long)idx;
    }

    void finish(ID3D11DeviceContext* ctx) {
        if (!on_) return;
        for (int s = 0; s < kRing; ++s) collect(ctx, s);
        for (auto& s : stage_) safe_release(s);
        FILE* f = nullptr;
        if (fopen_s(&f, path_.c_str(), "w") != 0 || !f) return;
        fprintf(f, "present_id,t_call_ms,t_content_ms,gen,fresh,interval_ms,x0,x1,ghost,refresh,sync_ms,aux\n");
        const int64_t base = recs_.empty() ? 0 : recs_[0].t_call;
        for (auto& r : recs_) {
            auto it = sync_.find(r.present_id);
            long long rc = it != sync_.end() ? (long long)it->second.first : -1;
            double sm = it != sync_.end() ? qpc_ms(it->second.second - base) : -1;
            fprintf(f, "%u,%.3f,%.3f,%d,%d,%.2f,%d,%d,%d,%lld,%.3f,%.3f\n", r.present_id, qpc_ms(r.t_call - base),
                    qpc_ms(r.t_content - base), r.gen, r.fresh, r.interval, r.x0, r.x1, r.ghost, rc, sm, r.aux);
        }
        fclose(f);
        pg_log("trace: %zu fotogramas guardados en %s", recs_.size(), path_.c_str());
    }

private:
    static constexpr int kRing = 4;

    void collect(ID3D11DeviceContext* ctx, int slot) {
        long long idx = pending_[slot];
        if (idx < 0 || !stage_[slot]) return;
        pending_[slot] = -1;
        D3D11_MAPPED_SUBRESOURCE m;
        if (FAILED(ctx->Map(stage_[slot], 0, D3D11_MAP_READ, 0, &m))) return;
        const uint8_t* px = (const uint8_t*)m.pData;
        Rec& r = recs_[(size_t)idx];
        int x0 = -1, x1 = -1, ghost = 0;
        for (int x = 0; x < w_; ++x) {
            int l = px[x * 4 + 1];   // verde: blanco ~255, negro ~0
            if (l > 128) {
                if (x0 < 0) x0 = x;
                x1 = x;
            }
            if (l > 40 && l < 215) ++ghost;
        }
        ctx->Unmap(stage_[slot], 0);
        r.x0 = x0;
        r.x1 = x1;
        r.ghost = ghost;
    }

    bool on_ = false;
    std::string path_;
    std::vector<Rec> recs_;
    std::map<UINT, std::pair<UINT, int64_t>> sync_;
    ID3D11Texture2D* stage_[kRing] = {};
    long long pending_[kRing] = {-1, -1, -1, -1};
    int w_ = 0;
};
