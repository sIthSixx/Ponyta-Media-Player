<div align="center">

<img src="ppp.ico" width="72" alt="Ponyta Media Player">

# Ponyta Media Player

**Video, music and image player for Windows, with timeline thumbnails, scene bookmarks, subtitles, full-resolution frame capture and automatic updates.**

![License: GPL v3](https://img.shields.io/badge/license-GPLv3-blue.svg)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/Qt-PySide6-41CD52?logo=qt&logoColor=white)
![Windows](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)

[Español](README.md) · **English**

</div>

---

Ponyta Media Player is a player built with Python and Qt (PySide6). Drag files or whole folders onto the window, organise them in lists and bookmark scenes to jump back to them any time.
Created by **César Neftalí Ureña** — © 2026, free software under GPL v3. Label: Kimera Studio.

> The interface is in Spanish.

## Features

**Playback**
- Video, audio and images through Qt Multimedia's FFmpeg engine (MP4, MKV, AVI, MOV, WebM, MP3, FLAC, WAV, OGG, Opus…). Tested up to 4K.
- **Timeline with a thumbnail** on hover and **live scrubbing**: the picture follows while you drag. One click jumps straight to that point.
- **Resumes where you left off** in every video or song.
- **In order / Repeat list / Repeat one / Shuffle** modes.
- Speed from 0.25× to 2×.
- Clean **fullscreen** (F or double-click) with translucent controls that appear when you move the mouse and hide by themselves, cursor included.
- Music shows the file's **cover art, title and artist**.
- Videos shot vertically on a phone are shown upright.

**Organisation** (side panel)
- Playlist you can **reorder by dragging**, with a right-click menu.
- **Favourites** (star button or Ctrl+D).
- **Scenes**: bookmarks that jump to the exact second (Ctrl+B).
- **Library**: scans whole folders.
- Recent files menu.

**Tools**
- **.srt** subtitles drawn on top of the video, with accents and ñ shown correctly even in old Windows encodings. They load automatically when named like the video.
- Full-resolution **frame capture** (Ctrl+S), into `Pictures\Ponyta Media Player` or the folder you choose.
- **File information** (Ctrl+I): resolution, codecs, duration, frame rate.
- Three themes: **Ponyta Fuego** (fire), **Kimera Azul** (blue) and **OLED Absoluto** (pure black).
- **Automatic updates**: on start it checks for a new version and, with one click on «Actualizar ahora», downloads it, verifies it, installs it and reopens the app. Can be turned off in Settings.

### Gaming Mode (new in 2.0)

Play on your PC with your console (Nintendo Switch, PlayStation, Xbox…) plugged into a USB capture card, without the odd delay of recording software.

- **Automatic detection** of the capture card and of the modes it really delivers (some promise 1080p60 and give 30: Ponyta measures it and tells you).
- **Frame generation** from 30 to 60 fps: **Galope Frame Generation**, made for Ponyta and working on any GPU, or **AMD FSR 3** (experimental). Switch engines with one click.
- **Image quality**: **NVIDIA DLSS** and **RTX Video Super Resolution** on RTX GPUs, **AMD FSR** on any GPU, pixel-exact for retro games, or no scaling.
- Accurate colour (BT.601/709, limited or full range), low-latency console audio and fullscreen.
- Optional **performance and temperature** panel (GPU, CPU and memory) that only measures while it is open.
- If the GPU can't keep up (for example a laptop on battery), Galope switches to a lighter mode on its own.


### Keyboard shortcuts

| Key | Action |
|---|---|
| `Space` | Play / pause |
| `F` / `F11` / double-click | Fullscreen (`Esc` to leave) |
| `←` `→` | Seek 5 s (`Shift` = 30 s) |
| `↑` `↓` | Volume up / down |
| `M` | Mute |
| `C` | Show / hide subtitles |
| `PgUp` / `PgDn` | Previous / next |
| `Ctrl+R` | Change playback mode |
| `Ctrl+O` | Open files (`Ctrl+Shift+O`: folder) |
| `Ctrl+S` | Capture frame |
| `Ctrl+B` | Bookmark scene |
| `Ctrl+D` | Add / remove favourite |
| `Ctrl+I` | File information |

## Download (Windows 10/11, 64-bit)

[**Releases**](../../releases) offers two options:

- **Installer**: `Ponyta_Media_Player_vX.Y_Installer.exe`. Creates the shortcuts, registers Ponyta for your videos, music and images, and enables automatic updates. If v1.0 is installed, it replaces it (your lists and settings are kept). To open everything by default: *Herramientas → Usar Ponyta como reproductor predeterminado*, then **Set default** in Windows.
- **Portable**: `Ponyta_Media_Player_vX.Y_Portable.zip`. Extract it and open `Ponyta Media Player.exe`, nothing to install. It tells you about new versions, but you update it by downloading the zip yourself.

Your playlists, favourites, scenes and history are saved in `%LOCALAPPDATA%\QuimeraStudio\PonytaMediaPlayer` (the folder keeps its v1.0 name so nothing is lost).

## Run from source

```powershell
git clone https://github.com/sIthSixx/Ponyta-Media-Player.git
cd Ponyta-Media-Player
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python ponyta_media_player.py
```

The code is split into `ponyta_media_player.py` (the app), `ponyta_icons.py` (vector icons that follow the theme colour), `ponyta_updater.py` (checks and downloads updates from GitHub Releases), `ponyta_defaults.py` (default player on Windows), `ponyta_gaming.py` and `ponyta_gaming_ui.py` (Gaming Mode) and `native/` (the Gaming Mode engine in C++ and Direct3D 11).

## Build

```powershell
pip install pyinstaller
.\build.ps1
```

You need **Visual Studio 2022** (or Build Tools) with C++, **CMake** and **git**. `build.ps1` downloads the official NVIDIA (DLSS) and AMD (FSR 3) SDKs by itself with `native/fetch_sdks.ps1`: they are not in the repository because of their licenses. `.\build.ps1 -NoSdks` builds without them.

The result is in `dist\Ponyta Media Player\`, with the version and Kimera Studio details in the `.exe` properties. For the installer, with [Inno Setup 6](https://jrsoftware.org/isinfo.php): `iscc /DAppVersion=1.1 installer.iss`.

### Publishing a new version

1. Change `APP_VERSION` in `ponyta_media_player.py` (for example to `"1.2"`).
2. Push a tag with the same number:

```powershell
git tag v1.2
git push origin v1.2
```

GitHub Actions builds the app, checks that the `.exe` starts and plays media, creates the installer and the portable zip, and publishes them to Releases. From then on, anyone with Ponyta installed sees the «Ponyta 1.2 ya está disponible» notice.

**Actions → Compilar y publicar → Run workflow** runs a test build: the files are kept as a downloadable artifact for 3 days, nothing is published.

## Version history

| Version | Highlights |
|---|---|
| Alpha 0.1 | First prototype (then called *Bonita Probit*). |
| Alpha 0.2 – 0.3 | *Ponyta Provit* is born: advanced media player. |
| Alpha 0.4 | Media Suite: side panel, library and more tools. |
| 1.0 Stable | Clean fullscreen, robust persistence and logs, favourites, recents, Repeat / Shuffle modes. |
| 1.1 | Redesigned interface with vector icons and three themes; timeline thumbnails and live scrubbing; full-resolution captures; fixed resume and scene bookmarks; subtitles drawn on the video with accents; music cover art; automatic updates; high-resolution icon. |
| 2.0 | **Gaming Mode**: play with your console and a capture card with very low delay. Galope Frame Generation and AMD FSR 3 (30 to 60 fps), NVIDIA DLSS, RTX Video Super Resolution and AMD FSR, real capture modes and an optional performance and temperature panel. |
| 1.1.1 | Ponyta registers itself with Windows for its 33 formats («Open with» and Default apps) and adds *Herramientas → Usar Ponyta como reproductor predeterminado*. Files that an older Ponyta used to open move to the new one by themselves; if they open with another program, it asks once. Files opened by double-click go to the window that is already open. |

Each source version has its own tag (`v0.1-alpha` … `v0.4-alpha`, `v1.0-stl`, `v1.0-source`): on GitHub, open the branch selector → **Tags** tab. Builds are in [Releases](../../releases).

## Contributing

Issues and pull requests are welcome, in English or Spanish. When reporting a bug, attach `ponyta.log` from `%LOCALAPPDATA%\QuimeraStudio\PonytaMediaPlayer` (check it first: it lists the names of the files you opened).

## Credits

- [Qt for Python (PySide6)](https://doc.qt.io/qtforpython/): interface and media engine (LGPL v3).
- [NVIDIA DLSS](https://github.com/NVIDIA/DLSS) (NVIDIA DLSS SDK): the Gaming Mode «NVIDIA DLSS» upscaler. NVIDIA, GeForce RTX and NVIDIA DLSS are trademarks of NVIDIA Corporation.
- [AMD FidelityFX Super Resolution 3 and 1](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK) (AMD FidelityFX SDK): «AMD FSR 3» frame generation and «AMD FSR» upscaling. AMD, FidelityFX and FSR are trademarks of Advanced Micro Devices, Inc.

Ponyta is not affiliated with NVIDIA or AMD. Full notices are in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) and, in the installed app, in the `licenses` folder.

## License

Released under the **GNU General Public License v3.0**. You may use, study, modify and redistribute it, as long as derivative works keep the same license and their source code open. See [`LICENSE`](LICENSE).

As an additional permission (GPL v3 section 7), Ponyta may be combined with the NVIDIA DLSS SDK and the AMD FidelityFX SDK, which keep their own licenses: see [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Author

**César Neftalí Ureña** · Kimera Studio · [@sIthSixx](https://github.com/sIthSixx)

Copyright © 2026 César Neftalí Ureña.
