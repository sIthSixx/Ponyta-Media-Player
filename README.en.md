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

The code is split into four files: `ponyta_media_player.py` (the app), `ponyta_icons.py` (vector icons that follow the theme colour), `ponyta_updater.py` (checks and downloads updates from GitHub Releases) and `ponyta_defaults.py` (default player on Windows).

## Build

```powershell
pip install pyinstaller
.\build.ps1
```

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
| 1.1.1 | Ponyta registers itself with Windows for its 33 formats («Open with» and Default apps) and adds *Herramientas → Usar Ponyta como reproductor predeterminado*. Files that an older Ponyta used to open move to the new one by themselves; if they open with another program, it asks once. Files opened by double-click go to the window that is already open. |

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
