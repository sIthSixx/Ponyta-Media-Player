// AMD FSR 3 Frame Generation como motor experimental del Gaming Mode.
// Kimera Studio - Licencia GPL-3.0 con excepcion para usar los binarios de AMD FidelityFX.
//
// FSR 3 solo existe para DirectX 12 y nuestro motor dibuja con DirectX 11, asi que esto es un
// puente: texturas y una valla compartidas entre los dos dispositivos de la misma grafica. El
// movimiento lo pone Galope y la profundidad es plana (un video no la trae). FSR 3 solo inventa el
// fotograma de en medio (x2). Sin el kit de AMD al compilar (PG_HAVE_FSR3) queda vacio.
#pragma once
#include <d3d11.h>
#include <cstdint>
#include <string>

class Fsr3Fg {
public:
    ~Fsr3Fg() { shutdown(); }
    bool init(ID3D11Device* dev, std::string& why);
    void shutdown();
    bool available() const { return ok_; }
    // Prepara las texturas compartidas para fotogramas de w x h
    bool ensure(int w, int h);
    // Donde Galope escribe el movimiento (RG16F, pixeles del actual al anterior)
    ID3D11RenderTargetView* motion_rtv() const { return mv_rtv_; }
    // Nuevo fotograma real: genera el de en medio entre el anterior y este. false si fallo.
    bool generate(ID3D11DeviceContext* ctx, ID3D11Texture2D* rgb, bool have_motion, bool reset, float dt_ms);
    ID3D11ShaderResourceView* output() const { return out_srv_; }
    const std::string& version() const { return version_; }
private:
    struct Impl;
    Impl* p_ = nullptr;
    ID3D11RenderTargetView* mv_rtv_ = nullptr;
    ID3D11ShaderResourceView* out_srv_ = nullptr;
    std::string version_;
    bool ok_ = false;
};
