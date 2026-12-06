<div align="center">

<img src="ppp.ico" width="72" alt="Ponyta Media Player">

# Ponyta Media Player

**Reproductor multimedia de escritorio para video y audio, con playlist, marcadores de escena, subtítulos y captura de fotogramas.**

![Licencia: GPL v3](https://img.shields.io/badge/licencia-GPLv3-blue.svg)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/Qt-PySide6-41CD52?logo=qt&logoColor=white)
![Windows](https://img.shields.io/badge/plataforma-Windows-0078D6?logo=windows&logoColor=white)

**Español** · [English](README.en.md)

</div>

---

Ponyta Media Player (dentro del programa: *Ponyta Provit*) es un reproductor ligero hecho con Python y Qt (PySide6). Abre tus archivos arrastrándolos a la ventana, organízalos en una playlist y marca escenas para volver a ellas cuando quieras.
Creado por **César Neftalí Ureña** — © 2026, software libre bajo GPL v3. Sello: Kimera Studio.

## Características

**Reproducción**
- Video y audio con los códecs que ofrece Qt Multimedia en Windows.
- Arrastrar y soltar archivos en la ventana.
- Velocidad de reproducción ajustable.
- Modos **Normal / Repetir / Aleatorio**.
- **Pantalla completa** limpia (F11 o F) con controles flotantes que aparecen al pasar el ratón.
- Recuerda por dónde ibas en cada archivo.

**Organización** (panel lateral con pestañas)
- 📑 **Playlist**
- 📌 **Favoritos**
- ⭐ **Escenas**: marcadores de momentos concretos (Ctrl+B).
- 🎬 **Biblioteca**
- Menú de archivos recientes.

**Herramientas**
- Subtítulos **.srt**.
- **Captura de fotograma** a imagen (Ctrl+S), en la carpeta que elijas.
- Ventana de **información multimedia** (Ctrl+I).
- Temas **Oscuro Industrial (Quimera)** y **OLED Absoluto**.

### Atajos de teclado

| Tecla | Acción |
|---|---|
| `Espacio` | Reproducir / pausar |
| `F` / `F11` | Pantalla completa |
| `M` | Silenciar |
| `←` `→` | Retroceder / avanzar |
| `↑` `↓` | Subir / bajar volumen |
| `Ctrl+O` | Abrir archivo |
| `Ctrl+S` | Capturar fotograma |
| `Ctrl+B` | Añadir marcador de escena |
| `Ctrl+I` | Información multimedia |

## Descargar (Windows)

En [**Releases**](../../releases) hay dos opciones:

- **Instalador**: `Ponyta_Media_Player_vX.Y_Installer.exe`. Lo ejecutas y crea el acceso directo.
- **Portable**: `Ponyta_Media_Player_vX.Y_Portable.zip`. Descomprímelo y abre el `.exe` de la carpeta (`Ponyta Media Player.exe`; en la v1.0 se llama `PPMP v1.exe`), sin instalar nada.

Tus listas, favoritos, marcadores e historial se guardan en `%LOCALAPPDATA%\QuimeraStudio\PonytaMediaPlayer`.

## Ejecutar desde el código

```powershell
git clone https://github.com/sIthSixx/Ponyta-Media-Player.git
cd Ponyta-Media-Player
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python ponyta_media_player.py
```

## Compilar

```powershell
pip install pyinstaller
.\build.ps1
```

El resultado queda en `dist\Ponyta Media Player\`. Para el instalador, con [Inno Setup 6](https://jrsoftware.org/isinfo.php): `iscc /DAppVersion=1.1 installer.iss`.

### Compilación automática en GitHub

Al subir una etiqueta de versión, GitHub Actions compila el programa, crea el instalador y el zip portable y los publica en Releases:

```powershell
git tag v1.1
git push origin v1.1
```

Desde **Actions → Compilar y publicar → Run workflow** se puede compilar de prueba: los archivos quedan como artefacto descargable 3 días, sin publicar nada.

## Historial de versiones

| Versión | Hitos |
|---|---|
| Alpha 0.1 | Primer prototipo (entonces llamado *Bonita Probit*). |
| Alpha 0.2 – 0.3 | Nace *Ponyta Provit*: reproductor multimedia avanzado. |
| Alpha 0.4 | Media Suite: panel lateral, biblioteca y más herramientas. |
| 1.0 Stable | Pantalla completa limpia, persistencia y logs robustos, favoritos, recientes, modos Repetir / Aleatorio. |

Cada versión del código tiene su etiqueta (`v0.1-alpha` … `v0.4-alpha`, `v1.0-stl`, `v1.0-source`): en GitHub, abre el selector de rama → pestaña **Tags**. Las compilaciones están en [Releases](../../releases).

## Colaborar

Los *issues* y *pull requests* son bienvenidos, en español o en inglés. Si reportas un error, adjunta el log `ponyta.log` de `%LOCALAPPDATA%\QuimeraStudio\PonytaMediaPlayer` (revísalo antes: incluye los nombres de los archivos que abriste).

## Créditos

- [Qt for Python (PySide6)](https://doc.qt.io/qtforpython/): interfaz y motor multimedia (LGPL v3).

## Licencia

Distribuido bajo la **GNU General Public License v3.0**. Puedes usarlo, estudiarlo, modificarlo y redistribuirlo, siempre que las versiones derivadas mantengan la misma licencia y su código abierto. Consulta [`LICENSE`](LICENSE).

## Autor

**César Neftalí Ureña** · Kimera Studio · [@sIthSixx](https://github.com/sIthSixx)

Copyright © 2026 César Neftalí Ureña.
