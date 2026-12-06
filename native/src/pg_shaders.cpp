// Shaders HLSL del Gaming Mode (se compilan al arrancar con D3DCompile).
// Kimera Studio - Licencia GPL-3.0
#include "pg_internal.h"

const char* kShaderSource = R"HLSL(
cbuffer Params : register(b0) {
    float4 coefR;     // fila R de la matriz YCbCr -> RGB
    float4 coefG;
    float4 coefB;
    float4 yuvOff;    // x: desplazamiento de Y, y: escala de Y, z: escala de croma
    float2 srcSize;
    float2 pad;
};

Texture2D<float4> t0 : register(t0);
Texture2D<float4> t1 : register(t1);
SamplerState s0 : register(s0);

struct V { float4 pos : SV_Position; float2 uv : TEXCOORD0; };

V vs_main(uint id : SV_VertexID) {
    V o;
    float2 uv = float2((id << 1) & 2, id & 2);
    o.pos = float4(uv * float2(2, -2) + float2(-1, 1), 0, 1);
    o.uv = uv;
    return o;
}

float3 yuv2rgb(float y, float u, float v) {
    float3 p = float3((y - yuvOff.x) * yuvOff.y, (u - 0.50196078) * yuvOff.z, (v - 0.50196078) * yuvOff.z);
    return saturate(float3(dot(coefR.xyz, p), dot(coefG.xyz, p), dot(coefB.xyz, p)));
}

// YUY2 subido como RGBA de medio ancho: cada texel es Y0 U Y1 V
float4 ps_yuy2(V i) : SV_Target {
    int2 px = int2(i.pos.xy);
    int2 t = int2(px.x >> 1, px.y);
    float4 a = t0.Load(int3(t, 0));
    float y = (px.x & 1) ? a.z : a.x;
    float u = a.y, v = a.w;
    if (px.x & 1) {  // croma interpolada entre pares vecinos
        int last = (int)(srcSize.x * 0.5) - 1;
        float4 b = t0.Load(int3(min(t.x + 1, last), t.y, 0));
        u = (u + b.y) * 0.5;
        v = (v + b.w) * 0.5;
    }
    return float4(yuv2rgb(y, u, v), 1);
}

// NV12: plano Y completo + plano UV a mitad de resolucion (filtrado bilineal)
float4 ps_nv12(V i) : SV_Target {
    int2 px = int2(i.pos.xy);
    float y = t0.Load(int3(px, 0)).r;
    float2 uv = t1.SampleLevel(s0, (float2(px) + 0.5) / srcSize, 0).rg;
    return float4(yuv2rgb(y, uv.x, uv.y), 1);
}

float4 ps_copy(V i) : SV_Target {
    return float4(t0.SampleLevel(s0, i.uv, 0).rgb, 1);
}
)HLSL";
