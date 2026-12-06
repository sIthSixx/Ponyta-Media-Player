// Generacion de fotogramas del Gaming Mode de Ponyta (Kimera Studio, GPL-3.0).
// Flujo optico propio (busqueda por bloques de grueso a fino sobre una piramide de luma) e
// interpolacion compensada en movimiento entre los dos ultimos fotogramas reales del juego.
// Todo trabaja a resoluciones reducidas salvo la mezcla final: muy barato para la GPU.

struct VSOut { float4 pos : SV_Position; float2 uv : TEXCOORD0; };

Texture2D<float4> T0 : register(t0);
Texture2D<float4> T1 : register(t1);
Texture2D<float4> T2 : register(t2);
Texture2D<float4> T3 : register(t3);
SamplerState Linear : register(s0);

cbuffer FgConstants : register(b0) {
    int2 LevelSize;      // tamano del nivel de la piramide en el que se trabaja
    int Radius;          // radio de busqueda alrededor de la prediccion
    int Coarsest;        // 1 = nivel mas grueso (sin prediccion previa)
    float Lambda;        // penalizacion por alejarse de la prediccion (suavidad)
    float T;             // posicion temporal del fotograma a generar (0 = A, 1 = B)
    float FlowScale;     // pixeles de pantalla por pixel del nivel del flujo
    float Pad0;
    float2 SrcSize;      // tamano de los fotogramas a resolucion nativa
    float2 FlowSize;     // tamano de la textura de flujo
};

// ---------------------------------------------------------------- piramide de luma
float ps_luma(VSOut i) : SV_Target {   // RGB nativo -> luma a la mitad (cada muestra lineal promedia 2x2)
    float3 c = T0.SampleLevel(Linear, i.uv, 0).rgb;
    return dot(c, float3(0.299, 0.587, 0.114)) * 255.0;
}

float ps_down(VSOut i) : SV_Target {   // nivel -> siguiente nivel (mitad)
    return T0.SampleLevel(Linear, i.uv, 0).r;
}

// ---------------------------------------------------------------- flujo optico
// T0 = luma A del nivel, T1 = luma B del nivel, T2 = flujo del nivel mas grueso (x2 al subir)
float patch_cost(int2 p, int2 q) {
    float s = 0;
    [unroll] for (int y = -2; y <= 2; ++y)
        [unroll] for (int x = -2; x <= 2; ++x) {
            int2 a = clamp(p + int2(x, y), int2(0, 0), LevelSize - 1);
            int2 b = clamp(q + int2(x, y), int2(0, 0), LevelSize - 1);
            s += abs(T0.Load(int3(a, 0)).r - T1.Load(int3(b, 0)).r);
        }
    return s / 25.0;
}

float2 coarse_flow(int2 p) {
    if (Coarsest) return float2(0, 0);
    float2 uv = (float2(p) + 0.5) / float2(LevelSize);
    return T2.SampleLevel(Linear, uv, 0).xy * 2.0;
}

float4 ps_flow(VSOut i) : SV_Target {
    int2 p = int2(i.pos.xy);
    float2 pred = coarse_flow(p);
    float2 best = pred;
    float bestCost = 1e9;
    // Candidatos 1: ventana alrededor de la prediccion
    int2 base = int2(round(pred));
    float costs[3][3] = {{1e9, 1e9, 1e9}, {1e9, 1e9, 1e9}, {1e9, 1e9, 1e9}};
    int2 bestI = base;
    [loop] for (int dy = -Radius; dy <= Radius; ++dy)
        [loop] for (int dx = -Radius; dx <= Radius; ++dx) {
            int2 c = base + int2(dx, dy);
            float cost = patch_cost(p, p + c) + Lambda * (abs(c.x - pred.x) + abs(c.y - pred.y)) * 0.25;
            if (cost < bestCost) { bestCost = cost; bestI = c; }
        }
    // Candidatos 2: lo que dicen los vecinos del nivel grueso (propaga el movimiento de objetos grandes)
    if (!Coarsest) {
        int2 offs[4] = {int2(-4, 0), int2(4, 0), int2(0, -4), int2(0, 4)};
        [unroll] for (int k = 0; k < 4; ++k) {
            int2 c = int2(round(coarse_flow(p + offs[k])));
            float cost = patch_cost(p, p + c) + Lambda * (abs(c.x - pred.x) + abs(c.y - pred.y)) * 0.25;
            if (cost < bestCost) { bestCost = cost; bestI = c; }
        }
    }
    // Afinado por debajo del pixel: parabola con los costes vecinos
    float cx0 = patch_cost(p, p + bestI - int2(1, 0)), cx1 = patch_cost(p, p + bestI + int2(1, 0));
    float cy0 = patch_cost(p, p + bestI - int2(0, 1)), cy1 = patch_cost(p, p + bestI + int2(0, 1));
    float c0 = patch_cost(p, p + bestI);
    float dxs = 0, dys = 0;
    float denx = cx0 - 2 * c0 + cx1, deny = cy0 - 2 * c0 + cy1;
    if (denx > 1e-3) dxs = clamp(0.5 * (cx0 - cx1) / denx, -0.5, 0.5);
    if (deny > 1e-3) dys = clamp(0.5 * (cy0 - cy1) / deny, -0.5, 0.5);
    best = float2(bestI) + float2(dxs, dys);
    return float4(best, c0, 1);
}

