# Descarga los kits oficiales que usa el Gaming Mode y los deja en native/third_party.
# No se suben al repositorio (tienen licencia propia de sus fabricantes, ver THIRD_PARTY_NOTICES.md):
#   - NVIDIA DLSS SDK 310.9.16      https://github.com/NVIDIA/DLSS
#   - AMD FidelityFX (FSR) SDK 2.4.0 https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK
# Solo se baja lo necesario (cabeceras, bibliotecas y licencias). Uso:
#   .\native\fetch_sdks.ps1
# Si ya estan, no hace nada (pasa -Force para volver a bajarlos).
param([switch]$Force)

$ErrorActionPreference = 'Stop'
$root = Join-Path $PSScriptRoot 'third_party'
$tmp = Join-Path ([IO.Path]::GetTempPath()) ('ponyta-sdks-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force $root, $tmp | Out-Null

function Get-Sparse([string]$url, [string]$tag, [string]$dir, [string[]]$paths) {
    # Clon superficial y parcial: solo los archivos pedidos de esa version. git escribe avisos por
    # stderr y en PowerShell 5.1 eso cuenta como error: se mira solo el codigo de salida.
    $ErrorActionPreference = 'Continue'
    git -c advice.detachedHead=false clone --quiet --depth 1 --branch $tag --filter=blob:none --no-checkout $url $dir
    if ($LASTEXITCODE -ne 0) { throw "No se pudo descargar $url ($tag)" }
    git -C $dir sparse-checkout init --no-cone
    git -C $dir sparse-checkout set --no-cone @paths
    git -C $dir -c advice.detachedHead=false checkout --quiet $tag 2>$null
    if ($LASTEXITCODE -ne 0) { throw "No se pudieron extraer los archivos de $url" }
}

function Copy-Need([string]$from, [string]$to) {
    if (-not (Test-Path $from)) { throw "Falta en el kit descargado: $from" }
    New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
    Copy-Item -Recurse -Force $from $to
}

try {
    # ---------------------------------------------------------------- NVIDIA DLSS
    $dlss = Join-Path $root 'dlss-sdk'
    if ($Force -or -not (Test-Path (Join-Path $dlss 'lib/nvngx_dlss.dll'))) {
        Write-Host 'Descargando NVIDIA DLSS SDK 310.9.16...'
        $src = Join-Path $tmp 'dlss'
        Get-Sparse 'https://github.com/NVIDIA/DLSS.git' 'v310.9.16' $src @(
            '/include/', '/lib/Windows_x86_64/rel/nvngx_dlss.dll', '/lib/Windows_x86_64/x64/nvsdk_ngx_s.lib', '/LICENSE.txt')
        if (Test-Path $dlss) { Remove-Item -Recurse -Force $dlss }
        Copy-Need (Join-Path $src 'include') (Join-Path $dlss 'include')
        Copy-Need (Join-Path $src 'lib/Windows_x86_64/rel/nvngx_dlss.dll') (Join-Path $dlss 'lib/nvngx_dlss.dll')
        Copy-Need (Join-Path $src 'lib/Windows_x86_64/x64/nvsdk_ngx_s.lib') (Join-Path $dlss 'lib/nvsdk_ngx_s.lib')
        Copy-Need (Join-Path $src 'LICENSE.txt') (Join-Path $dlss 'LICENSE.txt')
    } else { Write-Host 'NVIDIA DLSS SDK: ya esta' }

    # ---------------------------------------------------------------- AMD FidelityFX (FSR 3)
    $ffx = Join-Path $root 'fidelityfx-sdk'
    if ($Force -or -not (Test-Path (Join-Path $ffx 'lib/amd_fidelityfx_framegeneration_dx12.dll')) -or
        -not (Test-Path (Join-Path $ffx 'license.md'))) {
        Write-Host 'Descargando AMD FidelityFX SDK 2.4.0...'
        $src = Join-Path $tmp 'ffx'
        $kit = 'Kits/FidelityFX'
        Get-Sparse 'https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK.git' 'v2.4.0' $src @(
            "/$kit/api/include/", "/$kit/framegeneration/include/",
            "/$kit/signedbin/amd_fidelityfx_loader_dx12.dll", "/$kit/signedbin/amd_fidelityfx_loader_dx12.lib",
            "/$kit/signedbin/amd_fidelityfx_framegeneration_dx12.dll", '/docs/license.md', '/3rdpartynotice.md')
        if (Test-Path $ffx) { Remove-Item -Recurse -Force $ffx }
        Copy-Need (Join-Path $src "$kit/api/include") (Join-Path $ffx 'api/include')
        Copy-Need (Join-Path $src "$kit/framegeneration/include") (Join-Path $ffx 'framegeneration/include')
        foreach ($f in 'amd_fidelityfx_loader_dx12.dll', 'amd_fidelityfx_loader_dx12.lib', 'amd_fidelityfx_framegeneration_dx12.dll') {
            Copy-Need (Join-Path $src "$kit/signedbin/$f") (Join-Path $ffx "lib/$f")
        }
        Copy-Need (Join-Path $src 'docs/license.md') (Join-Path $ffx 'license.md')
        Copy-Need (Join-Path $src '3rdpartynotice.md') (Join-Path $ffx '3rdpartynotice.md')
    } else { Write-Host 'AMD FidelityFX SDK: ya esta' }
}
finally {
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue }
}
Write-Host 'Kits listos en native/third_party.'
