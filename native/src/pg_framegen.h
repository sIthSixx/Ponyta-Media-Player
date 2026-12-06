// Generacion de fotogramas del Gaming Mode (ver shaders/pg_fg.hlsl).
// Kimera Studio - Licencia GPL-3.0
#pragma once
#include <d3d11.h>
#include <cstdint>

class FrameGen {
public:
    static constexpr double kMaxT = 1.35;   // hasta un tercio de fotograma de proyeccion pasado el ultimo real
    ~FrameGen() { release(); }
    bool init(ID3D11Device* dev, ID3D11VertexShader* vs, ID3D11SamplerState* linear);
    void release();
    void reset();   // olvida los fotogramas guardados (cambio de senal, pausa larga...)
    // Guarda un fotograma real del juego (RGB a resolucion nativa) con su instante y calcula el
    // movimiento respecto al anterior. Solo se llama con fotogramas nuevos, nunca con repeticiones.
    void push(ID3D11DeviceContext* ctx, ID3D11Texture2D* rgb, int w, int h, int64_t ts);
    // Dibuja el fotograma del instante `t_out` (QPC) en la textura de salida. false si aun no hay dos.
    bool render(ID3D11DeviceContext* ctx, int64_t t_out, double* used_t);
    // Escribe el movimiento del ultimo fotograma al anterior (pixeles nativos) en `rtv` (RG16F, w x h)
    bool motion(ID3D11DeviceContext* ctx, ID3D11RenderTargetView* rtv, int w, int h);
    // false: solo se calcula el flujo hacia atras (lo que necesita DLSS); la generacion necesita ambos
    void set_forward(bool on) { need_fwd_ = on; }
    // Modo ligero: el movimiento se calcula a 1/8 en lugar de 1/4 (para graficas que no llegan,
    // p. ej. un portatil con bateria). Se aplica desde el siguiente fotograma real.
    void set_light(bool on);
    bool light() const { return level_ > base_level(); }
    static int base_level();
    ID3D11ShaderResourceView* output() const { return out_srv_; }
    ID3D11ShaderResourceView* real(int age) const { return slot_[age == 0 ? cur_ : (cur_ + 1) % 2].rgb_srv; }
    ID3D11Texture2D* output_texture() const { return out_; }
    int frames() const { return count_; }
    int64_t ts(int age) const;   // 0 = el mas nuevo, 1 = el anterior
private:
    struct Slot {
        ID3D11Texture2D* rgb = nullptr;
        ID3D11ShaderResourceView* rgb_srv = nullptr;
        ID3D11Texture2D* luma = nullptr;             // piramide: mip 0 = 1/2, mip 4 = 1/32
        ID3D11ShaderResourceView* luma_srv[5] = {};
        ID3D11RenderTargetView* luma_rtv[5] = {};
    };
    struct FlowLevel {
        ID3D11Texture2D* tex[2] = {};                // [0] busqueda, [1] suavizado
        ID3D11ShaderResourceView* srv[2] = {};
        ID3D11RenderTargetView* rtv[2] = {};
        int w = 0, h = 0;
    };
    bool make_slots(int w, int h);
    void release_slots();
    void flow(ID3D11DeviceContext* ctx, Slot& a, Slot& b, FlowLevel* levels);
    void draw(ID3D11DeviceContext* ctx, ID3D11RenderTargetView* rtv, int w, int h, ID3D11PixelShader* ps,
              ID3D11ShaderResourceView* const* srvs, int nsrv);
    void set_constants(ID3D11DeviceContext* ctx, const void* data);

    ID3D11Device* dev_ = nullptr;
    ID3D11VertexShader* vs_ = nullptr;
    ID3D11SamplerState* linear_ = nullptr;
    ID3D11PixelShader *ps_luma_ = nullptr, *ps_down_ = nullptr, *ps_flow_ = nullptr, *ps_smooth_ = nullptr,
                      *ps_interp_ = nullptr, *ps_mv_ = nullptr;
    ID3D11Buffer* cb_ = nullptr;
    Slot slot_[2];
    FlowLevel fwd_[5], bwd_[5];   // flujo A->B y B->A por nivel (se usan los niveles 1..4)
    ID3D11Texture2D* out_ = nullptr;
    ID3D11RenderTargetView* out_rtv_ = nullptr;
    ID3D11ShaderResourceView* out_srv_ = nullptr;
    int w_ = 0, h_ = 0;
    int cur_ = 0;          // hueco donde esta el fotograma mas nuevo
    int count_ = 0;
    int64_t ts_[2] = {};
    bool flow_ready_ = false;
    bool need_fwd_ = true;
    int level_ = base_level();   // nivel de la piramide donde termina el flujo
};