// Suavizado del flujo: media ponderada 3x3 que respeta los bordes (pesa mas donde el ajuste es bueno)
float4 ps_smooth(VSOut i) : SV_Target {
    int2 p = int2(i.pos.xy);
    float4 center = T0.Load(int3(p, 0));
    float2 acc = 0;
    float wsum = 0;
    [unroll] for (int y = -1; y <= 1; ++y)
        [unroll] for (int x = -1; x <= 1; ++x) {
            float4 f = T0.Load(int3(clamp(p + int2(x, y), int2(0, 0), LevelSize - 1), 0));
            float w = 1.0 / (1.0 + f.z) / (1.0 + 0.5 * length(f.xy - center.xy));
            acc += f.xy * w;
            wsum += w;
        }
    return float4(acc / wsum, center.z, 1);
}

// ---------------------------------------------------------------- fotograma intermedio
// T0 = A, T1 = B (RGB nativo); T2 = flujo A->B, T3 = flujo B->A (en pixeles del nivel)
float4 ps_interp(VSOut i) : SV_Target {
    float2 uv = i.uv;
    float2 toPix = FlowScale / SrcSize;                         // pixeles del nivel -> uv
    float4 fab = T2.SampleLevel(Linear, uv, 0);
    float4 fba = T3.SampleLevel(Linear, uv, 0);
    float2 uvA = uv - T * fab.xy * toPix;                       // de donde viene este punto en A
    float2 uvB = uv - (1 - T) * fba.xy * toPix;                 // y en B
    float3 a = T0.SampleLevel(Linear, uvA, 0).rgb;
    float3 b = T1.SampleLevel(Linear, uvB, 0).rgb;
    // Fiabilidad: el flujo de ida y el de vuelta deben anularse
    float2 backAtA = T3.SampleLevel(Linear, uv + (1 - T) * fab.xy * toPix, 0).xy;
    float2 fwdAtB = T2.SampleLevel(Linear, uv + T * fba.xy * toPix, 0).xy;
    float eA = length(fab.xy + backAtA) * FlowScale;            // en pixeles de pantalla
    float eB = length(fba.xy + fwdAtB) * FlowScale;
    float wA = saturate(1 - T) * exp(-eA * 0.35) + 1e-4 * step(T, 1.0);   // pasado B (T > 1) solo cuenta B
    float wB = min(T, 1.0) * exp(-eB * 0.35) + 1e-4;
    float3 c = (a * wA + b * wB) / (wA + wB);
    // Donde ninguno de los dos flujos es fiable, se usa el fotograma real mas cercano (sin fantasmas)
    float trust = T > 1.0 ? saturate(exp(-eB * 0.35) * 1.5)
                          : saturate(max(exp(-eA * 0.35), exp(-eB * 0.35)) * 1.5);
    float3 nearest = T < 0.5 ? T0.SampleLevel(Linear, uv, 0).rgb : T1.SampleLevel(Linear, uv, 0).rgb;
    return float4(lerp(nearest, c, trust), 1);
}

// ---------------------------------------------------------------- vectores de movimiento para DLSS
// Del fotograma actual al anterior, en pixeles de la resolucion nativa (convencion de DLSS)
float2 ps_mv(VSOut i) : SV_Target {
    return T0.SampleLevel(Linear, i.uv, 0).xy * FlowScale;
}
