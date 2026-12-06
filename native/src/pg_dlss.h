// DLSS Super Resolution para el Gaming Mode (solo graficas NVIDIA RTX).
// Kimera Studio - Licencia GPL-3.0 con excepcion para enlazar el SDK de NVIDIA DLSS.
//
// Un video de consola no trae vectores de movimiento ni profundidad: el movimiento lo calcula
// Galope (nuestro flujo optico) y la profundidad es plana. Sin el kit de NVIDIA al compilar
// (PG_HAVE_DLSS sin definir) todo esto queda vacio y DLSS simplemente no se ofrece.
#pragma once
#include <d3d11.h>
#include <string>

class Dlss {
public:
    ~Dlss() { shutdown(); }
    // Arranca NGX en este dispositivo. false si la grafica o el driver no tienen DLSS (why lo explica).
    bool init(ID3D11Device* dev, std::string& why);
    void shutdown();
    bool available() const { return ok_; }
    // Agranda `color` (src_w x src_h) a `out` (out_w x out_h, con UAV). mv: movimiento en pixeles del
    // fotograma actual al anterior (RG16F a resolucion nativa). reset: corte de escena.
    bool evaluate(ID3D11DeviceContext* ctx, ID3D11Resource* color, int src_w, int src_h, ID3D11Resource* mv,
                  ID3D11Resource* out, int out_w, int out_h, bool reset, std::string& mode);
    void release_feature();
private:
    bool ensure_feature(ID3D11DeviceContext* ctx, int src_w, int src_h, int out_w, int out_h);
    bool ensure_depth(int w, int h);
    ID3D11Device* dev_ = nullptr;
    void* params_ = nullptr;   // NVSDK_NGX_Parameter*
    void* handle_ = nullptr;   // NVSDK_NGX_Handle*
    ID3D11Texture2D* depth_ = nullptr;
    int dw_ = 0, dh_ = 0;
    int fs_w_ = 0, fs_h_ = 0, fo_w_ = 0, fo_h_ = 0, quality_ = -1;
    bool ok_ = false;
};
