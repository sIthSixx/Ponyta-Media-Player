<div align="center">

<img src="ppp.ico" width="72" alt="Ponyta Media Player">

# Ponyta Media Player

**Desktop media player for video and audio, with playlists, scene bookmarks, subtitles and frame capture.**

![License: GPL v3](https://img.shields.io/badge/license-GPLv3-blue.svg)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/Qt-PySide6-41CD52?logo=qt&logoColor=white)
![Windows](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)

[Español](README.md) · **English**

</div>

---

Ponyta Media Player (called *Ponyta Provit* inside the app) is a lightweight player built with Python and Qt (PySide6). Drag your files onto the window, organise them in a playlist and bookmark scenes to jump back to them any time.
Created by **César Neftalí Ureña** — © 2026, free software under GPL v3. Label: Kimera Studio.

> The interface is in Spanish.

## Features

**Playback**
- Video and audio with the codecs Qt Multimedia provides on Windows.
- Drag and drop files onto the window.
- Adjustable playback speed.
- **Normal / Repeat / Shuffle** modes.
- Clean **fullscreen** (F11 or F) with floating controls that appear on hover.
- Remembers where you left off in each file.

**Organisation** (tabbed side panel)
- 📑 **Playlist**
- 📌 **Favourites**
- ⭐ **Scenes**: bookmarks for specific moments (Ctrl+B).
- 🎬 **Library**
- Recent files menu.

**Tools**
- **.srt** subtitles.
- **Frame capture** to an image (Ctrl+S), in the folder you choose.
- **Media information** window (Ctrl+I).
- Themes **Oscuro Industrial (Quimera)** (dark industrial) and **OLED Absoluto** (pure black).

### Keyboard shortcuts

| Key | Action |
|---|---|
| `Space` | Play / pause |
| `F` / `F11` | Fullscreen |
| `M` | Mute |
| `←` `→` | Seek back / forward |
| `↑` `↓` | Volume up / down |
| `Ctrl+O` | Open file |
| `Ctrl+S` | Capture frame |
| `Ctrl+B` | Add scene bookmark |
| `Ctrl+I` | Media information |

## Download (Windows)

[**Releases**](../../releases) offers two options:

- **Installer**: `Ponyta_Media_Player_vX.Y_Installer.exe`. Run it and it creates the shortcut.
- **Portable**: `Ponyta_Media_Player_vX.Y_Portable.zip`. Extract it and open the folder's `.exe` (`Ponyta Media Player.exe`; in v1.0 it is called `PPMP v1.exe`), nothing to install.

Your playlists, favourites, bookmarks and history are saved in `%LOCALAPPDATA%\QuimeraStudio\PonytaMediaPlayer`.

## Run from source

```powershell
git clone https://github.com/sIthSixx/Ponyta-Media-Player.git
cd Ponyta-Media-Player
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python ponyta_media_player.py
```

## Build

```powershell
pip install pyinstaller
.\build.ps1
```

The result is in `dist\Ponyta Media Player\`. For the installer, with [Inno Setup 6](https://jrsoftware.org/isinfo.php): `iscc /DAppVersion=1.1 installer.iss`.

### Automatic build on GitHub

Pushing a version tag makes GitHub Actions build the app, create the installer and the portable zip, and publish them to Releases:

```powershell
git tag v1.1
git push origin v1.1
```

**Actions → Compilar y publicar → Run workflow** runs a test build: the files are kept as a downloadable artifact for 3 days, nothing is published.

## Version history

| Version | Highlights |
|---|---|
| Alpha 0.1 | First prototype (then called *Bonita Probit*). |
| Alpha 0.2 – 0.3 | *Ponyta Provit* is born: advanced media player. |
| Alpha 0.4 | Media Suite: side panel, library and more tools. |
| 1.0 Stable | Clean fullscreen, robust persistence and logs, favourites, recents, Repeat / Shuffle modes. |

Each source version has its own tag (`v0.1-alpha` … `v0.4-alpha`, `v1.0-stl`, `v1.0-source`): on GitHub, open the branch selector → **Tags** tab. Builds are in [Releases](../../releases).

## Contributing

Issues and pull requests are welcome, in English or Spanish. When reporting a bug, attach `ponyta.log` from `%LOCALAPPDATA%\QuimeraStudio\PonytaMediaPlayer` (check it first: it lists the names of the files you opened).

## Credits

- [Qt for Python (PySide6)](https://doc.qt.io/qtforpython/): interface and media engine (LGPL v3).

## License

Released under the **GNU General Public License v3.0**. You may use, study, modify and redistribute it, as long as derivative works keep the same license and their source code open. See [`LICENSE`](LICENSE).

## Author

**César Neftalí Ureña** · Kimera Studio · [@sIthSixx](https://github.com/sIthSixx)

Copyright © 2026 César Neftalí Ureña.
