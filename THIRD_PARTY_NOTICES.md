# Avisos de terceros · Third-party notices

Ponyta Media Player es software libre bajo la **GNU GPL v3.0** ([`LICENSE`](LICENSE)).
El Gaming Mode integra tecnología de **NVIDIA** y **AMD**. Ponyta no es propietario de esa
tecnología, no está afiliado a NVIDIA ni a AMD, y ninguna de las dos lo patrocina ni respalda.
Sus bibliotecas se reparten sin modificar, en forma binaria, bajo las licencias de sus dueños.

*Ponyta Media Player is free software under the GNU GPL v3.0. Its Gaming Mode integrates
technology from NVIDIA and AMD. Ponyta does not own that technology and is not affiliated with,
sponsored or endorsed by NVIDIA or AMD. Their libraries are redistributed unmodified, in binary
form, under their owners' licenses.*

## Permiso adicional (GPL v3, sección 7) · Additional permission

Como permiso adicional según la sección 7 de la GNU GPL v3, el titular de los derechos de
Ponyta Media Player (César Neftalí Ureña, Kimera Studio) permite combinar o enlazar este
programa con el **NVIDIA DLSS SDK** y con el **AMD FidelityFX SDK** (o versiones modificadas de
ellos), y distribuir esa combinación. Las partes de esos kits se rigen por sus propias licencias,
no por la GPL; el resto de Ponyta sigue bajo la GPL v3.

*As an additional permission under section 7 of the GNU GPL v3, the copyright holder of Ponyta
Media Player grants permission to combine or link this program with the NVIDIA DLSS SDK and the
AMD FidelityFX SDK (or modified versions of them) and to convey the resulting combination. The
portions from those SDKs are governed by their own licenses, not by the GPL; the rest of Ponyta
remains under the GPL v3.*

---

## NVIDIA DLSS (Deep Learning Super Sampling)

- Usado en: Gaming Mode → Calidad de imagen → «NVIDIA DLSS» (solo gráficas NVIDIA GeForce RTX).
- Kit: NVIDIA DLSS SDK 310.9.16 — https://github.com/NVIDIA/DLSS
- Archivos repartidos: `nvngx_dlss.dll` (sin modificar) y la biblioteca `nvsdk_ngx_s.lib`
  enlazada dentro de `ponyta_gaming.dll`.
- Licencia: NVIDIA RTX SDKs License — copia completa en `licenses/NVIDIA_DLSS_SDK_license.txt`.

This software contains source code provided by NVIDIA Corporation.

Copyright © NVIDIA Corporation. All rights reserved.
NVIDIA, the NVIDIA logo, GeForce, GeForce RTX, NVIDIA RTX and NVIDIA DLSS are trademarks and/or
registered trademarks of NVIDIA Corporation in the U.S. and other countries.

### NVIDIA RTX Video Super Resolution

«RTX VSR» usa una extensión del controlador de NVIDIA a través de Direct3D 11 (la misma que usan
los navegadores). No se reparte ningún archivo de NVIDIA para esta función.

---

## AMD FidelityFX™ Super Resolution 3 (FSR 3) — Frame Generation

- Usado en: Gaming Mode → Generación de fotogramas → «AMD FSR 3».
- Kit: AMD FidelityFX (FSR) SDK 2.4.0 — https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK
- Archivos repartidos sin modificar: `amd_fidelityfx_loader_dx12.dll`,
  `amd_fidelityfx_framegeneration_dx12.dll`.
- Licencia completa y avisos de terceros de AMD: `licenses/AMD_FidelityFX_SDK_license.md` y
  `licenses/AMD_FidelityFX_SDK_3rdpartynotice.md`.

Copyright (C) Advanced Micro Devices, Inc.

REDISTRIBUTION: Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the “Software”), to install, reproduce, copy and distribute copies of the Software, in binary form only, and to permit persons to whom the Software is provided to do the same, provided that the following conditions are met:

No reverse engineering, decompilation, or disassembly of this Software is permitted.

Redistributions must reproduce the above copyright notice, this permission notice, and the following disclaimers and notices in the Software documentation and/or other materials provided with the Software.

DISCLAIMER: THE USE OF THE SOFTWARE IS AT YOUR SOLE RISK.  THE SOFTWARE IS PROVIDED “AS IS” AND WITHOUT WARRANTY OF ANY KIND AND COPYRIGHT HOLDER AND ITS LICENSORS EXPRESSLY DISCLAIM ALL WARRANTIES, EXPRESS AND IMPLIED, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NON-INFRINGEMENT. COPYRIGHT HOLDER AND ITS LICENSORS DO NOT WARRANT THAT THE SOFTWARE WILL MEET YOUR REQUIREMENTS, OR THAT THE OPERATION OF THE SOFTWARE WILL BE UNINTERRUPTED OR ERROR-FREE.  THE ENTIRE RISK ASSOCIATED WITH THE USE OF THE SOFTWARE IS ASSUMED BY YOU.  FURTHERMORE, COPYRIGHT HOLDER AND ITS LICENSORS DO NOT WARRANT OR MAKE ANY REPRESENTATIONS REGARDING THE USE OR THE RESULTS OF THE USE OF THE SOFTWARE IN TERMS OF ITS CORRECTNESS, ACCURACY, RELIABILITY, CURRENTNESS, OR OTHERWISE.

DISCLAIMER: UNDER NO CIRCUMSTANCES INCLUDING NEGLIGENCE, SHALL COPYRIGHT HOLDER AND ITS LICENSORS OR ITS DIRECTORS, OFFICERS, EMPLOYEES OR AGENTS (“AUTHORIZED REPRESENTATIVES”) BE LIABLE FOR ANY INCIDENTAL, INDIRECT, SPECIAL OR CONSEQUENTIAL DAMAGES (INCLUDING DAMAGES FOR LOSS OF BUSINESS PROFITS, BUSINESS INTERRUPTION, LOSS OF BUSINESS INFORMATION, AND THE LIKE) ARISING OUT OF THE USE, MISUSE OR INABILITY TO USE THE SOFTWARE, BREACH OR DEFAULT, INCLUDING THOSE ARISING FROM INFRINGEMENT OR ALLEGED INFRINGEMENT OF ANY PATENT, TRADEMARK, COPYRIGHT OR OTHER INTELLECTUAL PROPERTY RIGHT EVEN IF COPYRIGHT HOLDER AND ITS AUTHORIZED REPRESENTATIVES HAS BEEN ADVISED OF THE POSSIBILITY OF SUCH DAMAGES.  IN NO EVENT SHALL COPYRIGHT HOLDER OR ITS AUTHORIZED REPRESENTATIVES TOTAL LIABILITY FOR ALL DAMAGES, LOSSES, AND CAUSES OF ACTION (WHETHER IN CONTRACT, TORT (INCLUDING NEGLIGENCE) OR OTHERWISE) EXCEED THE AMOUNT OF US$10.

AMD, the AMD Arrow logo, FidelityFX, FSR and combinations thereof are trademarks of Advanced Micro
Devices, Inc.

---

## AMD FidelityFX™ Super Resolution 1 (FSR 1)

- Usado en: Gaming Mode → Calidad de imagen → «AMD FSR» (EASU + RCAS).
- Código: `ffx_a.h` y `ffx_fsr1.h` sin modificar, de https://github.com/GPUOpen-Effects/FidelityFX-FSR
  (en `native/third_party/fsr1`).

```
Copyright (c) 2021 Advanced Micro Devices, Inc. All rights reserved.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.  IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```
