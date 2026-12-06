<div align="center">

<img src="ppp.ico" width="72" alt="Ponyta Media Player">

# Ponyta Media Player

**Reproductor de vídeo, música e imágenes para Windows, con miniaturas en la barra de tiempo, escenas, subtítulos, capturas a tamaño real y actualización automática.**

![Licencia: GPL v3](https://img.shields.io/badge/licencia-GPLv3-blue.svg)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/Qt-PySide6-41CD52?logo=qt&logoColor=white)
![Windows](https://img.shields.io/badge/plataforma-Windows-0078D6?logo=windows&logoColor=white)

**Español** · [English](README.en.md)

</div>

---

Ponyta Media Player es un reproductor hecho con Python y Qt (PySide6). Abre tus archivos o carpetas arrastrándolos a la ventana, organízalos en listas y marca escenas para volver a ellas cuando quieras.
Creado por **César Neftalí Ureña** — © 2026, software libre bajo GPL v3. Sello: Kimera Studio.

## Características

**Reproducción**
- Vídeo, audio e imágenes con el motor FFmpeg de Qt Multimedia (MP4, MKV, AVI, MOV, WebM, MP3, FLAC, WAV, OGG, Opus…). Probado hasta 4K.
- **Barra de tiempo con miniatura** al pasar el ratón y **arrastre en vivo**: la imagen se mueve mientras arrastras. Un clic salta justo a ese punto.
- **Continúa donde lo dejaste** en cada vídeo o canción.
- Modos **En orden / Repetir lista / Repetir uno / Aleatorio**.
- Velocidad de 0.25× a 2×.
- **Pantalla completa** limpia (F o doble clic) con controles translúcidos que aparecen al mover el ratón y se esconden solos, junto con el cursor.
- Música con **portada, título y artista** del archivo.
- Los vídeos grabados en vertical con el móvil se muestran en vertical.

**Organización** (panel lateral)
- **Lista** de reproducción reordenable arrastrando, con menú de clic derecho.
- **Favoritos** (botón de estrella o Ctrl+D).
- **Escenas**: marcadores que saltan al segundo exacto (Ctrl+B).
- **Biblioteca**: escanea carpetas completas.
- Menú de archivos recientes.

**Herramientas**
- Subtítulos **.srt** dibujados sobre el vídeo, con tildes y ñ correctas aunque el archivo venga en la codificación antigua de Windows. Se cargan solos si se llaman igual que el vídeo.
- **Captura de fotograma** a resolución real (Ctrl+S), en `Imágenes\Ponyta Media Player` o la carpeta que elijas.
- **Información del archivo** (Ctrl+I): resolución, códecs, duración, fotogramas por segundo.
- Tres temas: **Ponyta Fuego**, **Kimera Azul** y **OLED Absoluto**.
- **Actualización automática**: al abrirse comprueba si hay una versión nueva y, con un clic en «Actualizar ahora», la descarga, verifica, instala y vuelve a abrir el programa. Se puede desactivar en Configuración.

### Gaming Mode (nuevo en la 2.0)

Juega en el PC con tu consola (Nintendo Switch, PlayStation, Xbox…) conectada a una capturadora USB, sin el retraso raro de los programas de grabación.

- **Detección automática** de la capturadora y de los modos que de verdad entrega (algunas prometen 1080p a 60 y dan 30: Ponyta lo mide y te lo dice).
- **Generación de fotogramas** para pasar de 30 a 60 fps: **Galope Frame Generation**, creada para Ponyta y válida en cualquier gráfica, o **AMD FSR 3** (experimental). Se elige el motor con un clic.
- **Calidad de imagen**: **NVIDIA DLSS** y **RTX Video Super Resolution** en gráficas RTX, **AMD FSR** en cualquiera, píxel exacto para juegos retro, o sin reescalar.
- Color correcto (BT.601/709, rango limitado o completo), audio de la consola con muy poco retraso y pantalla completa.
- Panel opcional de **rendimiento y temperaturas** (gráfica, procesador y memoria), que solo mide mientras está abierto.
- Si la gráfica no llega (por ejemplo, un portátil con batería), Galope pasa solo a un modo más ligero.


### Atajos de teclado

| Tecla | Acción |
|---|---|
| `Espacio` | Reproducir / pausar |
| `F` / `F11` / doble clic | Pantalla completa (`Esc` para salir) |
| `←` `→` | Retroceder / avanzar 5 s (`Shift` = 30 s) |
| `↑` `↓` | Subir / bajar volumen |
| `M` | Silenciar |
| `C` | Mostrar / ocultar subtítulos |
| `Re Pág` / `Av Pág` | Anterior / siguiente |
| `Ctrl+R` | Cambiar modo de reproducción |
| `Ctrl+O` | Abrir archivos (`Ctrl+Shift+O`: carpeta) |
| `Ctrl+S` | Capturar fotograma |
| `Ctrl+B` | Marcar escena |
| `Ctrl+D` | Añadir / quitar de favoritos |
| `Ctrl+I` | Información del archivo |

## Descargar (Windows 10/11, 64 bits)

En [**Releases**](../../releases) hay dos opciones:

- **Instalador**: `Ponyta_Media_Player_vX.Y_Installer.exe`. Crea los accesos directos, registra Ponyta para tus vídeos, música e imágenes y permite la actualización automática. Si tienes la v1.0 instalada, la sustituye (tus listas y ajustes se conservan). Para que abra todo por defecto: *Herramientas → Usar Ponyta como reproductor predeterminado* y, en Windows, **Establecer como predeterminado**.
- **Portable**: `Ponyta_Media_Player_vX.Y_Portable.zip`. Descomprímelo y abre `Ponyta Media Player.exe`, sin instalar nada. Avisa de las versiones nuevas, pero se actualiza descargando el zip a mano.

Tus listas, favoritos, escenas e historial se guardan en `%LOCALAPPDATA%\QuimeraStudio\PonytaMediaPlayer` (la carpeta conserva el nombre de la v1.0 para no perder nada).

## Ejecutar desde el código

```powershell
git clone https://github.com/sIthSixx/Ponyta-Media-Player.git
cd Ponyta-Media-Player
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python ponyta_media_player.py
```

El código está repartido en `ponyta_media_player.py` (la aplicación), `ponyta_icons.py` (iconos vectoriales que siguen el color del tema), `ponyta_updater.py` (búsqueda y descarga de actualizaciones desde GitHub Releases), `ponyta_defaults.py` (reproductor predeterminado en Windows), `ponyta_gaming.py` y `ponyta_gaming_ui.py` (Gaming Mode) y `native/` (motor del Gaming Mode en C++ y Direct3D 11).

## Compilar

```powershell
pip install pyinstaller
.\build.ps1
```

Hace falta **Visual Studio 2022** (o Build Tools) con C++, **CMake** y **git**. `build.ps1` descarga solo los kits oficiales de NVIDIA (DLSS) y AMD (FSR 3) con `native/fetch_sdks.ps1`: no van en el repositorio por sus licencias. Con `.\build.ps1 -NoSdks` se compila sin ellos.

El resultado queda en `dist\Ponyta Media Player\`, con la versión y los datos de Kimera Studio en las propiedades del `.exe`. Para el instalador, con [Inno Setup 6](https://jrsoftware.org/isinfo.php): `iscc /DAppVersion=1.1 installer.iss`.

### Publicar una versión nueva

1. Cambia `APP_VERSION` en `ponyta_media_player.py` (por ejemplo a `"1.2"`).
2. Sube la etiqueta con ese mismo número:

```powershell
git tag v1.2
git push origin v1.2
```

GitHub Actions compila el programa, comprueba que el `.exe` arranca y reproduce, crea el instalador y el zip portable y los publica en Releases. Desde ese momento, quien tenga Ponyta instalado verá el aviso «Ponyta 1.2 ya está disponible».

Desde **Actions → Compilar y publicar → Run workflow** se puede compilar de prueba: los archivos quedan como artefacto descargable 3 días, sin publicar nada.

## Historial de versiones

| Versión | Hitos |
|---|---|
| Alpha 0.1 | Primer prototipo (entonces llamado *Bonita Probit*). |
| Alpha 0.2 – 0.3 | Nace *Ponyta Provit*: reproductor multimedia avanzado. |
| Alpha 0.4 | Media Suite: panel lateral, biblioteca y más herramientas. |
| 1.0 Stable | Pantalla completa limpia, persistencia y logs robustos, favoritos, recientes, modos Repetir / Aleatorio. |
| 1.1 | Interfaz renovada con iconos vectoriales y tres temas; miniatura y arrastre en vivo en la barra de tiempo; capturas a tamaño real; «continuar donde lo dejé» y escenas corregidos; subtítulos sobre el vídeo con tildes; portadas de música; actualización automática; icono en alta resolución. |
| 2.0 | **Gaming Mode**: juega con tu consola y una capturadora con muy poco retraso. Galope Frame Generation y AMD FSR 3 (de 30 a 60 fps), NVIDIA DLSS, RTX Video Super Resolution y AMD FSR, modos de captura reales y panel opcional de rendimiento y temperaturas. |
| 1.1.1 | Ponyta se registra en Windows para sus 33 formatos («Abrir con» y Aplicaciones predeterminadas) y añade la opción *Herramientas → Usar Ponyta como reproductor predeterminado*. Lo que abría una versión anterior de Ponyta pasa sola a la nueva; si tus archivos se abren con otro programa, lo pregunta una vez. Los archivos abiertos con doble clic van a la ventana que ya está abierta. |

Cada versión del código tiene su etiqueta (`v0.1-alpha` … `v0.4-alpha`, `v1.0-stl`, `v1.0-source`): en GitHub, abre el selector de rama → pestaña **Tags**. Las compilaciones están en [Releases](../../releases).

## Colaborar

Los *issues* y *pull requests* son bienvenidos, en español o en inglés. Si reportas un error, adjunta el log `ponyta.log` de `%LOCALAPPDATA%\QuimeraStudio\PonytaMediaPlayer` (revísalo antes: incluye los nombres de los archivos que abriste).

## Créditos

- [Qt for Python (PySide6)](https://doc.qt.io/qtforpython/): interfaz y motor multimedia (LGPL v3).
- [NVIDIA DLSS](https://github.com/NVIDIA/DLSS) (NVIDIA DLSS SDK): reescalado «NVIDIA DLSS» del Gaming Mode. NVIDIA, GeForce RTX y NVIDIA DLSS son marcas de NVIDIA Corporation.
- [AMD FidelityFX Super Resolution 3 y 1](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK) (AMD FidelityFX SDK): generación de fotogramas «AMD FSR 3» y reescalado «AMD FSR». AMD, FidelityFX y FSR son marcas de Advanced Micro Devices, Inc.

Ponyta no está afiliado a NVIDIA ni a AMD. Los avisos completos están en [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) y, en el programa instalado, en la carpeta `licenses`.

## Licencia

Distribuido bajo la **GNU General Public License v3.0**. Puedes usarlo, estudiarlo, modificarlo y redistribuirlo, siempre que las versiones derivadas mantengan la misma licencia y su código abierto. Consulta [`LICENSE`](LICENSE).

Como permiso adicional (sección 7 de la GPL v3), Ponyta puede combinarse con el NVIDIA DLSS SDK y el AMD FidelityFX SDK, que mantienen sus propias licencias: detalles en [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Autor

**César Neftalí Ureña** · Kimera Studio · [@sIthSixx](https://github.com/sIthSixx)

Copyright © 2026 César Neftalí Ureña.
