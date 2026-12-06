# Ponyta Media Player
#
# Reproductor de video, musica e imagenes para Windows.
# Desarrollado por: Cesar Neftali Urena
# Kimera Studio - Licencia GPL-3.0
#
# Requisitos: pip install PySide6

import bisect
import codecs
import json
import logging
import logging.handlers
import os
import random
import re
import sys
import time
from string import Template

from PySide6.QtCore import (QByteArray, QEasingCurve, QEvent, QFileInfo, QItemSelectionModel, QObject, QPoint,
                            QPropertyAnimation, QRect, QSize, QStandardPaths, Qt, QTimer, QUrl, Signal)
from PySide6.QtGui import (QAction, QActionGroup, QColor, QCursor, QDesktopServices, QFont, QFontMetrics, QIcon,
                           QImage, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtMultimedia import QAudioOutput, QMediaFormat, QMediaMetaData, QMediaPlayer, QVideoSink
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFileDialog,
                               QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMenu, QProgressBar, QPushButton, QSizePolicy, QSlider, QSplitter,
                               QStackedWidget, QStyle, QStyleOptionSlider, QTabWidget, QToolButton, QVBoxLayout,
                               QWidget)

import ponyta_defaults as defaults
import ponyta_gaming_ui as gaming_ui
import ponyta_icons as icons
import ponyta_updater as updater

APP_NAME = "Ponyta Media Player"
APP_VERSION = "2.0"
APP_BRAND = "Kimera Studio"
APP_AUTHOR = "César Neftalí Ureña"
GITHUB_REPO = "sIthSixx/Ponyta-Media-Player"


def licenses_url():
    """Carpeta de licencias junto al programa instalado, o el aviso de terceros en GitHub."""
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
    folder = os.path.join(base, "licenses")
    if os.path.isdir(folder):
        return QUrl.fromLocalFile(folder).toString()
    return f"https://github.com/{GITHUB_REPO}/blob/main/THIRD_PARTY_NOTICES.md"
APP_USER_MODEL_ID = "KimeraStudio.PonytaMediaPlayer"

# ==============================================================================
# RUTAS, REGISTRO Y PERSISTENCIA
# ==============================================================================
# La carpeta conserva el nombre de la v1.0 para no perder la configuracion,
# las listas ni el historial de quien ya usaba el programa.
APP_DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                            "QuimeraStudio", "PonytaMediaPlayer")
os.makedirs(APP_DATA_DIR, exist_ok=True)

LOG_PATH = os.path.join(APP_DATA_DIR, "ponyta.log")
_log_handler = logging.handlers.RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
_log_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[_log_handler])

PLAYLIST_FILE = os.path.join(APP_DATA_DIR, "ponyta_playlist_v1.json")
HISTORY_FILE = os.path.join(APP_DATA_DIR, "ponyta_history_v1.json")
BOOKMARKS_FILE = os.path.join(APP_DATA_DIR, "ponyta_bookmarks_v1.json")
FAVORITES_FILE = os.path.join(APP_DATA_DIR, "ponyta_favorites_v1.json")
RECENTS_FILE = os.path.join(APP_DATA_DIR, "ponyta_recents_v1.json")
LIBRARY_FILE = os.path.join(APP_DATA_DIR, "ponyta_library_v1.json")
SETTINGS_FILE = os.path.join(APP_DATA_DIR, "settings.json")

VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".m4v", ".ts", ".m2ts", ".mts", ".webm", ".flv", ".wmv",
              ".mpg", ".mpeg", ".3gp", ".ogv"}
AUDIO_EXTS = {".mp3", ".wav", ".flac", ".aac", ".ogg", ".oga", ".opus", ".m4a", ".wma", ".aiff", ".aif"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".tif", ".tiff"}
MEDIA_EXTS = VIDEO_EXTS | AUDIO_EXTS | IMAGE_EXTS

MAX_HISTORY = 300
MAX_RECENTS = 12
RESUME_MIN_MS = 5000      # no se reanuda si apenas habia empezado
RESUME_TAIL_MS = 10000    # ni si faltaba muy poco para el final


def resource_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def media_kind(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in VIDEO_EXTS:
        return "video"
    if ext in AUDIO_EXTS:
        return "audio"
    if ext in IMAGE_EXTS:
        return "image"
    return None


def format_time(ms):
    total = max(0, int(ms or 0)) // 1000
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except Exception as e:
        logging.error(f"No se pudo leer {path}: {e}")
        return default


def write_json(path, data):
    """Escribe primero un temporal y lo renombra: si el PC se apaga a mitad, el archivo anterior sigue entero."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def default_capture_folder():
    pictures = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
    return os.path.join(pictures or os.path.expanduser("~"), "Ponyta Media Player")


# ==============================================================================
# SUBTITULOS SRT
# ==============================================================================
_SRT_TIME = re.compile(r"(\d+):(\d{1,2}):(\d{1,2})[,.](\d{1,3})\s*-->\s*(\d+):(\d{1,2}):(\d{1,2})[,.](\d{1,3})")
_SRT_TAGS = re.compile(r"<[^>]+>|\{\\[^}]*\}")


def _srt_ms(h, m, s, frac):
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(frac.ljust(3, "0")[:3])


def read_text_any_encoding(path):
    """Lee subtitulos en UTF-8, UTF-16 o en la codificacion antigua de Windows (tildes y ñ correctas)."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


class Subtitles:
    def __init__(self, cues=()):
        self.cues = sorted(cues)
        self.starts = [c[0] for c in self.cues]

    def __len__(self):
        return len(self.cues)

    def text_at(self, pos):
        i = bisect.bisect_right(self.starts, pos) - 1
        lines = []
        # Mira unas pocas lineas hacia atras por si hay subtitulos que se solapan
        for j in range(max(0, i - 3), i + 1):
            start, end, text = self.cues[j]
            if start <= pos <= end:
                lines.append(text)
        return "\n".join(lines)


def load_srt(path):
    try:
        content = read_text_any_encoding(path).replace("\r\n", "\n").replace("\r", "\n")
    except OSError as e:
        logging.error(f"No se pudo leer el subtitulo {path}: {e}")
        return Subtitles()
    cues = []
    for block in re.split(r"\n\s*\n", content):
        lines = block.strip("\n").split("\n")
        for k, line in enumerate(lines):
            m = _SRT_TIME.search(line)
            if m:
                text = "\n".join(_SRT_TAGS.sub("", t).strip() for t in lines[k + 1:]).strip()
                if text:
                    cues.append((_srt_ms(*m.groups()[:4]), _srt_ms(*m.groups()[4:]), text))
                break
    logging.info(f"Subtitulos cargados ({len(cues)} lineas): {path}")
    return Subtitles(cues)


def find_subtitle_for(path):
    base = os.path.splitext(path)[0]
    exact = base + ".srt"
    if os.path.exists(exact):
        return exact
    folder, stem = os.path.split(base)
    try:
        for name in sorted(os.listdir(folder or ".")):
            if name.lower().endswith(".srt") and name.startswith(stem + "."):
                return os.path.join(folder, name)
    except OSError:
        pass
    return None


# ==============================================================================
# TEMAS
# ==============================================================================
THEMES = {
    "Ponyta Fuego": dict(
        bg="#09090b", surface="#101013", surface2="#16161a", raised="#1d1d22", border="#24242b",
        border_hi="#33333c", text="#ececf1", muted="#8b8b97", dim="#5a5a65",
        accent="#ff4b2b", accent2="#ff8c3a", accent_text="#ffffff", video_bg="#000000"),
    "Kimera Azul": dict(
        bg="#0b0c10", surface="#101218", surface2="#161922", raised="#1d212c", border="#242936",
        border_hi="#323849", text="#e8ebf2", muted="#8a91a3", dim="#596074",
        accent="#1e8bff", accent2="#45c2ff", accent_text="#ffffff", video_bg="#000000"),
    "OLED Absoluto": dict(
        bg="#000000", surface="#000000", surface2="#070707", raised="#111111", border="#161616",
        border_hi="#262626", text="#f2f2f2", muted="#8c8c8c", dim="#555555",
        accent="#f2f2f2", accent2="#bdbdbd", accent_text="#000000", video_bg="#000000"),
}
DEFAULT_THEME = "Ponyta Fuego"
LEGACY_THEMES = {"Oscuro Industrial (Quimera)": DEFAULT_THEME}


def rgba(hex_color, alpha):
    c = QColor(hex_color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha})"


STYLE_TEMPLATE = Template("""
QMainWindow, QDialog { background: $bg; }
QWidget { color: $text; font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif; font-size: 12px; }
QToolTip { background: $raised; color: $text; border: 1px solid $border_hi; padding: 5px 8px; border-radius: 6px; }

QMenuBar { background: $bg; color: $muted; padding: 3px 6px; border: none; }
QMenuBar::item { background: transparent; padding: 5px 10px; border-radius: 6px; }
QMenuBar::item:selected { background: $raised; color: $text; }
QMenu { background: $surface2; border: 1px solid $border_hi; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 7px 28px 7px 12px; border-radius: 6px; }
QMenu::item:selected { background: $accent; color: $accent_text; }
QMenu::item:disabled { color: $dim; }
QMenu::separator { height: 1px; background: $border; margin: 5px 8px; }
QMenu::icon { padding-left: 8px; }

#Header { background: $bg; border-bottom: 1px solid $border; }
#BrandName { font-size: 15px; font-weight: 700; letter-spacing: 3px; color: $text; }
#BrandSub { font-size: 10px; letter-spacing: 3px; color: $muted; }
#VersionPill { color: $accent; border: 1px solid $accent_soft; background: $accent_faint; border-radius: 9px;
               padding: 1px 8px; font-size: 10px; font-weight: 600; }

#Sidebar { background: $surface; }
#Sidebar[floating="true"] { background: $surface_glass; border-right: 1px solid $border_hi; }
#ControlBar { background: $surface; border-top: 1px solid $border; }
#ControlBar[floating="true"] { background: $surface_glass; border-top: 1px solid $border_hi; }
#Stage { background: $video_bg; }

QPushButton { background: $raised; color: $text; border: 1px solid $border_hi; border-radius: 8px; padding: 6px 12px; }
QPushButton:hover { border-color: $accent; }
QPushButton:pressed { background: $accent; color: $accent_text; }
QPushButton:disabled { color: $dim; border-color: $border; }
QPushButton#Primary { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $accent, stop:1 $accent2);
                      color: $accent_text; border: none; font-weight: 600; padding: 7px 16px; }
QPushButton#Primary:hover { background: $accent2; }
QPushButton#Ghost { background: transparent; border: 1px solid transparent; color: $muted; padding: 6px 8px; }
QPushButton#Ghost:hover { background: $raised; color: $text; }

QToolButton { background: transparent; border: none; border-radius: 8px; padding: 6px; color: $text; }
QToolButton:hover { background: $raised; }
QToolButton:pressed { background: $border_hi; }
QToolButton:checked { background: $accent_faint; }
QToolButton#PlayButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $accent, stop:1 $accent2);
                         border-radius: 23px; padding: 0; }
QToolButton#PlayButton:hover { background: $accent2; }
QToolButton#SpeedButton { color: $muted; font-weight: 600; padding: 6px 8px; }
QToolButton#SpeedButton:hover { color: $text; }
QToolButton#SpeedButton::menu-indicator { image: none; width: 0; }

QLabel#TimeLabel { color: $muted; font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: 12px; }
QLabel#NowTitle { font-size: 13px; font-weight: 600; color: $text; }
QLabel#NowSub { font-size: 11px; color: $muted; }
QLabel#SectionHint { color: $dim; font-size: 11px; }

QTabWidget::pane { border: none; }
QTabBar { qproperty-drawBase: 0; }
QTabBar::tab { background: transparent; color: $muted; padding: 9px 6px; margin: 0 1px; border: none;
               border-bottom: 2px solid transparent; }
QTabBar::tab:hover { color: $text; }
QTabBar::tab:selected { color: $text; border-bottom: 2px solid $accent; }

QListWidget { background: transparent; border: none; outline: 0; padding: 2px; }
QListWidget::item { padding: 7px 8px; border-radius: 7px; margin: 1px 0; color: $text; }
QListWidget::item:hover { background: $raised; }
QListWidget::item:selected { background: $accent_faint; color: $text; }

QSlider#Seek { min-height: 18px; }
QSlider#Seek::groove:horizontal { height: 4px; background: $border_hi; border-radius: 2px; }
QSlider#Seek:hover::groove:horizontal { height: 6px; border-radius: 3px; }
QSlider#Seek::sub-page:horizontal { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $accent, stop:1 $accent2);
                                    border-radius: 2px; }
QSlider#Seek::handle:horizontal { background: #ffffff; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }
QSlider#Seek:hover::handle:horizontal { width: 14px; height: 14px; margin: -4px 0; border-radius: 7px; }
QSlider#Volume::groove:horizontal { height: 4px; background: $border_hi; border-radius: 2px; }
QSlider#Volume::sub-page:horizontal { background: $text; border-radius: 2px; }
QSlider#Volume::handle:horizontal { background: #ffffff; width: 10px; height: 10px; margin: -3px 0; border-radius: 5px; }
QSlider::groove:horizontal { height: 4px; background: $border_hi; border-radius: 2px; }
QSlider::sub-page:horizontal { background: $accent; border-radius: 2px; }
QSlider::handle:horizontal { background: #ffffff; width: 12px; margin: -4px 0; border-radius: 6px; }

QScrollBar:vertical { background: transparent; width: 9px; margin: 2px; }
QScrollBar::handle:vertical { background: $border_hi; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: $dim; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }

QStatusBar { background: $bg; color: $dim; border-top: 1px solid $border; }
QStatusBar::item { border: none; }
QStatusBar QLabel { color: $dim; }

QLineEdit, QComboBox { background: $surface2; border: 1px solid $border_hi; border-radius: 7px; padding: 6px 8px; }
QLineEdit:focus, QComboBox:focus { border-color: $accent; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: $surface2; border: 1px solid $border_hi; selection-background-color: $accent;
                              selection-color: $accent_text; outline: 0; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid $border_hi; background: $surface2; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; }

#UpdateBanner { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $accent_faint, stop:1 $bg);
                border-bottom: 1px solid $border; }
#UpdateBanner QLabel { color: $text; }
QProgressBar { background: $surface2; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }
QProgressBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $accent, stop:1 $accent2);
                      border-radius: 3px; }

#PreviewPopup { background: $surface2; border: 1px solid $border_hi; border-radius: 9px; }
#PreviewTime { color: $text; font-weight: 600; font-family: 'Cascadia Mono', 'Consolas', monospace; }
QSplitter::handle { background: $border; }
QDialog QLabel#DialogTitle { font-size: 16px; font-weight: 700; }

#GamingBar { background: $bg; border-bottom: 1px solid $border; }
#GamingTitle { font-size: 12px; font-weight: 700; letter-spacing: 3px; color: $text; }
#GamingStatus { color: $muted; font-size: 12px; }
#GamingStage { background: $video_bg; }
#GamingMsgTitle { font-size: 18px; font-weight: 700; color: $text; margin-top: 8px; }
#GamingMsgText { font-size: 13px; color: $muted; margin: 4px 60px; }
#GamingPanel, #GamingPanelInner { background: $surface; }
#GamingPanel { border-left: 1px solid $border; }
#GamingSection { color: $accent; font-size: 10px; font-weight: 700; letter-spacing: 2px; margin-top: 4px; }
#GamingCard { background: $raised; border: 1px solid $border; border-radius: 12px; }
QLabel#GamingCardTitle { font-size: 13px; font-weight: 700; color: $text; }
QLabel#GamingOption { color: $text; }
#StatTile { background: $raised; border: 1px solid $border; border-radius: 12px; }
QLabel#StatBig { font-size: 22px; font-weight: 700; color: $text; }
QLabel#StatUnit { font-size: 10px; color: $muted; }
#OptionTile { background: $surface; border: 1px solid $border_hi; border-radius: 10px; }
#OptionTile:hover { border-color: $accent_soft; }
#OptionTile[selected="true"] { background: $accent_faint; border: 1px solid $accent; }
#OptionTile[locked="true"] { background: transparent; border: 1px dashed $border_hi; }
#OptionTile[locked="true"] QLabel { color: $dim; }
QPushButton#LinkButton { background: transparent; border: none; color: $muted; padding: 2px 0; text-decoration: underline; }
QPushButton#LinkButton:hover { color: $accent; }
QLabel#TileTitle { font-weight: 700; color: $text; }
QLabel#TileSub { font-size: 10px; color: $muted; }
QLabel#GamingWarn { color: $text; background: $accent_faint; border: 1px solid $accent_soft; border-radius: 8px;
                    padding: 7px 9px; font-size: 11px; }
#Segmented { background: $surface; border: 1px solid $border_hi; border-radius: 9px; }
QPushButton#SegButton { background: transparent; border: none; border-radius: 7px; padding: 6px 4px; color: $muted; }
QPushButton#SegButton:hover { color: $text; }
QPushButton#SegButton:checked { background: $accent; color: $accent_text; font-weight: 600; }
QToolButton#FoldHead { font-size: 13px; font-weight: 700; padding: 4px 0; text-align: left; }
QToolButton#FoldHead:hover, QToolButton#FoldHead:checked { background: transparent; color: $accent; }
QLabel#StatName { color: $muted; }
QLabel#StatValue { color: $text; font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: 11px; }
""")


