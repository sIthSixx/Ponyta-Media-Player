// AMD FSR 1 para el Gaming Mode de Ponyta (Kimera Studio, GPL-3.0).
// Usa ffx_a.h / ffx_fsr1.h oficiales de AMD (MIT). Se precompila con fxc al compilar el motor.
//   ps_easu: escala la imagen RGB nativa al tamano de la ventana (bordes nitidos, sin halos)
//   ps_rcas: afila un poco el resultado y lo dibuja en la ventana
#define A_GPU 1
#define A_HLSL 1
#include "ffx_a.h"

cbuffer FsrConstants : register(b0) {
    uint4 Const0;
    uint4 Const1;
    uint4 Const2;
    uint4 Const3;
    uint4 RcasCon;
    int4 Origin;     // esquina de la imagen dentro de la ventana (RCAS)
};
Texture2D<float4> Source : register(t0);
SamplerState LinearClamp : register(s0);

#define FSR_EASU_F 1
AF4 FsrEasuRF(AF2 p) { return Source.GatherRed(LinearClamp, p); }
AF4 FsrEasuGF(AF2 p) { return Source.GatherGreen(LinearClamp, p); }
AF4 FsrEasuBF(AF2 p) { return Source.GatherBlue(LinearClamp, p); }

#define FSR_RCAS_F 1
AF4 FsrRcasLoadF(ASU2 p) { return Source.Load(int3(p, 0)); }
void FsrRcasInputF(inout AF1 r, inout AF1 g, inout AF1 b) {}

#include "ffx_fsr1.h"

struct VSOut { float4 pos : SV_Position; float2 uv : TEXCOORD0; };

float4 ps_easu(VSOut i) : SV_Target {
    AF3 c;
    FsrEasuF(c, AU2(i.pos.xy), Const0, Const1, Const2, Const3);
    return float4(c, 1);
}

float4 ps_rcas(VSOut i) : SV_Target {
    AF3 c;
    FsrRcasF(c.r, c.g, c.b, AU2(int2(i.pos.xy) - Origin.xy), RcasCon);
    return float4(c, 1);
}
