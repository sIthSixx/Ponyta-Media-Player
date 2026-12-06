# Compila Ponyta Media Player con PyInstaller (Windows, PowerShell).
# Ejecutar desde la carpeta del repositorio, con el entorno virtual activado:
#   .\.venv\Scripts\Activate.ps1
#   pip install pyinstaller
#   .\build.ps1

$ErrorActionPreference = 'Stop'

pyinstaller --clean --noconfirm --onedir --windowed `
    --name "Ponyta Media Player" `
    --icon "ppp.ico" `
    --add-data "ppp.ico;." `
    ponyta_media_player.py

Write-Host "`nListo: dist\Ponyta Media Player\ (distribuye la carpeta completa)."