def build_stylesheet(pal):
    values = dict(pal)
    values.update(
        surface_glass=rgba(pal["surface"], 228),
        accent_soft=rgba(pal["accent"], 110),
        accent_faint=rgba(pal["accent"], 40),
    )
    return STYLE_TEMPLATE.substitute(values)


# ==============================================================================
# LIENZO DE VIDEO
# ==============================================================================
class VideoCanvas(QWidget):
    """Dibuja el video, las imagenes, la portada de audio, los subtitulos y los avisos.

    Recibe los fotogramas por un QVideoSink, asi los subtitulos y los paneles de
    pantalla completa se pueden pintar encima y la captura guarda el fotograma real.
    """
    doubleClicked = Signal()
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Canvas")
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setMinimumSize(320, 180)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self._on_frame)
        self.mode = "idle"           # idle | video | audio | image
        self._frame = None
        self._image = QImage()
        self._still = QImage()
        self.cover = QImage()
        self.title = ""
        self.subtitle = ""
        self.sub_text = ""
        self.bottom_inset = 0
        self.pal = THEMES[DEFAULT_THEME]
        self.logo = QPixmap()
        self.frames_painted = 0
        self._toast = ""
        self._toast_error = False
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._clear_toast)

    # --- estado ---
    def set_mode(self, mode):
        self.mode = mode
        self._frame = None
        self._image = QImage()
        if mode != "image":
            self._still = QImage()
        if mode != "audio":
            self.cover = QImage()
        self.update()

    def set_still(self, image):
        self.mode = "image"
        self._still = image
        self.update()

    def set_subtitle_text(self, text):
        if text != self.sub_text:
            self.sub_text = text
            self.update()

    def toast(self, text, error=False, ms=2800):
        self._toast = text
        self._toast_error = error
        self._toast_timer.start(ms)
        self.update()

    def _clear_toast(self):
        self._toast = ""
        self.update()

    def _on_frame(self, frame):
        if self.mode != "video":
            return
        self._frame = frame
        self.update()

    def _video_image(self):
        if self._frame is not None:
            frame, self._frame = self._frame, None
            if frame.isValid():
                img = frame.toImage()
                if not img.isNull():
                    self._image = img
        return self._image

    def grab_frame(self):
        if self.mode == "video":
            return QImage(self._video_image())
        if self.mode == "image":
            return QImage(self._still)
        return QImage()

    def has_frame(self):
        return self.mode == "video" and not self._video_image().isNull()

    # --- eventos ---
    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit()
        super().mouseDoubleClickEvent(e)

    # --- pintado ---
    @staticmethod
    def _fit(size, bounds, upscale=True):
        if not upscale and size.width() <= bounds.width() and size.height() <= bounds.height():
            s = size
        else:
            s = size.scaled(bounds.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRect(bounds.x() + (bounds.width() - s.width()) // 2,
                     bounds.y() + (bounds.height() - s.height()) // 2, s.width(), s.height())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        r = self.rect()
        p.fillRect(r, QColor(self.pal["video_bg"]))
        if self.mode == "video":
            img = self._video_image()
            if not img.isNull():
                p.drawImage(self._fit(img.size(), r), img)
                self.frames_painted += 1
        elif self.mode == "image" and not self._still.isNull():
            p.drawImage(self._fit(self._still.size(), r, upscale=False), self._still)
        else:
            self._paint_splash(p, r)
        if self.sub_text and self.mode in ("video", "audio"):
            self._paint_subtitles(p, r)
        if self._toast:
            self._paint_toast(p, r)
        p.end()

    def _paint_splash(self, p, r):
        accent = QColor(self.pal["accent"])
        glow = QRadialGradient(r.center(), max(r.width(), r.height()) * 0.55)
        c1 = QColor(accent)
        c1.setAlpha(42)
        glow.setColorAt(0.0, c1)
        glow.setColorAt(1.0, QColor(self.pal["video_bg"]))
        p.fillRect(r, glow)

        art = min(int(r.height() * 0.42), 300)
        art_rect = QRect(r.center().x() - art // 2, r.center().y() - art // 2 - int(r.height() * 0.07), art, art)
        if self.mode == "audio" and not self.cover.isNull():
            path = QPainterPath()
            path.addRoundedRect(art_rect, 14, 14)
            p.save()
            p.setClipPath(path)
            cover = self.cover.scaled(art_rect.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                      Qt.TransformationMode.SmoothTransformation)
            p.drawImage(self._fit(cover.size(), art_rect), cover)
            p.restore()
        elif not self.logo.isNull():
            logo = min(art, 190)
            p.drawPixmap(QRect(r.center().x() - logo // 2, art_rect.center().y() - logo // 2, logo, logo), self.logo)

        y = art_rect.bottom() + 26
        title_font = QFont("Segoe UI", 1)
        title_font.setPixelSize(max(16, min(26, r.height() // 22)))
        title_font.setBold(True)
        sub_font = QFont("Segoe UI", 1)
        sub_font.setPixelSize(max(12, min(15, r.height() // 34)))
        if self.mode == "idle":
            title, sub = APP_NAME, "Arrastra aquí vídeos, música o imágenes  ·  Ctrl+O para abrir"
        else:
            title, sub = self.title, self.subtitle
        p.setFont(title_font)
        p.setPen(QColor(self.pal["text"]))
        fm = QFontMetrics(title_font)
        p.drawText(QRect(r.x() + 20, y, r.width() - 40, fm.height() + 4), Qt.AlignmentFlag.AlignHCenter,
                   fm.elidedText(title, Qt.TextElideMode.ElideMiddle, r.width() - 60))
        p.setFont(sub_font)
        p.setPen(QColor(self.pal["muted"]))
        p.drawText(QRect(r.x() + 20, y + fm.height() + 8, r.width() - 40, 40), Qt.AlignmentFlag.AlignHCenter, sub)

    @staticmethod
    def _wrap(fm, text, max_w):
        out = []
        for line in text.split("\n"):
            words, cur = line.split(" "), ""
            for w in words:
                test = f"{cur} {w}".strip()
                if cur and fm.horizontalAdvance(test) > max_w:
                    out.append(cur)
                    cur = w
                else:
                    cur = test
            out.append(cur)
        return out

    def _paint_subtitles(self, p, r):
        size = max(15, int(r.height() * 0.045))
        font = QFont("Segoe UI", 1)
        font.setPixelSize(size)
        font.setBold(True)
        fm = QFontMetrics(font)
        lines = self._wrap(fm, self.sub_text, int(r.width() * 0.88))
        line_h = fm.height()
        baseline = r.bottom() - self.bottom_inset - int(r.height() * 0.06) - fm.descent()
        path = QPainterPath()
        for i, line in enumerate(lines):
            x = r.center().x() - fm.horizontalAdvance(line) / 2
            path.addText(x, baseline - (len(lines) - 1 - i) * line_h, font, line)
        p.save()
        pen = QPen(QColor(0, 0, 0, 230), max(3.0, size / 6.5))
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawPath(path)
        p.restore()

    def _paint_toast(self, p, r):
        font = QFont("Segoe UI", 1)
        font.setPixelSize(13)
        font.setBold(True)
        fm = QFontMetrics(font)
        text = fm.elidedText(self._toast, Qt.TextElideMode.ElideMiddle, r.width() - 80)
        w = fm.horizontalAdvance(text) + 36
        h = fm.height() + 18
        box = QRect(r.center().x() - w // 2, r.y() + 18, w, h)
        p.save()
        p.setPen(QPen(QColor("#ff5a5a" if self._toast_error else self.pal["accent"]), 1.2))
        p.setBrush(QColor(12, 12, 14, 225))
        p.drawRoundedRect(box, h / 2, h / 2)
        p.setFont(font)
        p.setPen(QColor("#ffffff"))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        p.restore()


# ==============================================================================
# BARRA DE TIEMPO CON VISTA PREVIA
# ==============================================================================
class SeekSlider(QSlider):
    """Barra de tiempo: salta donde haces clic, se arrastra en vivo y avisa al pasar el raton."""
    hovered = Signal(int, int)   # valor bajo el raton, x en coordenadas de la barra
    hoverLeft = Signal()

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setObjectName("Seek")
        self.setRange(0, 1000)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._dragging = False

    def value_at(self, x):
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        groove = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, opt, QStyle.SubControl.SC_SliderGroove, self)
        handle = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, opt, QStyle.SubControl.SC_SliderHandle, self)
        start = groove.x() + handle.width() / 2
        span = max(1, groove.width() - handle.width())
        return QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), int(x - start), span)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            v = self.value_at(e.position().x())
            self.setSliderDown(True)
            self.setValue(v)
            self.sliderMoved.emit(v)
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        v = self.value_at(e.position().x())
        if self._dragging:
            self.setValue(v)
            self.sliderMoved.emit(v)
        self.hovered.emit(v, int(e.position().x()))
        e.accept()

    def mouseReleaseEvent(self, e):
        if self._dragging and e.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            self.setSliderDown(False)
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def leaveEvent(self, e):
        self.hoverLeft.emit()
        super().leaveEvent(e)


class ThumbnailProvider(QObject):
    """Segundo reproductor, mudo e invisible, que saca miniaturas para la vista previa."""
    ready = Signal(QImage)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.player = QMediaPlayer(self)
        self.sink = QVideoSink(self)
        self.player.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self._on_frame)
        self.player.mediaStatusChanged.connect(self._on_status)
        self.path = None
        self._loaded = False
        self._priming = False
        self._want = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(70)
        self._timer.timeout.connect(self._apply)

    def request(self, path, pos):
        if path != self.path:
            self.path = path
            self._loaded = False
            self._priming = False
            self.player.setSource(QUrl.fromLocalFile(path))
        self._want = int(pos)
        if not self._timer.isActive():
            self._timer.start()

    def release(self):
        self.path = None
        self._loaded = False
        self._priming = False
        self._want = None
        self.player.setSource(QUrl())

    def _on_status(self, status):
        if status == QMediaPlayer.MediaStatus.LoadedMedia and not self._loaded and self.path:
            QTimer.singleShot(0, self._start)

    def _start(self):
        # Se reproduce (sin sonido) hasta el primer fotograma y ahi se pausa; a partir de
        # entonces cada salto en pausa entrega su fotograma. Con pause() directo, a veces
        # el decodificador no llegaba a arrancar y no salia ninguna miniatura.
        if self.path and not self._loaded:
            self._loaded = True
            self._priming = True
            if self._want is not None:
                self.player.setPosition(self._want)
                self._want = None
            self.player.play()

    def _apply(self):
        if self._loaded and not self._priming and self._want is not None:
            self.player.setPosition(self._want)
            self._want = None

    def _on_frame(self, frame):
        if self._priming and frame.isValid():
            self._priming = False
            self.player.pause()
            if self._want is not None:
                QTimer.singleShot(0, self._apply)
        if self.path and frame.isValid():
            img = frame.toImage()
            if not img.isNull():
                self.ready.emit(img.scaled(QSize(208, 117), Qt.AspectRatioMode.KeepAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation))


class PreviewPopup(QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("PreviewPopup")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(5, 5, 5, 5)
        lay.setSpacing(4)
        self.thumb = QLabel()
        self.thumb.setFixedSize(208, 117)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb.setStyleSheet("background: #000; border-radius: 6px;")
        self.time = QLabel("00:00")
        self.time.setObjectName("PreviewTime")
        self.time.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.thumb)
        lay.addWidget(self.time)
        self.hide()

    def show_thumb(self, visible):
        self.thumb.setVisible(visible)
        self.adjustSize()

    def set_image(self, img):
        self.thumb.setPixmap(QPixmap.fromImage(img))


# ==============================================================================
# LISTAS
# ==============================================================================
PATH_ROLE = Qt.ItemDataRole.UserRole


class MediaList(QListWidget):
    def __init__(self, placeholder, parent=None):
        super().__init__(parent)
        self.placeholder = placeholder
        self.placeholder_color = QColor("#5a5a65")
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.setIconSize(QSize(14, 14))

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.count() == 0:
            p = QPainter(self.viewport())
            p.setPen(self.placeholder_color)
            p.drawText(self.viewport().rect().adjusted(24, 24, -24, -24),
                       Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.placeholder)

    def paths(self):
        return [self.item(i).data(PATH_ROLE) for i in range(self.count())]

    def row_of(self, path):
        for i in range(self.count()):
            if self.item(i).data(PATH_ROLE) == path:
                return i
        return -1

    def add_path(self, path, label=None):
        item = QListWidgetItem(label or os.path.basename(path))
        item.setData(PATH_ROLE, path)
        item.setToolTip(path)
        self.addItem(item)
        return item


# ==============================================================================
# AVISO DE ACTUALIZACION
# ==============================================================================
class UpdateBanner(QFrame):
    updateClicked = Signal()
    notesClicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("UpdateBanner")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 7, 10, 7)
        lay.setSpacing(10)
        self.icon = QLabel()
        self.icon.setFixedSize(18, 18)
        self.label = QLabel()
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(220)
        self.progress.hide()
        self.btn_notes = QPushButton("Novedades")
        self.btn_notes.setObjectName("Ghost")
        self.btn_notes.clicked.connect(self.notesClicked)
        self.btn_update = QPushButton("Actualizar ahora")
        self.btn_update.setObjectName("Primary")
        self.btn_update.clicked.connect(self.updateClicked)
        self.btn_close = QToolButton()
        self.btn_close.setToolTip("Ocultar hasta la próxima vez")
        self.btn_close.clicked.connect(self.hide)
        for w in (self.icon, self.label):
            lay.addWidget(w)
        lay.addStretch()
        for w in (self.progress, self.btn_notes, self.btn_update, self.btn_close):
            lay.addWidget(w)
        self.hide()

    def set_theme(self, pal):
        self.icon.setPixmap(icons.pixmap("download", pal["accent"], 18 * 2).scaled(
            18, 18, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self.btn_close.setIcon(icons.icon("close", pal["muted"]))

    def show_available(self, version, can_install):
        self.label.setText(f"<b>Ponyta {version}</b> ya está disponible.")
        self.btn_update.setText("Actualizar ahora" if can_install else "Descargar")
        self.btn_update.setEnabled(True)
        self.btn_update.show()
        self.progress.hide()
        self.show()

    def show_progress(self, received, total):
        self.progress.show()
        self.btn_update.hide()
        if total > 0:
            self.progress.setRange(0, 1000)
            self.progress.setValue(int(received * 1000 / total))
            self.label.setText(f"Descargando actualización…  {received / 1048576:.1f} de {total / 1048576:.1f} MB")
        else:
            self.progress.setRange(0, 0)
            self.label.setText("Descargando actualización…")

    def show_message(self, text, retry=False):
        self.label.setText(text)
        self.progress.hide()
        self.btn_update.setVisible(retry)
        if retry:
            self.btn_update.setText("Reintentar")
        self.show()


# ==============================================================================
# CONFIGURACION
# ==============================================================================
DEFAULT_SETTINGS = {
    "default_volume": 0.8,
    "capture_folder": "",
    "theme": DEFAULT_THEME,
    "auto_play": True,
    "resume_playback": True,
    "show_subtitles": True,
    "preview_thumbnails": True,
    "check_updates": True,
    "ask_default_player": True,
    "default_player_asked": "",
    "playback_mode": "order",
    "last_tab": 0,
}


def load_settings():
    s = dict(DEFAULT_SETTINGS)
    s.update(read_json(SETTINGS_FILE, {}))
    s["theme"] = LEGACY_THEMES.get(s.get("theme"), s.get("theme"))
    if s["theme"] not in THEMES:
        s["theme"] = DEFAULT_THEME
    # La v1.0 guardaba las capturas en una carpeta relativa ("Screenshots") que fallaba al
    # estar instalado en Archivos de programa: se pasa a Imagenes\Ponyta Media Player.
    folder = s.get("capture_folder") or ""
    if not folder or not os.path.isabs(folder):
        s["capture_folder"] = default_capture_folder()
    if s.get("playback_mode") not in ("order", "repeat_all", "repeat_one", "shuffle"):
        s["playback_mode"] = "order"
    return s


class SettingsDialog(QDialog):
    def __init__(self, parent, settings):
        super().__init__(parent)
        self.setWindowTitle(f"Configuración — {APP_NAME}")
        self.setMinimumWidth(520)
        self.settings = dict(settings)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(14)
        title = QLabel("Configuración")
        title.setObjectName("DialogTitle")
        root.addWidget(title)

        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(12)

        self.theme_combo = QComboBox()
        self.theme_combo.addItems(list(THEMES))
        self.theme_combo.setCurrentText(self.settings["theme"])
        form.addRow("Tema visual", self.theme_combo)

        vol_row = QHBoxLayout()
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(int(self.settings["default_volume"] * 100))
        self.vol_label = QLabel(f"{self.vol_slider.value()} %")
        self.vol_label.setFixedWidth(42)
        self.vol_slider.valueChanged.connect(lambda v: self.vol_label.setText(f"{v} %"))
        vol_row.addWidget(self.vol_slider)
        vol_row.addWidget(self.vol_label)
        form.addRow("Volumen inicial", vol_row)

        folder_row = QHBoxLayout()
        self.folder_input = QLineEdit(self.settings["capture_folder"])
        btn_browse = QPushButton("Explorar…")
        btn_browse.clicked.connect(self.browse_folder)
        folder_row.addWidget(self.folder_input)
        folder_row.addWidget(btn_browse)
        form.addRow("Carpeta de capturas", folder_row)
        root.addLayout(form)

        self.auto_play = QCheckBox("Reproducir automáticamente al abrir archivos")
        self.auto_play.setChecked(self.settings["auto_play"])
        self.resume = QCheckBox("Continuar los vídeos donde los dejé")
        self.resume.setChecked(self.settings["resume_playback"])
        self.thumbs = QCheckBox("Mostrar miniatura al pasar el ratón por la barra de tiempo")
        self.thumbs.setChecked(self.settings["preview_thumbnails"])
        self.updates = QCheckBox("Buscar actualizaciones al iniciar")
        self.updates.setChecked(self.settings["check_updates"])
        for cb in (self.auto_play, self.resume, self.thumbs, self.updates):
            root.addWidget(cb)

        root.addStretch()
        buttons = QHBoxLayout()
        buttons.addStretch()
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Guardar")
        btn_save.setObjectName("Primary")
        btn_save.setDefault(True)
        btn_save.clicked.connect(self.save_and_accept)
        buttons.addWidget(btn_cancel)
        buttons.addWidget(btn_save)
        root.addLayout(buttons)

    def browse_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Carpeta de capturas", self.folder_input.text())
        if path:
            self.folder_input.setText(os.path.normpath(path))

    def save_and_accept(self):
        folder = self.folder_input.text().strip()
        self.settings.update(
            theme=self.theme_combo.currentText(),
            default_volume=self.vol_slider.value() / 100.0,
            capture_folder=folder if folder and os.path.isabs(folder) else default_capture_folder(),
            auto_play=self.auto_play.isChecked(),
            resume_playback=self.resume.isChecked(),
            preview_thumbnails=self.thumbs.isChecked(),
            check_updates=self.updates.isChecked(),
        )
        self.accept()


# ==============================================================================
# VENTANA PRINCIPAL
# ==============================================================================
PLAYBACK_MODES = {
    "order": ("order", "En orden: se detiene al terminar la lista"),
    "repeat_all": ("repeat", "Repetir la lista"),
    "repeat_one": ("repeat_one", "Repetir el actual"),
    "shuffle": ("shuffle", "Aleatorio"),
}
MODE_CYCLE = ["order", "repeat_all", "repeat_one", "shuffle"]


def load_app_icon():
    path = resource_path("ppp.ico")
    return QIcon(path) if os.path.exists(path) else QIcon()


class PonytaWindow(QMainWindow):
    def __init__(self, initial_files=(), check_updates=True):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self.setMinimumSize(960, 580)
        self.app_icon = load_app_icon()
        self.setWindowIcon(self.app_icon)

        self.settings = load_settings()
        self.pal = THEMES[self.settings["theme"]]

        # Estado
        self.current_path = None
        self.current_kind = None
        self.history = {}
        self.bookmarks = {}
        self.recents = []
        self.subtitles = Subtitles()
        self.playback_mode = self.settings["playback_mode"]
        self._pending_seek = None
        self._pending_play = False
        self._resume_note = None
        self._dragging_seek = False
        self._resume_after_drag = False
        self._scrub_target = None
        self._last_volume = self.settings["default_volume"] or 0.8
        self._fs = False
        self._fs_was_maximized = False
        self._fs_last_cursor = QPoint()
        self._fs_last_move = 0.0
        self._update_info = None
        self._manual_update_check = False

        # Motor
        self.media_player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.media_player.setAudioOutput(self.audio_output)
        self.audio_output.setVolume(self.settings["default_volume"])

        self.thumbs = ThumbnailProvider(self)
        self.thumbs.ready.connect(self._on_thumbnail)

        self._gaming = False
        self._gaming_was_maximized = False
        self._build_ui()
        self._build_gaming()
        self._build_menu()
        self._connect_engine()
        self.apply_theme(self.settings["theme"])
        self._restore_window()
        self.load_persistence()
        self._update_mode_button()

        self._scrub_timer = QTimer(self)
        self._scrub_timer.setInterval(60)
        self._scrub_timer.timeout.connect(self._apply_scrub)

        self._fs_timer = QTimer(self)
        self._fs_timer.setInterval(120)
        self._fs_timer.timeout.connect(self._fullscreen_tick)

        self._autosave = QTimer(self)
        self._autosave.setInterval(30000)
        self._autosave.timeout.connect(self._autosave_tick)
        self._autosave.start()

        self.updates = updater.UpdateChecker(GITHUB_REPO, os.environ.get("PONYTA_FAKE_VERSION", APP_VERSION),
                                             f"PonytaMediaPlayer/{APP_VERSION}", self)
        self.updates.available.connect(self._on_update_available)
        self.updates.upToDate.connect(self._on_up_to_date)
        self.updates.failed.connect(self._on_update_failed)
        self.downloader = updater.UpdateDownloader(f"PonytaMediaPlayer/{APP_VERSION}", self)
        self.downloader.progress.connect(self.update_banner.show_progress)
        self.downloader.finished.connect(self._on_update_downloaded)
        self.downloader.failed.connect(self._on_update_download_failed)
        if check_updates and self.settings["check_updates"]:
            QTimer.singleShot(2500, self.updates.check)
        if check_updates:
            QTimer.singleShot(1500, self.check_default_player)

        logging.info(f"{APP_NAME} {APP_VERSION} iniciado.")
        files = [f for f in initial_files if os.path.exists(f)]
        if files:
            self.add_paths(files, play_first=True)

    # ------------------------------------------------------------------ UI
    def _tool(self, tip, slot, name=None, size=36, icon_size=20, checkable=False):
        b = QToolButton()
        if name:
            b.setObjectName(name)
        b.setToolTip(tip)
        b.setFixedSize(size, size)
        b.setIconSize(QSize(icon_size, icon_size))
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setCheckable(checkable)
        if slot:
            b.clicked.connect(slot)
        return b

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        self.main_layout = QVBoxLayout(central)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        # Cabecera
        self.header = QFrame()
        self.header.setObjectName("Header")
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(16, 9, 14, 9)
        hl.setSpacing(10)
        self.brand_logo = QLabel()
        self.brand_logo.setFixedSize(30, 30)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        name = QLabel("PONYTA")
        name.setObjectName("BrandName")
        sub = QLabel("MEDIA PLAYER")
        sub.setObjectName("BrandSub")
        brand_text.addWidget(name)
        brand_text.addWidget(sub)
        pill = QLabel(f"v{APP_VERSION}")
        pill.setObjectName("VersionPill")
        hl.addWidget(self.brand_logo)
        hl.addLayout(brand_text)
        hl.addSpacing(4)
        hl.addWidget(pill, 0, Qt.AlignmentFlag.AlignVCenter)
        hl.addStretch()
        self.btn_gaming = QPushButton("  Gaming Mode")
        self.btn_gaming.setToolTip("Jugar con tu consola a través de una capturadora  (Ctrl+G)")
        self.btn_gaming.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_gaming.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_gaming.clicked.connect(self.toggle_gaming_mode)
        hl.addWidget(self.btn_gaming)
        self.btn_open = QPushButton("  Abrir medios")
        self.btn_open.setObjectName("Primary")
        self.btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_open.clicked.connect(self.open_media_files)
        hl.addWidget(self.btn_open)
        self.main_layout.addWidget(self.header)

        self.update_banner = UpdateBanner()
        self.update_banner.updateClicked.connect(self._start_update)
        self.update_banner.notesClicked.connect(self._open_release_page)
        self.main_layout.addWidget(self.update_banner)

        # Cuerpo: lateral + escenario
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setHandleWidth(1)
        self.splitter.setChildrenCollapsible(False)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setMinimumWidth(300)
        self.sidebar.setMouseTracking(True)
        sl = QVBoxLayout(self.sidebar)
        sl.setContentsMargins(8, 6, 8, 8)
        sl.setSpacing(6)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setIconSize(QSize(14, 14))
        self.tabs.tabBar().setUsesScrollButtons(False)
        self.tabs.tabBar().setExpanding(True)
        self.tabs.tabBar().setElideMode(Qt.TextElideMode.ElideRight)

        self.playlist = MediaList("La lista está vacía.\nArrastra archivos o carpetas aquí, o pulsa «Añadir».")
        self.playlist.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.playlist.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.playlist.itemActivated.connect(lambda it: self.play_path(it.data(PATH_ROLE)))
        self.playlist.customContextMenuRequested.connect(lambda pos: self._list_menu(self.playlist, pos))
        self.btn_pl_add = QPushButton("Añadir")
        self.btn_pl_add.clicked.connect(self.open_media_files)
        self.btn_pl_clear = QPushButton("Vaciar")
        self.btn_pl_clear.clicked.connect(self.clear_playlist)
        self.tabs.addTab(self._tab_page(self.playlist, [self.btn_pl_add, self.btn_pl_clear]), "Lista")

        self.favorites = MediaList("Aún no tienes favoritos.\nPulsa la estrella mientras suena algo.")
        self.favorites.itemActivated.connect(lambda it: self.play_path(it.data(PATH_ROLE)))
        self.favorites.customContextMenuRequested.connect(lambda pos: self._list_menu(self.favorites, pos))
        self.btn_fav_add = QPushButton("Añadir actual")
        self.btn_fav_add.clicked.connect(self.add_to_favorites)
        self.btn_fav_del = QPushButton("Quitar")
        self.btn_fav_del.clicked.connect(lambda: self._remove_selected(self.favorites))
        self.tabs.addTab(self._tab_page(self.favorites, [self.btn_fav_add, self.btn_fav_del]), "Favoritos")

        self.scenes = MediaList("Sin escenas guardadas.\nPulsa Ctrl+B para marcar el momento actual.")
        self.scenes.itemActivated.connect(self.jump_to_bookmark)
        self.btn_bm_add = QPushButton("Marcar escena")
        self.btn_bm_add.clicked.connect(self.add_bookmark)
        self.btn_bm_del = QPushButton("Borrar")
        self.btn_bm_del.clicked.connect(self.remove_bookmarks)
        self.tabs.addTab(self._tab_page(self.scenes, [self.btn_bm_add, self.btn_bm_del]), "Escenas")

        self.library = MediaList("Escanea una carpeta para ver aquí todos sus vídeos, música e imágenes.")
        self.library.itemActivated.connect(lambda it: self.play_path(it.data(PATH_ROLE)))
        self.library.customContextMenuRequested.connect(lambda pos: self._list_menu(self.library, pos))
        self.btn_lib_scan = QPushButton("Escanear carpeta…")
        self.btn_lib_scan.clicked.connect(self.scan_media_folder)
        self.btn_lib_clear = QPushButton("Vaciar")
        self.btn_lib_clear.clicked.connect(self.clear_library)
        self.tabs.addTab(self._tab_page(self.library, [self.btn_lib_scan, self.btn_lib_clear]), "Biblioteca")
        sl.addWidget(self.tabs)
        last_tab = self.settings.get("last_tab", 0)
        if isinstance(last_tab, int) and 0 <= last_tab < self.tabs.count():
            self.tabs.setCurrentIndex(last_tab)

        self.stage = QWidget()
        self.stage.setObjectName("Stage")
        self.stage.setMouseTracking(True)
        self.stage.installEventFilter(self)
        stage_layout = QVBoxLayout(self.stage)
        stage_layout.setContentsMargins(0, 0, 0, 0)
        self.canvas = VideoCanvas()
        self.canvas.doubleClicked.connect(self.toggle_fullscreen)
        stage_layout.addWidget(self.canvas)
        self.media_player.setVideoSink(self.canvas.sink)

        self.splitter.addWidget(self.sidebar)
        self.splitter.addWidget(self.stage)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([360, 1040])
        self.main_layout.addWidget(self.splitter, 1)

        # Barra de control
        self.control_bar = QFrame()
        self.control_bar.setObjectName("ControlBar")
        self.control_bar.setMouseTracking(True)
        cl = QVBoxLayout(self.control_bar)
        cl.setContentsMargins(18, 8, 18, 10)
        cl.setSpacing(4)

        tl = QHBoxLayout()
        tl.setSpacing(10)
        self.lbl_time = QLabel("00:00")
        self.lbl_time.setObjectName("TimeLabel")
        self.lbl_total = QLabel("00:00")
        self.lbl_total.setObjectName("TimeLabel")
        self.seek = SeekSlider()
        self.seek.sliderPressed.connect(self._on_seek_pressed)
        self.seek.sliderMoved.connect(self._on_seek_moved)
        self.seek.sliderReleased.connect(self._on_seek_released)
        self.seek.hovered.connect(self._on_seek_hover)
        self.seek.hoverLeft.connect(self._hide_preview)
        tl.addWidget(self.lbl_time)
        tl.addWidget(self.seek, 1)
        tl.addWidget(self.lbl_total)
        cl.addLayout(tl)

        row = QHBoxLayout()
        row.setSpacing(4)
        # Izquierda: lo que suena
        now = QVBoxLayout()
        now.setSpacing(0)
        self.lbl_now = QLabel("Nada en reproducción")
        self.lbl_now.setObjectName("NowTitle")
        self.lbl_now_sub = QLabel(f"{APP_BRAND}")
        self.lbl_now_sub.setObjectName("NowSub")
        for w in (self.lbl_now, self.lbl_now_sub):
            w.setMinimumWidth(80)
            w.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        now.addWidget(self.lbl_now)
        now.addWidget(self.lbl_now_sub)
        left = QWidget()
        left.setLayout(now)
        left.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        # Centro: transporte
        self.btn_mode = self._tool("Modo de reproducción", self.cycle_playback_mode)
        self.btn_prev = self._tool("Anterior  (Re Pág)", self.play_previous)
        self.btn_back = self._tool("Retroceder 5 s  (←)", lambda: self.skip_time(-5000))
        self.btn_play = self._tool("Reproducir / Pausa  (Espacio)", self.toggle_play_pause, name="PlayButton",
                                   size=46, icon_size=22)
        self.btn_fwd = self._tool("Avanzar 5 s  (→)", lambda: self.skip_time(5000))
        self.btn_next = self._tool("Siguiente  (Av Pág)", self.play_next)
        self.btn_fav = self._tool("Añadir a favoritos", self.add_to_favorites)
        center = QHBoxLayout()
        center.setSpacing(6)
        for b in (self.btn_mode, self.btn_prev, self.btn_back, self.btn_play, self.btn_fwd, self.btn_next, self.btn_fav):
            center.addWidget(b)

        # Derecha: herramientas y volumen
        self.btn_speed = QToolButton()
        self.btn_speed.setObjectName("SpeedButton")
        self.btn_speed.setText("1×")
        self.btn_speed.setToolTip("Velocidad de reproducción")
        self.btn_speed.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_speed.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_speed.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.speed_menu = QMenu(self)
        self.speed_group = QActionGroup(self)
        for rate in (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0):
            a = self.speed_menu.addAction(f"{rate:g}×")
            a.setCheckable(True)
            a.setChecked(rate == 1.0)
            a.setData(rate)
            self.speed_group.addAction(a)
            a.triggered.connect(lambda checked=False, r=rate: self.set_playback_speed(r))
        self.btn_speed.setMenu(self.speed_menu)
        self.btn_cc = self._tool("Subtítulos  (C)", self.toggle_subtitles, checkable=True)
        self.btn_shot = self._tool("Capturar fotograma  (Ctrl+S)", self.take_screenshot)
        self.btn_fs = self._tool("Pantalla completa  (F)", self.toggle_fullscreen)
        self.btn_mute = self._tool("Silenciar  (M)", self.toggle_mute)
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setObjectName("Volume")
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setFixedWidth(96)
        self.vol_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.vol_slider.setValue(int(self.audio_output.volume() * 100))
        self.vol_slider.valueChanged.connect(self.change_volume)
        self.vol_slider.setToolTip("Volumen  (↑ / ↓)")
        right = QHBoxLayout()
        right.setSpacing(4)
        right.addStretch()
        for w in (self.btn_speed, self.btn_cc, self.btn_shot, self.btn_fs, self.btn_mute, self.vol_slider):
            right.addWidget(w)
        right_w = QWidget()
        right_w.setLayout(right)
        right_w.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        row.addWidget(left, 1)
        row.addLayout(center)
        row.addWidget(right_w, 1)
        cl.addLayout(row)
        self.main_layout.addWidget(self.control_bar)

        self.preview = PreviewPopup(self)

        # Barra de estado
        self.status_brand = QLabel(f"{APP_BRAND}  ·  v{APP_VERSION}")
        self.statusBar().addPermanentWidget(self.status_brand)
        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().showMessage("Listo.")

    def _build_gaming(self):
        """El reproductor y el Gaming Mode son dos paginas: al cambiar no se rompe nada del otro."""
        normal = self.takeCentralWidget()
        self.view_stack = QStackedWidget()
        self.view_stack.addWidget(normal)
        self.gaming_page = gaming_ui.GamingPage(self)
        self.gaming_page.exitRequested.connect(self.exit_gaming_mode)
        self.gaming_page.fullscreenRequested.connect(self.toggle_fullscreen)
        self.view_stack.addWidget(self.gaming_page)
        self.setCentralWidget(self.view_stack)
        self.normal_view = normal

    def _tab_page(self, lst, buttons):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(lst, 1)
        row = QHBoxLayout()
        row.setSpacing(6)
        for b in buttons:
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(b)
        lay.addLayout(row)
        return page

    def _build_menu(self):
        mb = self.menuBar()

        def act(menu, text, slot, shortcut=None, checkable=False):
            a = QAction(text, self)
            if shortcut:
                keys = shortcut if isinstance(shortcut, (list, tuple)) else [shortcut]
                a.setShortcuts([QKeySequence(k) for k in keys])
                a.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            a.setCheckable(checkable)
            a.triggered.connect(slot)
            menu.addAction(a)
            self.addAction(a)   # los atajos siguen funcionando con el menu oculto (pantalla completa)
            self._menu_actions.append(a)
            return a

        self._menu_actions = []

        m = mb.addMenu("Archivo")
        self.act_open = act(m, "Abrir archivos…", self.open_media_files, "Ctrl+O")
        act(m, "Abrir carpeta…", self.open_media_folder, "Ctrl+Shift+O")
        self.recents_menu = m.addMenu("Recientes")
        m.addSeparator()
        act(m, "Información del archivo…", self.show_media_info, "Ctrl+I")
        act(m, "Mostrar en el Explorador", lambda: self.reveal_in_explorer(self.current_path))
        m.addSeparator()
        act(m, "Configuración…", self.open_settings_dialog, "Ctrl+,")
        m.addSeparator()
        self.act_quit = act(m, "Salir", self.close, "Ctrl+Q")

        m = mb.addMenu("Reproducción")
        act(m, "Reproducir / Pausa", self.toggle_play_pause, "Space")
        act(m, "Detener", self.stop_playback, "Ctrl+.")
        m.addSeparator()
        act(m, "Anterior", self.play_previous, "PgUp")
        act(m, "Siguiente", self.play_next, "PgDown")
        act(m, "Retroceder 5 s", lambda: self.skip_time(-5000), "Left")
        act(m, "Avanzar 5 s", lambda: self.skip_time(5000), "Right")
        act(m, "Retroceder 30 s", lambda: self.skip_time(-30000), "Shift+Left")
        act(m, "Avanzar 30 s", lambda: self.skip_time(30000), "Shift+Right")
        self.act_mute = act(m, "Silenciar", self.toggle_mute, "M")
        m.addSeparator()
        sm = m.addMenu("Velocidad")
        for a in self.speed_group.actions():
            sm.addAction(a)
        act(m, "Cambiar modo de reproducción", self.cycle_playback_mode, "Ctrl+R")

        m = mb.addMenu("Subtítulos")
        act(m, "Cargar archivo .srt…", self.load_subtitle_dialog)
        self.act_subs = act(m, "Mostrar subtítulos", self.toggle_subtitles, "C", checkable=True)
        self.act_subs.setChecked(self.settings["show_subtitles"])
        self.btn_cc.setChecked(self.settings["show_subtitles"])

        m = mb.addMenu("Vídeo")
        self.act_fullscreen = act(m, "Pantalla completa", self.toggle_fullscreen, ["F", "F11"])
        esc = QAction(self)
        esc.setShortcut(QKeySequence("Esc"))
        esc.triggered.connect(self.exit_fullscreen)
        self.addAction(esc)
        self.act_gaming = act(m, "Gaming Mode (capturadora)", self.toggle_gaming_mode, "Ctrl+G")
        m.addSeparator()
        act(m, "Capturar fotograma", self.take_screenshot, "Ctrl+S")
        act(m, "Abrir carpeta de capturas", self.open_capture_folder)

        m = mb.addMenu("Herramientas")
        act(m, "Marcar escena", self.add_bookmark, "Ctrl+B")
        act(m, "Añadir a favoritos", self.add_to_favorites, "Ctrl+D")
        act(m, "Escanear carpeta para la biblioteca…", self.scan_media_folder)
        m.addSeparator()
        act(m, "Usar Ponyta como reproductor predeterminado…", self.open_default_apps)
        act(m, "Abrir carpeta de registros", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(APP_DATA_DIR)))

        m = mb.addMenu("Ayuda")
        act(m, "Buscar actualizaciones…", self.check_updates_manually)
        act(m, "Página del proyecto en GitHub", lambda: QDesktopServices.openUrl(QUrl(f"https://github.com/{GITHUB_REPO}")))
        m.addSeparator()
        act(m, f"Acerca de {APP_NAME}", self.show_about_dialog)

    def _connect_engine(self):
        mp = self.media_player
        mp.positionChanged.connect(self.update_position)
        mp.durationChanged.connect(self.update_duration)
        mp.playbackStateChanged.connect(self.update_play_button)
        mp.mediaStatusChanged.connect(self.handle_media_status)
        mp.errorOccurred.connect(self.handle_media_error)
        mp.metaDataChanged.connect(self._on_metadata)
        self.playlist.model().rowsMoved.connect(lambda *a: self.save_persistence())

    # -------------------------------------------------------------- temas
    def apply_theme(self, name):
        self.pal = THEMES.get(name, THEMES[DEFAULT_THEME])
        QApplication.instance().setStyleSheet(build_stylesheet(self.pal))
        pal = self.pal
        ic = lambda n, c=pal["text"]: icons.icon(n, c, pal["dim"])
        self.btn_prev.setIcon(ic("prev"))
        self.btn_next.setIcon(ic("next"))
        self.btn_back.setIcon(ic("back"))
        self.btn_fwd.setIcon(ic("forward"))
        self.btn_cc.setIcon(ic("subtitles"))
        self.btn_shot.setIcon(ic("camera"))
        self.btn_open.setIcon(icons.icon("folder", pal["accent_text"]))
        self.btn_gaming.setIcon(icons.icon("gamepad", pal["accent"]))
        self.gaming_page.set_theme(pal)
        self.btn_pl_add.setIcon(ic("add"))
        self.btn_pl_clear.setIcon(ic("trash"))
        self.btn_fav_add.setIcon(ic("star"))
        self.btn_fav_del.setIcon(ic("close"))
        self.btn_bm_add.setIcon(ic("bookmark"))
        self.btn_bm_del.setIcon(ic("trash"))
        self.btn_lib_scan.setIcon(ic("folder"))
        self.btn_lib_clear.setIcon(ic("trash"))
        for i, name_ in enumerate(("playlist", "star", "bookmark", "film")):
            self.tabs.setTabIcon(i, icons.icon(name_, pal["muted"]))
        for lst in (self.playlist, self.favorites, self.scenes, self.library):
            lst.placeholder_color = QColor(pal["dim"])
            lst.viewport().update()
        self.update_banner.set_theme(pal)
        self.canvas.pal = pal
        self.canvas.logo = self.app_icon.pixmap(256, 256)
        self.brand_logo.setPixmap(self.app_icon.pixmap(60, 60).scaled(
            30, 30, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self.canvas.update()
        self.update_play_button(self.media_player.playbackState())
        self._update_mode_button()
        self._update_volume_icon()
        self._update_fullscreen_icon()
        self._update_fav_icon()
        self._mark_current_item()

    def _update_mode_button(self):
        if not hasattr(self, "btn_mode"):
            return
        icon_name, tip = PLAYBACK_MODES[self.playback_mode]
        active = self.playback_mode != "order"
        self.btn_mode.setIcon(icons.icon(icon_name, self.pal["accent"] if active else self.pal["text"]))
        self.btn_mode.setToolTip(f"Modo: {tip}  (Ctrl+R)")

    def _update_volume_icon(self):
        v = self.vol_slider.value()
        name = "mute" if v == 0 else ("volume_low" if v < 50 else "volume")
        self.btn_mute.setIcon(icons.icon(name, self.pal["text"]))

    def _update_fullscreen_icon(self):
        self.btn_fs.setIcon(icons.icon("exit_fullscreen" if self._fs else "fullscreen", self.pal["text"]))
        self.btn_fs.setToolTip("Salir de pantalla completa  (Esc)" if self._fs else "Pantalla completa  (F)")

    def _update_fav_icon(self):
        is_fav = bool(self.current_path) and self.favorites.row_of(self.current_path) >= 0
        self.btn_fav.setIcon(icons.icon("star_filled" if is_fav else "star",
                                        self.pal["accent"] if is_fav else self.pal["text"]))
        self.btn_fav.setToolTip("Quitar de favoritos  (Ctrl+D)" if is_fav else "Añadir a favoritos  (Ctrl+D)")

    def _mark_current_item(self):
        play_icon = icons.icon("play", self.pal["accent"])
        for lst in (self.playlist, self.favorites, self.library):
            for i in range(lst.count()):
                it = lst.item(i)
                current = it.data(PATH_ROLE) == self.current_path
                f = it.font()
                f.setBold(current)
                it.setFont(f)
                it.setIcon(play_icon if current else QIcon())
                it.setForeground(QColor(self.pal["accent"] if current else self.pal["text"]))

    # ------------------------------------------------------- persistencia
    def _restore_window(self):
        geom = self.settings.get("window_geometry")
        if geom:
            try:
                self.restoreGeometry(QByteArray.fromHex(geom.encode()))
                return
            except Exception as e:
                logging.warning(f"No se pudo restaurar la ventana: {e}")
        self.resize(1400, 850)

    def save_settings(self):
        try:
            self.settings["window_geometry"] = bytes(self.saveGeometry().toHex()).decode()
            self.settings["last_tab"] = self.tabs.currentIndex()
            self.settings["playback_mode"] = self.playback_mode
            self.settings["show_subtitles"] = self.act_subs.isChecked()
            write_json(SETTINGS_FILE, self.settings)
        except Exception as e:
            logging.error(f"Error guardando la configuración: {e}")

    def save_persistence(self):
        try:
            write_json(PLAYLIST_FILE, self.playlist.paths())
            write_json(FAVORITES_FILE, self.favorites.paths())
            write_json(LIBRARY_FILE, self.library.paths())
            write_json(RECENTS_FILE, self.recents)
            write_json(HISTORY_FILE, self.history)
            write_json(BOOKMARKS_FILE, self.bookmarks)
        except Exception as e:
            logging.error(f"Error guardando listas e historial: {e}")

    def load_persistence(self):
        for path in read_json(PLAYLIST_FILE, []):
            if isinstance(path, str) and os.path.exists(path):
                self.playlist.add_path(path)
        for path in read_json(FAVORITES_FILE, []):
            if isinstance(path, str) and os.path.exists(path):
                self.favorites.add_path(path)
        for path in read_json(LIBRARY_FILE, []):
            if isinstance(path, str) and os.path.exists(path):
                self.library.add_path(path)
        self.recents = [p for p in read_json(RECENTS_FILE, []) if isinstance(p, str)][:MAX_RECENTS]
        history = read_json(HISTORY_FILE, {})
        self.history = {k: int(v) for k, v in history.items() if isinstance(v, (int, float))} if isinstance(history, dict) else {}
        bookmarks = read_json(BOOKMARKS_FILE, {})
        self.bookmarks = bookmarks if isinstance(bookmarks, dict) else {}
        for key, data in self.bookmarks.items():
            it = QListWidgetItem(key)
            it.setData(PATH_ROLE, key)
            it.setToolTip(data.get("path", "") if isinstance(data, dict) else "")
            self.scenes.addItem(it)
        self.update_recents_menu()
        logging.info("Listas, historial y escenas cargados.")

    # ------------------------------------------------------- abrir archivos
    def open_media_files(self):
        exts = " ".join(f"*{e}" for e in sorted(MEDIA_EXTS))
        files, _ = QFileDialog.getOpenFileNames(
            self, "Abrir archivos multimedia", "",
            f"Archivos multimedia ({exts});;Vídeo ({' '.join('*' + e for e in sorted(VIDEO_EXTS))});;"
            f"Audio ({' '.join('*' + e for e in sorted(AUDIO_EXTS))});;"
            f"Imágenes ({' '.join('*' + e for e in sorted(IMAGE_EXTS))});;Todos los archivos (*)")
        if files:
            self.add_paths(files, play_first=self.current_path is None or len(files) == 1)

    def open_media_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Abrir carpeta")
        if folder:
            self.add_paths([folder], play_first=self.current_path is None)

    @staticmethod
    def expand_paths(paths):
        out = []
        for p in paths:
            p = os.path.normpath(p)
            if os.path.isdir(p):
                for root, dirs, files in os.walk(p):
                    dirs.sort()
                    for f in sorted(files):
                        if media_kind(f):
                            out.append(os.path.join(root, f))
            elif os.path.isfile(p):
                out.append(p)
        return out

    def add_paths(self, paths, play_first=False):
        files = self.expand_paths(paths)
        if not files:
            self.canvas.toast("No se encontraron archivos compatibles.", error=True)
            return
        existing = set(self.playlist.paths())
        for f in files:
            if f not in existing:
                self.playlist.add_path(f)
                existing.add(f)
        if len(files) > 1:
            self.statusBar().showMessage(f"{len(files)} archivos añadidos a la lista.", 4000)
        self.save_persistence()
        if play_first:
            self.play_path(files[0])

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.add_paths(paths, play_first=self.current_path is None or len(paths) == 1)

    def scan_media_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Carpeta para la biblioteca")
        if not folder:
            return
        files = self.expand_paths([folder])
        existing = set(self.library.paths())
        added = 0
        for f in files:
            if f not in existing:
                self.library.add_path(f)
                existing.add(f)
                added += 1
        self.tabs.setCurrentWidget(self.library.parentWidget())
        self.canvas.toast(f"Biblioteca: {added} archivos nuevos")
        logging.info(f"Biblioteca escaneada en {folder}: {added} archivos nuevos.")
        self.save_persistence()
        self._mark_current_item()

    def clear_library(self):
        self.library.clear()
        self.save_persistence()

    def update_recents_menu(self):
        self.recents_menu.clear()
        if not self.recents:
            a = self.recents_menu.addAction("Sin archivos recientes")
            a.setEnabled(False)
            return
        for path in self.recents:
            a = self.recents_menu.addAction(os.path.basename(path))
            a.setToolTip(path)
            a.triggered.connect(lambda checked=False, p=path: self.open_recent(p))
        self.recents_menu.addSeparator()
        self.recents_menu.addAction("Limpiar recientes").triggered.connect(self._clear_recents)
        self.recents_menu.setToolTipsVisible(True)

    def _clear_recents(self):
        self.recents = []
        self.update_recents_menu()
        self.save_persistence()

    def open_recent(self, path):
        if os.path.exists(path):
            self.play_path(path)
        else:
            self.recents.remove(path)
            self.update_recents_menu()
            self.canvas.toast("Ese archivo ya no existe.", error=True)
            logging.warning(f"Reciente inexistente: {path}")

    def _add_recent(self, path):
        if path in self.recents:
            self.recents.remove(path)
        self.recents.insert(0, path)
        del self.recents[MAX_RECENTS:]
        self.update_recents_menu()

    # ------------------------------------------------------- reproduccion
    def play_path(self, path, seek_to=None):
        """Reproduce `path` (lo añade a la lista si no estaba). seek_to: posicion inicial en ms."""
        if not path:
            return
        if not os.path.exists(path):
            self.canvas.toast("El archivo ya no existe o se movió.", error=True)
            return
        if self.playlist.row_of(path) < 0:
            self.playlist.add_path(path)
        self.playlist.setCurrentRow(self.playlist.row_of(path), QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self.load_media(path, seek_to)

    def load_media(self, path, seek_to=None):
        kind = media_kind(path) or "video"
        self._save_current_position()
        self.current_path = path
        self.current_kind = kind
        self.thumbs.release()
        self._hide_preview()
        self.media_player.stop()
        self.media_player.setSource(QUrl())
        self.subtitles = Subtitles()
        self.canvas.set_subtitle_text("")
        self.lbl_time.setText("00:00")
        self.lbl_total.setText("00:00")
        self.seek.setValue(0)
        name = os.path.basename(path)
        self.setWindowTitle(f"{name} — {APP_NAME}")
        self.lbl_now.setText(name)
        self.lbl_now.setToolTip(path)
        self._add_recent(path)

        if kind == "image":
            img = QImage(path)
            if img.isNull():
                self.canvas.set_mode("idle")
                self.canvas.toast("No se pudo abrir la imagen.", error=True)
                logging.error(f"Imagen ilegible: {path}")
            else:
                self.canvas.set_still(img)
                self.lbl_now_sub.setText(f"Imagen  ·  {img.width()} × {img.height()}")
            self.seek.setEnabled(False)
            self.statusBar().showMessage(f"Imagen: {name}")
        else:
            self.seek.setEnabled(True)
            self.canvas.set_mode(kind)
            self.canvas.title = os.path.splitext(name)[0]
            self.canvas.subtitle = "Audio" if kind == "audio" else ""
            self.lbl_now_sub.setText("Audio" if kind == "audio" else "Vídeo")
            srt = find_subtitle_for(path)
            if srt:
                self.subtitles = load_srt(srt)
                self.statusBar().showMessage(f"Subtítulos: {os.path.basename(srt)}", 5000)
            # La posicion se aplica cuando el archivo termina de cargar (antes Qt la ignora)
            self._pending_seek = seek_to
            self._resume_note = None
            if seek_to is None and self.settings["resume_playback"]:
                saved = self.history.get(path, 0)
                if saved > RESUME_MIN_MS:
                    self._pending_seek = saved
                    self._resume_note = saved
            self._pending_play = self.settings["auto_play"] or seek_to is not None
            self.media_player.setSource(QUrl.fromLocalFile(path))
        self._mark_current_item()
        self._update_fav_icon()
        self.save_persistence()
        logging.info(f"Abierto: {path}")

    def _autosave_tick(self):
        # Guarda cada 30 s para no perder la posicion si el PC se apaga de golpe
        self._save_current_position()
        self.save_persistence()

    def _save_current_position(self):
        if self._pending_seek is not None:
            return   # aun no se ha aplicado la posicion guardada: no la pises con un 0
        if self.current_path and self.current_kind in ("video", "audio"):
            pos = self.media_player.position()
            dur = self.media_player.duration()
            self.history.pop(self.current_path, None)
            if pos > RESUME_MIN_MS and not (dur > 0 and pos > dur - RESUME_TAIL_MS):
                self.history[self.current_path] = int(pos)
            while len(self.history) > MAX_HISTORY:
                self.history.pop(next(iter(self.history)))

    def handle_media_status(self, status):
        S = QMediaPlayer.MediaStatus
        if status in (S.LoadedMedia, S.BufferedMedia) and (self._pending_seek is not None or self._pending_play):
            seek, self._pending_seek = self._pending_seek, None
            dur = self.media_player.duration()
            if seek is not None and seek > 0 and (dur <= 0 or seek < dur - (RESUME_TAIL_MS if self._resume_note else 0)):
                self.media_player.setPosition(int(seek))
                if self._resume_note:
                    self.canvas.toast(f"Continuando desde {format_time(seek)}")
            if self._pending_play:
                self._pending_play = False
                self.media_player.play()
            self._resume_note = None
        elif status == S.EndOfMedia:
            if self.current_path:
                self.history.pop(self.current_path, None)
            if self.playback_mode == "repeat_one":
                self.media_player.setPosition(0)
                self.media_player.play()
            else:
                self.play_next(auto=True)
        elif status == S.InvalidMedia:
            self.canvas.set_mode("idle")

    def handle_media_error(self, error, error_string):
        logging.error(f"Error multimedia ({self.current_path}): {error_string}")
        self.canvas.toast("No se pudo reproducir este archivo: formato no compatible o dañado.", error=True, ms=5000)
        self.statusBar().showMessage(f"Error: {error_string}", 8000)

    def toggle_play_pause(self):
        if self.current_kind == "image":
            return
        if self.current_path is None:
            paths = self.playlist.paths()
            if paths:
                self.play_path(paths[max(0, self.playlist.currentRow())])
            else:
                self.open_media_files()
            return
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.pause()
        else:
            if self.media_player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
                self.media_player.setPosition(0)
            self.media_player.play()

    def stop_playback(self):
        self._save_current_position()
        self.media_player.stop()

    def update_play_button(self, state):
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.btn_play.setIcon(icons.icon("pause" if playing else "play", self.pal["accent_text"]))
        self.btn_play.setToolTip("Pausa  (Espacio)" if playing else "Reproducir  (Espacio)")

    def skip_time(self, ms):
        if self.current_kind not in ("video", "audio"):
            return
        dur = self.media_player.duration()
        pos = self.media_player.position() + ms
        self.media_player.setPosition(max(0, min(dur - 500, pos) if dur > 0 else pos))

    def set_playback_speed(self, rate):
        self.media_player.setPlaybackRate(rate)
        self.btn_speed.setText(f"{rate:g}×")
        for a in self.speed_group.actions():
            a.setChecked(a.data() == rate)
        self.canvas.toast(f"Velocidad {rate:g}×", ms=1400)

    def cycle_playback_mode(self):
        i = MODE_CYCLE.index(self.playback_mode)
        self.playback_mode = MODE_CYCLE[(i + 1) % len(MODE_CYCLE)]
        self._update_mode_button()
        self.canvas.toast(PLAYBACK_MODES[self.playback_mode][1], ms=1600)
        logging.info(f"Modo de reproducción: {self.playback_mode}")

    def _playable_paths(self):
        return self.playlist.paths()

    def play_next(self, auto=False):
        paths = self._playable_paths()
        if not paths:
            return
        cur = paths.index(self.current_path) if self.current_path in paths else -1
        if self.playback_mode == "shuffle" and len(paths) > 1:
            choices = [p for p in paths if p != self.current_path]
            self.play_path(random.choice(choices))
            return
        nxt = cur + 1
        if nxt >= len(paths):
            if auto and self.playback_mode == "order":
                self.statusBar().showMessage("Fin de la lista.", 5000)
                return
            nxt = 0
        self.play_path(paths[nxt])

    def play_previous(self):
        if self.current_kind in ("video", "audio") and self.media_player.position() > 3000:
            self.media_player.setPosition(0)
            return
        paths = self._playable_paths()
        if not paths:
            return
        cur = paths.index(self.current_path) if self.current_path in paths else 0
        self.play_path(paths[(cur - 1) % len(paths)])

    def clear_playlist(self):
        self._save_current_position()
        self.playlist.clear()
        self.media_player.stop()
        self.media_player.setSource(QUrl())
        self.thumbs.release()
        self.current_path = None
        self.current_kind = None
        self.canvas.set_mode("idle")
        self.lbl_now.setText("Nada en reproducción")
        self.lbl_now_sub.setText(APP_BRAND)
        self.setWindowTitle(APP_NAME)
        self.save_persistence()
        self._update_fav_icon()
        self.statusBar().showMessage("Lista vaciada.", 3000)

    # ------------------------------------------------------- volumen
    def change_volume(self, value):
        self.audio_output.setVolume(value / 100.0)
        if value > 0:
            self._last_volume = value / 100.0
        self._update_volume_icon()

    def toggle_mute(self):
        if self._gaming:
            self.gaming_page.toggle_mute()
            return
        if self.vol_slider.value() > 0:
            self._last_volume = self.vol_slider.value() / 100.0
            self.vol_slider.setValue(0)
        else:
            self.vol_slider.setValue(int((self._last_volume or 0.8) * 100))

    # ------------------------------------------------------- tiempo
    def update_position(self, position):
        if not self._dragging_seek:
            dur = self.media_player.duration()
            if dur > 0:
                self.seek.blockSignals(True)
                self.seek.setValue(int(position * 1000 / dur))
                self.seek.blockSignals(False)
            self.lbl_time.setText(format_time(position))
        if self.subtitles and self.act_subs.isChecked():
            self.canvas.set_subtitle_text(self.subtitles.text_at(position))

    def update_duration(self, duration):
        self.lbl_total.setText(format_time(duration))

    def _seek_ms(self, value):
        return int(value / 1000.0 * self.media_player.duration())

    def _on_seek_pressed(self):
        if self.current_kind not in ("video", "audio"):
            return
        self._dragging_seek = True
        self._resume_after_drag = self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        if self._resume_after_drag and self.current_kind == "video":
            self.media_player.pause()

    def _on_seek_moved(self, value):
        if self.current_kind not in ("video", "audio"):
            return
        pos = self._seek_ms(value)
        self.lbl_time.setText(format_time(pos))
        self._scrub_target = pos
        if not self._scrub_timer.isActive():
            self._apply_scrub()
            self._scrub_timer.start()

    def _apply_scrub(self):
        if self._scrub_target is None:
            self._scrub_timer.stop()
            return
        self.media_player.setPosition(self._scrub_target)
        self._scrub_target = None

    def _on_seek_released(self):
        if not self._dragging_seek:
            return
        self._dragging_seek = False
        self._scrub_timer.stop()
        self._scrub_target = None
        self.media_player.setPosition(self._seek_ms(self.seek.value()))
        if self._resume_after_drag:
            self.media_player.play()

    def _on_seek_hover(self, value, x):
        dur = self.media_player.duration()
        if self.current_kind not in ("video", "audio") or dur <= 0:
            self._hide_preview()
            return
        pos = int(value / 1000.0 * dur)
        self.preview.time.setText(format_time(pos))
        want_thumb = self.current_kind == "video" and self.settings["preview_thumbnails"]
        if want_thumb:
            self.thumbs.request(self.current_path, pos)
        self.preview.show_thumb(want_thumb)
        pt = self.seek.mapTo(self, QPoint(x, 0))
        w, h = self.preview.width(), self.preview.height()
        px = max(6, min(self.width() - w - 6, pt.x() - w // 2))
        self.preview.move(px, pt.y() - h - 10)
        self.preview.show()
        self.preview.raise_()

    def _on_thumbnail(self, img):
        if self.preview.isVisible():
            self.preview.set_image(img)

    def _hide_preview(self):
        self.preview.hide()

    # ------------------------------------------------------- metadatos
    def _on_metadata(self):
        md = self.media_player.metaData()
        if self.current_kind == "audio":
            cover = md.value(QMediaMetaData.Key.CoverArtImage) or md.value(QMediaMetaData.Key.ThumbnailImage)
            if isinstance(cover, QImage) and not cover.isNull():
                self.canvas.cover = cover
            title = md.stringValue(QMediaMetaData.Key.Title)
            artist = md.stringValue(QMediaMetaData.Key.ContributingArtist) or md.stringValue(QMediaMetaData.Key.AlbumArtist)
            album = md.stringValue(QMediaMetaData.Key.AlbumTitle)
            if title:
                self.canvas.title = title
                self.lbl_now.setText(title)
            sub = "  ·  ".join(x for x in (artist, album) if x)
            if sub:
                self.canvas.subtitle = sub
                self.lbl_now_sub.setText(sub)
            self.canvas.update()
        elif self.current_kind == "video":
            res = md.value(QMediaMetaData.Key.Resolution)
            if isinstance(res, QSize) and res.isValid():
                self.lbl_now_sub.setText(f"Vídeo  ·  {res.width()} × {res.height()}")

    # ------------------------------------------------------- subtitulos
    def toggle_subtitles(self):
        sender = self.sender()
        if sender is self.btn_cc:
            self.act_subs.setChecked(self.btn_cc.isChecked())
        on = self.act_subs.isChecked()
        self.btn_cc.setChecked(on)
        self.settings["show_subtitles"] = on
        if on:
            self.canvas.set_subtitle_text(self.subtitles.text_at(self.media_player.position()) if self.subtitles else "")
            self.canvas.toast("Subtítulos activados" if self.subtitles else "Subtítulos activados (este archivo no tiene)",
                              ms=1600)
        else:
            self.canvas.set_subtitle_text("")
            self.canvas.toast("Subtítulos desactivados", ms=1600)

    def load_subtitle_dialog(self):
        start = os.path.dirname(self.current_path) if self.current_path else ""
        path, _ = QFileDialog.getOpenFileName(self, "Cargar subtítulos", start, "Subtítulos SRT (*.srt)")
        if path:
            self.subtitles = load_srt(path)
            self.act_subs.setChecked(True)
            self.btn_cc.setChecked(True)
            self.canvas.toast(f"{len(self.subtitles)} líneas de subtítulos cargadas")

    # ------------------------------------------------------- capturas
    def take_screenshot(self):
        img = self.canvas.grab_frame()
        if img.isNull():
            self.canvas.toast("No hay ningún fotograma que capturar.", error=True)
            return
        folder = self.settings["capture_folder"] or default_capture_folder()
        stem = os.path.splitext(os.path.basename(self.current_path or "captura"))[0]
        stamp = format_time(self.media_player.position()).replace(":", "-") if self.current_kind == "video" else ""
        base = f"{stem}_{stamp}" if stamp else stem
        try:
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, f"{base}.png")
            n = 2
            while os.path.exists(path):
                path = os.path.join(folder, f"{base}_{n}.png")
                n += 1
            if not img.save(path, "PNG"):
                raise OSError("no se pudo escribir el archivo")
        except OSError as e:
            logging.error(f"Error guardando la captura en {folder}: {e}")
            self.canvas.toast("No se pudo guardar la captura: revisa la carpeta en Configuración.", error=True, ms=4500)
            return
        self.canvas.toast(f"Captura guardada  ·  {img.width()} × {img.height()}")
        self.statusBar().showMessage(f"Captura guardada en {path}", 8000)
        logging.info(f"Captura guardada: {path}")

    def open_capture_folder(self):
        folder = self.settings["capture_folder"] or default_capture_folder()
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    # ------------------------------------------------------- favoritos y escenas
    def add_to_favorites(self):
        if not self.current_path:
            self.canvas.toast("Primero reproduce algo.", error=True)
            return
        row = self.favorites.row_of(self.current_path)
        if row >= 0:
            self.favorites.takeItem(row)
            self.canvas.toast("Quitado de favoritos", ms=1500)
        else:
            self.favorites.add_path(self.current_path)
            self.canvas.toast("Añadido a favoritos", ms=1500)
        self._update_fav_icon()
        self._mark_current_item()
        self.save_persistence()

    def _remove_selected(self, lst):
        for it in lst.selectedItems():
            lst.takeItem(lst.row(it))
        self._update_fav_icon()
        self.save_persistence()

    def add_bookmark(self):
        if not self.current_path or self.current_kind not in ("video", "audio"):
            self.canvas.toast("Reproduce un vídeo o audio para marcar una escena.", error=True)
            return
        pos = self.media_player.position()
        key = f"{os.path.basename(self.current_path)}  [{format_time(pos)}]"
        if key in self.bookmarks:
            self.canvas.toast("Esa escena ya estaba marcada.", ms=1500)
            return
        self.bookmarks[key] = {"path": self.current_path, "position": int(pos)}
        it = QListWidgetItem(key)
        it.setData(PATH_ROLE, key)
        it.setToolTip(self.current_path)
        self.scenes.addItem(it)
        self.save_persistence()
        self.canvas.toast(f"Escena marcada en {format_time(pos)}", ms=1600)
        logging.info(f"Escena marcada: {key}")

    def remove_bookmarks(self):
        for it in self.scenes.selectedItems():
            self.bookmarks.pop(it.data(PATH_ROLE), None)
            self.scenes.takeItem(self.scenes.row(it))
        self.save_persistence()

    def jump_to_bookmark(self, item):
        data = self.bookmarks.get(item.data(PATH_ROLE))
        if not isinstance(data, dict):
            return
        path, pos = data.get("path"), int(data.get("position", 0))
        if path == self.current_path and self.media_player.mediaStatus() not in (
                QMediaPlayer.MediaStatus.NoMedia, QMediaPlayer.MediaStatus.InvalidMedia):
            self.media_player.setPosition(pos)
            self.media_player.play()
        else:
            self.play_path(path, seek_to=pos)

    # ------------------------------------------------------- menu de las listas
    def _list_menu(self, lst, pos):
        item = lst.itemAt(pos)
        if not item:
            return
        path = item.data(PATH_ROLE)
        menu = QMenu(self)
        menu.addAction(icons.icon("play", self.pal["text"]), "Reproducir").triggered.connect(lambda: self.play_path(path))
        if lst is not self.favorites:
            menu.addAction(icons.icon("star", self.pal["text"]), "Añadir a favoritos").triggered.connect(
                lambda: self._add_fav_path(path))
        if lst is not self.playlist:
            menu.addAction(icons.icon("add", self.pal["text"]), "Añadir a la lista").triggered.connect(
                lambda: self.add_paths([path]))
        menu.addAction(icons.icon("folder", self.pal["text"]), "Mostrar en el Explorador").triggered.connect(
            lambda: self.reveal_in_explorer(path))
        menu.addSeparator()
        menu.addAction(icons.icon("close", self.pal["text"]), "Quitar de esta lista").triggered.connect(
            lambda: self._remove_selected(lst))
        menu.exec(lst.viewport().mapToGlobal(pos))

    def _add_fav_path(self, path):
        if self.favorites.row_of(path) < 0:
            self.favorites.add_path(path)
            self.save_persistence()
            self._update_fav_icon()
            self._mark_current_item()

    def reveal_in_explorer(self, path):
        if path and os.path.exists(path):
            import subprocess
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])

    # ------------------------------------------------------- pantalla completa
    # ------------------------------------------------------- Gaming Mode
    def toggle_gaming_mode(self):
        if self._gaming:
            self.exit_gaming_mode()
        else:
            self.enter_gaming_mode()

    def enter_gaming_mode(self):
        if self._gaming:
            return
        if self._fs:
            self.exit_fullscreen()
        self._gaming = True
        self._gaming_was_maximized = self.isMaximized()
        self._gaming_resume = self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        if self._gaming_resume:
            self.media_player.pause()
        self._save_current_position()
        self.preview.hide()
        self.menuBar().hide()
        self.statusBar().hide()
        # Solo siguen activos los atajos que tienen sentido jugando
        keep = {self.act_gaming, self.act_fullscreen, self.act_mute, self.act_quit}
        for a in self._menu_actions:
            a.setEnabled(a in keep)
        self.view_stack.setCurrentWidget(self.gaming_page)
        self.gaming_page.start()
        logging.info("Gaming Mode activado.")

    def exit_gaming_mode(self):
        if not self._gaming:
            return
        self.gaming_page.stop()
        self._gaming = False
        if self.isFullScreen():
            if self._gaming_was_maximized:
                self.showMaximized()
            else:
                self.showNormal()
        for a in self._menu_actions:
            a.setEnabled(True)
        self.view_stack.setCurrentWidget(self.normal_view)
        self.menuBar().show()
        self.statusBar().show()
        self.statusBar().showMessage("Has vuelto del Gaming Mode.", 3000)
        logging.info("Gaming Mode desactivado.")

    def _gaming_fullscreen(self, on):
        if on and not self.isFullScreen():
            self._gaming_was_maximized = self.isMaximized()
            self.showFullScreen()
        elif not on and self.isFullScreen():
            if self._gaming_was_maximized:
                self.showMaximized()
            else:
                self.showNormal()
        self.gaming_page.set_fullscreen_mode(on)

    def toggle_fullscreen(self):
        if self._gaming:
            self._gaming_fullscreen(not self.isFullScreen())
            return
        if self._fs:
            self.exit_fullscreen()
        else:
            self.enter_fullscreen()

    def enter_fullscreen(self):
        if self._fs:
            return
        self._fs = True
        self._fs_was_maximized = self.isMaximized()
        self.menuBar().hide()
        self.header.hide()
        self.update_banner_was_visible = self.update_banner.isVisible()
        self.update_banner.hide()
        self.statusBar().hide()
        self._splitter_sizes = self.splitter.sizes()
        # Los paneles pasan a flotar sobre el video
        for w in (self.sidebar, self.control_bar):
            w.setParent(self.stage)
            w.setProperty("floating", True)
            w.style().unpolish(w)
            w.style().polish(w)
            w.hide()
        self.sidebar.setFixedWidth(360)
        self.showFullScreen()
        self._fs_last_move = time.monotonic()
        self._fs_last_cursor = QCursor.pos()
        self._fs_timer.start()
        self._update_fullscreen_icon()
        QTimer.singleShot(50, lambda: self._show_panel(self.control_bar, True))
        logging.info("Pantalla completa.")

    def exit_fullscreen(self):
        if self._gaming:
            if self.isFullScreen():
                self._gaming_fullscreen(False)
            return
        if not self._fs:
            return
        self._fs = False
        self._fs_timer.stop()
        self.canvas.unsetCursor()
        self.canvas.bottom_inset = 0
        for anim in ("_anim_control_bar", "_anim_sidebar"):
            a = getattr(self, anim, None)
            if a is not None:
                a.stop()
        for w in (self.sidebar, self.control_bar):
            w.setProperty("floating", False)
            w.style().unpolish(w)
            w.style().polish(w)
        self.sidebar.setMinimumWidth(300)
        self.sidebar.setMaximumWidth(16777215)
        self.splitter.insertWidget(0, self.sidebar)
        self.sidebar.show()
        self.main_layout.addWidget(self.control_bar)
        self.control_bar.show()
        if getattr(self, "_splitter_sizes", None):
            self.splitter.setSizes(self._splitter_sizes)
        self.menuBar().show()
        self.header.show()
        if getattr(self, "update_banner_was_visible", False):
            self.update_banner.show()
        self.statusBar().show()
        if self._fs_was_maximized:
            self.showMaximized()
        else:
            self.showNormal()
        self._update_fullscreen_icon()
        logging.info("Fin de pantalla completa.")

    def _panel_rect(self, w, shown):
        r = self.stage.rect()
        if w is self.control_bar:
            h = self.control_bar.sizeHint().height()
            return QRect(0, r.height() - h if shown else r.height(), r.width(), h)
        width = self.sidebar.width()
        return QRect(0 if shown else -width, 0, width, r.height())

    def _show_panel(self, w, show):
        if not self._fs:
            return
        attr = "_anim_control_bar" if w is self.control_bar else "_anim_sidebar"
        target_state = "_target_" + attr
        anim = getattr(self, attr, None)
        running = anim is not None and anim.state() == QPropertyAnimation.State.Running
        # Ya esta (o va camino de estar) en el estado pedido: no reiniciar la animacion
        if getattr(self, target_state, None) == show and (running or w.isVisible() == show):
            return
        setattr(self, target_state, show)
        if anim is not None:
            anim.stop()
        if show:
            if not w.isVisible():
                w.setGeometry(self._panel_rect(w, False))
            w.show()
            w.raise_()
        anim = QPropertyAnimation(w, b"geometry", self)
        anim.setDuration(200)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.setStartValue(w.geometry())
        anim.setEndValue(self._panel_rect(w, show))
        if not show:
            anim.finished.connect(w.hide)
        anim.start()
        setattr(self, attr, anim)
        if w is self.control_bar:
            self.canvas.bottom_inset = self.control_bar.sizeHint().height() if show else 0
            self.canvas.update()

    def _fullscreen_tick(self):
        if not self._fs:
            return
        pos = QCursor.pos()
        local = self.stage.mapFromGlobal(pos)
        moved = pos != self._fs_last_cursor
        self._fs_last_cursor = pos
        now = time.monotonic()
        over_bar = self.control_bar.isVisible() and self.control_bar.geometry().contains(local)
        over_side = self.sidebar.isVisible() and self.sidebar.geometry().contains(local)
        if moved:
            self._fs_last_move = now
            self.canvas.unsetCursor()
            self._show_panel(self.control_bar, True)
            if local.x() <= 24:
                self._show_panel(self.sidebar, True)
        idle = now - self._fs_last_move
        if idle > 2.5 and not over_bar and not over_side and not self.preview.isVisible():
            self._show_panel(self.control_bar, False)
            self._show_panel(self.sidebar, False)
            self.canvas.setCursor(Qt.CursorShape.BlankCursor)
        elif self.sidebar.isVisible() and not over_side and local.x() > self.sidebar.width() + 60 and idle > 0.8:
            self._show_panel(self.sidebar, False)

    def eventFilter(self, obj, event):
        if obj is self.stage and event.type() == QEvent.Type.Resize and self._fs:
            for w in (self.control_bar, self.sidebar):
                if w.isVisible():
                    w.setGeometry(self._panel_rect(w, True))
        return super().eventFilter(obj, event)

    # ------------------------------------------------------- dialogos
    def show_media_info(self):
        if not self.current_path:
            self.canvas.toast("No hay ningún archivo abierto.", error=True)
            return
        fi = QFileInfo(self.current_path)
        md = self.media_player.metaData()
        rows = [("Archivo", fi.fileName()), ("Carpeta", fi.absolutePath()),
                ("Tamaño", f"{fi.size() / 1048576:.2f} MB")]
        if self.current_kind == "image":
            img = self.canvas.grab_frame()
            rows.append(("Dimensiones", f"{img.width()} × {img.height()} px"))
        else:
            rows.append(("Duración", format_time(self.media_player.duration())))
            res = md.value(QMediaMetaData.Key.Resolution)
            if isinstance(res, QSize) and res.isValid():
                rows.append(("Resolución", f"{res.width()} × {res.height()}"))
            fps = md.value(QMediaMetaData.Key.VideoFrameRate)
            if fps:
                rows.append(("Fotogramas", f"{float(fps):.3g} fps"))
            try:
                vc = md.value(QMediaMetaData.Key.VideoCodec)
                if vc is not None and self.current_kind == "video":
                    rows.append(("Códec de vídeo", QMediaFormat.videoCodecName(vc)))
                ac = md.value(QMediaMetaData.Key.AudioCodec)
                if ac is not None:
                    rows.append(("Códec de audio", QMediaFormat.audioCodecName(ac)))
            except Exception:
                pass
            for key, label in ((QMediaMetaData.Key.Title, "Título"), (QMediaMetaData.Key.ContributingArtist, "Artista"),
                               (QMediaMetaData.Key.AlbumTitle, "Álbum")):
                v = md.stringValue(key)
                if v:
                    rows.append((label, v))
            if self.subtitles:
                rows.append(("Subtítulos", f"{len(self.subtitles)} líneas"))
        if fi.lastModified().isValid():
            rows.append(("Modificado", fi.lastModified().toString("dd/MM/yyyy HH:mm")))

        dlg = QDialog(self)
        dlg.setWindowTitle("Información del archivo")
        dlg.setMinimumWidth(500)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        title = QLabel(fi.fileName())
        title.setObjectName("DialogTitle")
        title.setWordWrap(True)
        lay.addWidget(title)
        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(8)
        for k, v in rows:
            lk = QLabel(k)
            lk.setStyleSheet(f"color: {self.pal['muted']};")
            lv = QLabel(v)
            lv.setWordWrap(True)
            lv.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow(lk, lv)
        lay.addLayout(form)
        row = QHBoxLayout()
        row.addStretch()
        b_show = QPushButton("Mostrar en el Explorador")
        b_show.clicked.connect(lambda: self.reveal_in_explorer(self.current_path))
        b_close = QPushButton("Cerrar")
        b_close.setObjectName("Primary")
        b_close.clicked.connect(dlg.accept)
        row.addWidget(b_show)
        row.addWidget(b_close)
        lay.addLayout(row)
        dlg.exec()

    def open_settings_dialog(self):
        dlg = SettingsDialog(self, self.settings)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            theme_changed = dlg.settings["theme"] != self.settings["theme"]
            self.settings.update(dlg.settings)
            self.save_settings()
            if theme_changed:
                self.apply_theme(self.settings["theme"])
            self.canvas.toast("Configuración guardada", ms=1500)

    def show_about_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Acerca de {APP_NAME}")
        dlg.setFixedWidth(470)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(26, 24, 26, 20)
        lay.setSpacing(10)
        top = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(self.app_icon.pixmap(128, 128).scaled(
            64, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        top.addWidget(logo)
        txt = QLabel(f"<div style='font-size:18px; font-weight:700;'>{APP_NAME}</div>"
                     f"<div style='color:{self.pal['muted']};'>Versión {APP_VERSION}  ·  {APP_BRAND}</div>")
        top.addWidget(txt, 1)
        lay.addLayout(top)
        body = QLabel(
            f"<p>Desarrollado por <b>{APP_AUTHOR}</b>.</p>"
            "<p><b>Novedades de la 2.0: Gaming Mode</b></p>"
            "<ul style='margin-left:-20px;'>"
            "<li>Juega en el PC con tu consola y una capturadora, con muy poco retraso.</li>"
            "<li>Galope Frame Generation (propia de Ponyta) y AMD FSR 3: de 30 a 60 fps.</li>"
            "<li>Reescalado con NVIDIA DLSS, RTX Video Super Resolution o AMD FSR.</li>"
            "<li>Panel opcional de rendimiento y temperaturas.</li>"
            "</ul>"
            "<p><b>Tecnología de terceros</b></p>"
            f"<p style='color:{self.pal['muted']};'>"
            "Usa NVIDIA DLSS (NVIDIA DLSS SDK) y AMD FidelityFX Super Resolution 3 y 1 "
            "(AMD FidelityFX SDK), repartidos sin modificar bajo las licencias de sus dueños. "
            "NVIDIA, GeForce RTX y NVIDIA DLSS son marcas de NVIDIA Corporation. "
            "AMD, FidelityFX y FSR son marcas de Advanced Micro Devices, Inc. "
            "Ponyta no está afiliado a NVIDIA ni a AMD.<br>"
            f"<a style='color:{self.pal['accent']};' href='{licenses_url()}'>Licencias y créditos</a></p>"
            f"<p style='color:{self.pal['muted']};'>Software libre bajo licencia GPL-3.0.<br>"
            f"<a style='color:{self.pal['accent']};' href='https://github.com/{GITHUB_REPO}'>github.com/{GITHUB_REPO}</a></p>")
        body.setWordWrap(True)
        body.setOpenExternalLinks(True)
        lay.addWidget(body)
        row = QHBoxLayout()
        row.addStretch()
        b = QPushButton("Cerrar")
        b.setObjectName("Primary")
        b.clicked.connect(dlg.accept)
        row.addWidget(b)
        lay.addLayout(row)
        dlg.exec()

    def open_default_apps(self):
        """Abre la pagina de Windows donde se elige Ponyta para todos sus formatos de un clic."""
        if updater.install_dir():
            url = "ms-settings:defaultapps?registeredAppMachine=Ponyta%20Media%20Player"
            self.canvas.toast("En Windows pulsa «Establecer como predeterminado» arriba del todo.", ms=6000)
        else:
            url = "ms-settings:defaultapps"
            self.canvas.toast("La versión portable no se registra en Windows: usa el instalador.", error=True, ms=5000)
        QDesktopServices.openUrl(QUrl(url))

    def check_default_player(self, exe_path=None, ask=True):
        """Al abrir: lo que abria un Ponyta anterior pasa a esta version sin preguntar;
        si los archivos se abren con otro programa, pregunta una vez por version."""
        if exe_path is None:
            if not updater.install_dir():
                return None  # la version portable no se registra en Windows
            exe_path = sys.executable
        try:
            result = defaults.check_defaults(MEDIA_EXTS - {".ts"}, exe_path)
        except Exception as e:
            logging.warning(f"No se pudo revisar el reproductor predeterminado: {e}")
            return None
        if result["redirected"]:
            self.canvas.toast("Los archivos que abría la versión anterior ahora se abren con esta.", ms=4500)
        if (ask and result["other"] and self.settings["ask_default_player"]
                and self.settings["default_player_asked"] != APP_VERSION):
            self.settings["default_player_asked"] = APP_VERSION
            self.save_settings()
            self.ask_default_player(result["other"])
        return result

    def ask_default_player(self, exts):
        dlg = QDialog(self)
        dlg.setWindowTitle(APP_NAME)
        dlg.setFixedWidth(460)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(26, 22, 26, 18)
        lay.setSpacing(12)
        kinds = [name for name, group in (("vídeos", VIDEO_EXTS), ("música", AUDIO_EXTS), ("imágenes", IMAGE_EXTS))
                 if group & set(exts)]
        what = ", ".join(kinds[:-1]) + (" y " if len(kinds) > 1 else "") + kinds[-1]
        txt = QLabel(f"<div style='font-size:16px; font-weight:700;'>¿Abrir tus archivos con Ponyta?</div>"
                     f"<p>Ahora mismo tus {what} se abren con otro programa. Windows te deja "
                     f"elegir Ponyta para todos de un clic: pulsa <b>Establecer como predeterminado</b> "
                     f"en la página que se abre.</p>")
        txt.setWordWrap(True)
        lay.addWidget(txt)
        never = QCheckBox("No volver a preguntar")
        lay.addWidget(never)
        row = QHBoxLayout()
        row.addStretch()
        later = QPushButton("Ahora no")
        later.clicked.connect(dlg.reject)
        row.addWidget(later)
        yes = QPushButton("Elegir Ponyta")
        yes.setObjectName("Primary")
        yes.setDefault(True)
        yes.clicked.connect(dlg.accept)
        row.addWidget(yes)
        lay.addLayout(row)
        accepted = dlg.exec() == QDialog.DialogCode.Accepted
        if never.isChecked():
            self.settings["ask_default_player"] = False
            self.save_settings()
        if accepted:
            self.open_default_apps()

    def open_files_from_other_instance(self, paths):
        """Archivos abiertos con doble clic mientras Ponyta ya estaba abierto."""
        files = [p for p in paths if os.path.exists(p)]
        if files:
            self.add_paths(files, play_first=True)
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    # ------------------------------------------------------- actualizaciones
    def check_updates_manually(self):
        self._manual_update_check = True
        self.statusBar().showMessage("Buscando actualizaciones…")
        self.updates.check()

    def _on_update_available(self, info):
        self._manual_update_check = False
        self._update_info = info
        can_install = bool(info.get("installer")) and updater.install_dir() is not None
        self.update_banner.show_available(info["version"], can_install)
        notes = info.get("notes", "").strip()
        self.update_banner.setToolTip(notes[:900] if notes else "")
        self.statusBar().showMessage(f"Nueva versión disponible: {info['version']}", 8000)
        logging.info(f"Actualización disponible: {info['tag']}")

    def _on_up_to_date(self, tag):
        if self._manual_update_check:
            self._manual_update_check = False
            self.statusBar().clearMessage()
            self.canvas.toast(f"Tienes la última versión ({APP_VERSION}).")

    def _on_update_failed(self, msg):
        logging.warning(f"No se pudo comprobar si hay actualizaciones: {msg}")
        if self._manual_update_check:
            self._manual_update_check = False
            self.statusBar().clearMessage()
            self.canvas.toast("No se pudo conectar con GitHub para buscar actualizaciones.", error=True, ms=4000)

    def _open_release_page(self):
        if self._update_info:
            QDesktopServices.openUrl(QUrl(self._update_info["page"]))

    def _start_update(self):
        info = self._update_info
        if not info:
            return
        if not info.get("installer") or updater.install_dir() is None:
            # Version portable o ejecutando el codigo: se abre la pagina de descarga
            self._open_release_page()
            return
        dest = os.path.join(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.TempLocation),
                            "PonytaMediaPlayerUpdate")
        self.update_banner.show_progress(0, info["installer"].get("size", 0))
        logging.info(f"Descargando {info['installer']['url']}")
        self.downloader.start(info["installer"], dest)

    def _on_update_downloaded(self, path):
        logging.info(f"Actualización descargada y verificada: {path}")
        if os.environ.get("PONYTA_UPDATE_DRYRUN"):
            self.update_banner.show_message(f"Prueba: descargado y verificado en {path}")
            return
        self.update_banner.show_message("Instalando la actualización… Ponyta se reiniciará en unos segundos.")
        QApplication.processEvents()
        try:
            updater.launch_installer(path, updater.install_dir())
        except OSError as e:
            logging.warning(f"Instalación cancelada o fallida: {e}")
            self.update_banner.show_message("La instalación se canceló.", retry=True)
            return
        self.close()

    def _on_update_download_failed(self, msg):
        logging.error(f"Fallo al descargar la actualización: {msg}")
        self.update_banner.show_message("No se pudo descargar la actualización.", retry=True)

    # ------------------------------------------------------- teclado y cierre
    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key.Key_Up:
            self.vol_slider.setValue(min(100, self.vol_slider.value() + 5))
        elif k == Qt.Key.Key_Down:
            self.vol_slider.setValue(max(0, self.vol_slider.value() - 5))
        elif k == Qt.Key.Key_Delete and self.playlist.hasFocus():
            self._remove_selected(self.playlist)
        else:
            super().keyPressEvent(e)

    def closeEvent(self, event):
        if self._gaming:
            self.exit_gaming_mode()
        if self._fs:
            self.exit_fullscreen()
        self._save_current_position()
        self.save_persistence()
        self.save_settings()
        self.downloader.cancel()
        logging.info(f"{APP_NAME} cerrado.")
        event.accept()


def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except Exception:
            pass
    app = QApplication(sys.argv)
    selftest = bool(os.environ.get("PONYTA_SELFTEST"))

    # Una sola ventana: si Ponyta ya esta abierto, se le pasan los archivos y se sale
    files = [os.path.abspath(a) for a in sys.argv[1:]]
    server_name = f"{APP_USER_MODEL_ID}.{os.environ.get('USERNAME', 'user')}"
    if not selftest:
        sock = QLocalSocket()
        sock.connectToServer(server_name)
        if sock.waitForConnected(400):
            sock.write(json.dumps(files).encode("utf-8"))
            sock.flush()
            sock.waitForBytesWritten(1000)
            sock.disconnectFromServer()
            return
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(APP_BRAND)
    app.setStyle("Fusion")
    app.setWindowIcon(load_app_icon())
    window = PonytaWindow(files, check_updates=not selftest)
    window.show()
    if not selftest:
        QLocalServer.removeServer(server_name)
        server = QLocalServer(window)
        server.listen(server_name)

        def on_connection():
            conn = server.nextPendingConnection()
            if conn is None:
                return
            buf = bytearray()

            def read():
                buf.extend(bytes(conn.readAll()))

            def done():
                read()
                try:
                    paths = json.loads(buf.decode("utf-8") or "[]")
                except ValueError:
                    paths = []
                window.open_files_from_other_instance([p for p in paths if isinstance(p, str)])
                conn.deleteLater()
            conn.readyRead.connect(read)
            conn.disconnected.connect(done)
        server.newConnection.connect(on_connection)
    if selftest:
        # Lo usa la compilacion automatica: comprueba que el .exe arranca y que el motor
        # multimedia empaquetado abre el archivo de prueba que recibe como argumento.
        def finish():
            ok = window.media_player.duration() > 0 if window.current_path else True
            engine = gaming_ui.gaming.Engine()   # el motor del Gaming Mode tiene que venir empaquetado
            logging.info(f"SELFTEST motor Gaming Mode: {'disponible' if engine.available else engine.error}")
            ok = ok and engine.available
            logging.info(f"SELFTEST {'OK' if ok else 'FALLO'} (duracion={window.media_player.duration()} ms)")
            window.close()
            app.exit(0 if ok else 3)
        QTimer.singleShot(6000, finish)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
