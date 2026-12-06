# Compila Ponyta Media Player con PyInstaller (Windows, PowerShell).
# Ejecutar desde la carpeta del repositorio, con el entorno virtual activado:
#   .\.venv\Scripts\Activate.ps1
#   pip install -r requirements.txt pyinstaller
#   .\build.ps1
# La version sale de APP_VERSION en ponyta_media_player.py (o de -Version).
param([string]$Version = '')

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

if (-not $Version) {
    $m = Select-String -Path 'ponyta_media_player.py' -Pattern '^APP_VERSION = "(.+)"'
    if (-not $m) { throw 'No encontre APP_VERSION en ponyta_media_player.py' }
    $Version = $m.Matches[0].Groups[1].Value
}
$nums = @($Version -split '[^0-9]+' | Where-Object { $_ -ne '' } | Select-Object -First 4)
while ($nums.Count -lt 4) { $nums += '0' }
$tuple = $nums -join ', '

# Datos que Windows muestra en Propiedades > Detalles del .exe
$versionInfo = @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($tuple), prodvers=($tuple), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('0C0A04B0', [
      StringStruct('CompanyName', 'Kimera Studio'),
      StringStruct('FileDescription', 'Ponyta Media Player'),
      StringStruct('FileVersion', '$Version'),
      StringStruct('InternalName', 'Ponyta Media Player'),
      StringStruct('LegalCopyright', 'Copyright (C) 2026 Cesar Neftali Urena - GPL-3.0'),
      StringStruct('OriginalFilename', 'Ponyta Media Player.exe'),
      StringStruct('ProductName', 'Ponyta Media Player'),
      StringStruct('ProductVersion', '$Version')])]),
    VarFileInfo([VarStruct('Translation', [0x0C0A, 1200])])
  ]
)
"@
[IO.File]::WriteAllText((Join-Path $PSScriptRoot 'version_info.txt'), $versionInfo, (New-Object Text.UTF8Encoding($false)))

# PyInstaller y CMake escriben su registro por stderr: en PowerShell 5.1 con 'Stop' eso
# cortaria el script aunque todo vaya bien. El resultado se comprueba con $LASTEXITCODE.
$ErrorActionPreference = 'Continue'

# Motor nativo del Gaming Mode (C++): necesita Visual Studio (o Build Tools) con C++ y CMake
cmake -S native -B native/build -A x64
if ($LASTEXITCODE -ne 0) { throw "CMake no pudo configurar el motor nativo (codigo $LASTEXITCODE)" }
cmake --build native/build --config Release
if ($LASTEXITCODE -ne 0) { throw "No se pudo compilar el motor nativo (codigo $LASTEXITCODE)" }
$dll = 'native/build/Release/ponyta_gaming.dll'
if (-not (Test-Path $dll)) { throw "Falta $dll" }
# DLSS (opcional): solo si el motor se compilo con el kit de NVIDIA; va junto a ponyta_gaming.dll
$dlss = 'native/build/Release/nvngx_dlss.dll'
$extra = @()
if (Test-Path $dlss) { $extra = @('--add-binary', "$dlss;.") } else { Write-Host 'Sin DLSS: no se encontro nvngx_dlss.dll' }
# AMD FSR 3 (opcional, experimental): su cargador y la DLL de generacion, tambien junto al motor
foreach ($f in 'amd_fidelityfx_loader_dx12.dll', 'amd_fidelityfx_framegeneration_dx12.dll') {
    $path = "native/build/Release/$f"
    if (Test-Path $path) { $extra += @('--add-binary', "$path;.") }
}

pyinstaller --clean --noconfirm --onedir --windowed `
    --name "Ponyta Media Player" `
    --icon "ppp.ico" `
    --add-data "ppp.ico;." `
    --add-binary "$dll;." `
    @extra `
    --version-file "version_info.txt" `
    ponyta_media_player.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller fallo (codigo $LASTEXITCODE)" }

Write-Host "`nListo: dist\Ponyta Media Player\ (version $Version; distribuye la carpeta completa)."
