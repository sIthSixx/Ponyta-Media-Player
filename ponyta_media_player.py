# ponyta_provit_v1_stable_final.py
#
# Ponyta Provit v1.0 Stable — Media Suite Comercial
# Desarrollado por: César Neftalí Ureña
# Quimera Studio
#
# Requisitos:
# pip install PySide6

import sys
import os
import json
import logging
import random
from PySide6.QtCore import Qt, QUrl, QTimer, QFileInfo, QRect, QPoint, QSize, QPropertyAnimation, QEvent
from PySide6.QtGui import QColor, QFont, QPixmap, QKeySequence, QImage, QIcon, QCursor
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QFrame, QLabel, QPushButton, QSlider, QFileDialog, QStackedLayout,
    QListWidget, QSplitter, QMenuBar, QMenu, QMessageBox, QDialog, QFormLayout,
    QTabWidget, QCheckBox, QComboBox, QLineEdit
)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget

import os

# ==============================================================================
# CONFIGURACIÓN DE LOGS Y ARCHIVOS DE PERSISTENCIA (Rutas Seguras en AppData)
# ==============================================================================
app_data_dir = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'QuimeraStudio', 'PonytaMediaPlayer')
os.makedirs(app_data_dir, exist_ok=True)

# Configurar el logging en la ruta segura
log_path = os.path.join(app_data_dir, 'ponyta.log')
logging.basicConfig(
    filename=log_path,
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    encoding='utf-8'
)

# Archivos de persistencia protegidos en AppData del usuario
PLAYLIST_FILE = os.path.join(app_data_dir, "ponyta_playlist_v1.json")
HISTORY_FILE = os.path.join(app_data_dir, "ponyta_history_v1.json")
BOOKMARKS_FILE = os.path.join(app_data_dir, "ponyta_bookmarks_v1.json")
FAVORITES_FILE = os.path.join(app_data_dir, "ponyta_favorites_v1.json")
RECENTS_FILE = os.path.join(app_data_dir, "ponyta_recents_v1.json")
SETTINGS_FILE = os.path.join(app_data_dir, "settings.json")


# ==============================================================================
# PARSER DE SUBTÍTULOS SRT
# ==============================================================================
def parse_time_to_ms(time_str):
    try:
        parts = time_str.replace(',', '.').split(':')
        hours = int(parts[0])
        minutes = int(parts[1])
        sec_parts = parts[2].split('.')
        seconds = int(sec_parts[0])
        milliseconds = int(sec_parts[1]) if len(sec_parts) > 1 else 0
        return (hours * 3600 + minutes * 60 + seconds) * 1000 + milliseconds
    except Exception:
        return 0


def load_srt_file(file_path):
    subtitles = []
    if not os.path.exists(file_path):
        return subtitles
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        blocks = content.strip().split('\n\n')
        for block in blocks:
            lines = block.strip().split('\n')
            if len(lines) >= 3:
                time_line = lines[1]
                if '-->' in time_line:
                    start_str, end_str = time_line.split('-->')
                    start_ms = parse_time_to_ms(start_str.strip())
                    end_ms = parse_time_to_ms(end_str.strip())
                    text = '<br>'.join(lines[2:])
                    subtitles.append((start_ms, end_ms, text))
        logging.info(f"Subtítulos SRT cargados correctamente: {file_path}")
    except Exception as e:
        logging.error(f"Error al analizar archivo SRT {file_path}: {e}")
    return subtitles


# ==============================================================================
# VENTANA DE CONFIGURACIÓN AVANZADA
# ==============================================================================
class SettingsDialog(QDialog):
    def __init__(self, parent=None, current_settings=None):
        super().__init__(parent)
        self.setWindowTitle("Configuración — Quimera Studio")
        self.resize(440, 300)
        self.settings = current_settings or {}

        layout = QFormLayout(self)

        self.vol_spin = QSlider(Qt.Horizontal)
        self.vol_spin.setRange(0, 100)
        self.vol_spin.setValue(int(self.settings.get("default_volume", 0.8) * 100))
        layout.addRow("Volumen inicial (%):", self.vol_spin)

        self.folder_input = QLineEdit(self.settings.get("capture_folder", "Screenshots"))
        btn_browse = QPushButton("Explorar...")
        btn_browse.clicked.connect(self.browse_folder)

        folder_layout = QHBoxLayout()
        folder_layout.addWidget(self.folder_input)
        folder_layout.addWidget(btn_browse)
        layout.addRow("Carpeta de capturas:", folder_layout)

        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["Oscuro Industrial (Quimera)", "OLED Absoluto"])
        self.theme_combo.setCurrentText(self.settings.get("theme", "Oscuro Industrial (Quimera)"))
        layout.addRow("Tema visual:", self.theme_combo)

        self.auto_play_check = QCheckBox("Reproducir automáticamente al abrir archivos")
        self.auto_play_check.setChecked(self.settings.get("auto_play", True))
        layout.addRow("", self.auto_play_check)

        btn_box = QHBoxLayout()
        btn_save = QPushButton("Guardar")
        btn_save.clicked.connect(self.save_and_accept)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_box.addWidget(btn_save)
        btn_box.addWidget(btn_cancel)

        layout.addRow(btn_box)

    def browse_folder(self):
        dir_path = QFileDialog.getExistingDirectory(self, "Seleccionar Carpeta de Capturas")
        if dir_path:
            self.folder_input.setText(dir_path)

    def save_and_accept(self):
        self.settings["default_volume"] = self.vol_spin.value() / 100.0
        self.settings["capture_folder"] = self.folder_input.text()
        self.settings["theme"] = self.theme_combo.currentText()
        self.settings["auto_play"] = self.auto_play_check.isChecked()
        self.accept()


# ==============================================================================
# ESTILO VISUAL QUIMERA STUDIO STABLE v1.0
# ==============================================================================
QUIMERA_STABLE_THEME = """
    QMainWindow, QWidget {
        background-color: #0d0d0f;
        color: #e4e4e7;
        font-family: 'Segoe UI', -apple-system, sans-serif;
        font-size: 11px;
    }
    QMenuBar {
        background-color: #141417;
        color: #a1a1aa;
        border-bottom: 1px solid #27272a;
        padding: 4px;
    }
    QMenuBar::item {
        background: transparent;
        padding: 4px 10px;
        border-radius: 3px;
    }
    QMenuBar::item:selected {
        background-color: #27272b;
        color: #ffffff;
    }
    QMenu {
        background-color: #141417;
        color: #e4e4e7;
        border: 1px solid #27272a;
    }
    QMenu::item {
        padding: 6px 22px;
    }
    QMenu::item:selected {
        background-color: #007acc;
        color: white;
    }
    QFrame#TopHeader {
        background-color: #111114;
        border-bottom: 1px solid #27272a;
    }
    QFrame#ControlBar {
        background-color: #111114;
        border-top: 1px solid #27272a;
    }
    QPushButton {
        background-color: #222226;
        color: #f4f4f5;
        border: 1px solid #3f3f46;
        border-radius: 4px;
        padding: 5px 12px;
        font-weight: 500;
    }
    QPushButton:hover {
        background-color: #2d2d33;
        border-color: #007acc;
    }
    QPushButton:pressed {
        background-color: #007acc;
        color: white;
    }
    QPushButton#PlayButton {
        background-color: #007acc;
        border-color: #0098ff;
        font-weight: bold;
    }
    QPushButton#MuteButton {
        background-color: #1a1a1e;
        border: 1px solid #3f3f46;
        padding: 4px 8px;
    }
    QListWidget {
        background-color: #08080a;
        color: #d4d4d8;
        border: 1px solid #27272a;
        border-radius: 4px;
        padding: 4px;
    }
    QListWidget::item {
        padding: 6px;
        border-radius: 3px;
    }
    QListWidget::item:selected {
        background-color: #007acc;
        color: white;
    }
    QTabWidget::pane {
        border: 1px solid #27272a;
        background: #111114;
    }
    QTabBar::tab {
        background: #141417;
        color: #a1a1aa;
        padding: 6px 12px;
        border-top-left-radius: 3px;
        border-top-right-radius: 3px;
        border: 1px solid #27272a;
    }
    QTabBar::tab:selected {
        background: #007acc;
        color: white;
        border-color: #007acc;
    }
    QSlider::groove:horizontal {
        height: 5px;
        background: #27272a;
        border-radius: 2px;
    }
    QSlider::sub-page:horizontal {
        background: #007acc;
        border-radius: 2px;
    }
    QSlider::handle:horizontal {
        background: #fafafa;
        width: 12px;
        margin: -4px 0;
        border-radius: 6px;
    }
"""


# ==============================================================================
# VENTANA PRINCIPAL: PONYTA PROVIT v1.0 STABLE
# ==============================================================================
class PonytaProbitStableWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Ponyta Provit v1.0 Stable — Quimera Studio Media Suite")
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        # Configuración del icono de la aplicación (Barra de tareas y ventana)
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ppp.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        # Cargar ajustes y estado previo
        self.load_settings()

        # Geometría de ventana previa si existe
        geom = self.app_settings.get("window_geometry", None)
        if geom:
            self.restoreGeometry(bytes.fromhex(geom))
        else:
            self.resize(1400, 850)

        # Motor multimedia
        self.media_player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.media_player.setAudioOutput(self.audio_output)
        self.audio_output.setVolume(self.app_settings.get("default_volume", 0.8))

        self.playlist_items = []
        self.favorites_items = []
        self.recents_items = []
        self.current_index = -1
        self.is_duration_dragging = False
        self.history_data = {}
        self.bookmarks = {}
        self.subtitles = []
        self.is_muted = False
        self.previous_volume = self.audio_output.volume()

        # Modos de reproducción avanzados
        self.playback_mode = "Normal"

        self.init_ui()
        self.setup_menu_bar()
        self.setup_connections()

        self.load_persistence_data()

        # Timer para auto-ocultar paneles en pantalla completa
        self.fullscreen_hide_timer = QTimer(self)
        self.fullscreen_hide_timer.setInterval(2000)
        self.fullscreen_hide_timer.timeout.connect(self.hide_fullscreen_panels)

        logging.info("Ponyta Provit v1.0 Stable iniciado correctamente.")

        # Apertura automática por doble clic en Windows
        if len(sys.argv) > 1:
            initial_file = sys.argv[1]
            if os.path.exists(initial_file):
                self.playlist_items.append(initial_file)
                self.playlist_widget.addItem(os.path.basename(initial_file))
                self.current_index = len(self.playlist_items) - 1
                self.playlist_widget.setCurrentRow(self.current_index)
                self.media_player.setSource(QUrl.fromLocalFile(initial_file))
                self.media_player.play()
                self.btn_play_pause.setText("⏸ Pausa")
                file_info = QFileInfo(initial_file)
                self.setWindowTitle(f"Ponyta Provit v1.0 Stable — {file_info.fileName()}")

    def load_settings(self):
        self.app_settings = {
            "default_volume": 0.8,
            "capture_folder": "Screenshots",
            "theme": "Oscuro Industrial (Quimera)",
            "auto_play": True,
            "last_tab": 0
        }
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                    self.app_settings.update(json.load(f))
            except Exception as e:
                logging.error(f"Error cargando settings.json: {e}")

    def save_settings(self):
        try:
            self.app_settings["window_geometry"] = self.saveGeometry().toHex().data().decode()
            self.app_settings["last_tab"] = self.sidebar_tabs.currentIndex()
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.app_settings, f, indent=4)
        except Exception as e:
            logging.error(f"Error guardando settings.json: {e}")

    def init_ui(self):
        self.setStyleSheet(QUIMERA_STABLE_THEME)

        central_widget = QWidget()
        central_widget.setMouseTracking(True)
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Cabecera Comercial Quimera Studio
        self.top_header = QFrame()
        self.top_header.setObjectName("TopHeader")
        header_layout = QHBoxLayout(self.top_header)
        header_layout.setContentsMargins(15, 6, 15, 6)

        brand_label = QLabel(
            "🐴 <b>PONYTA PROVIT <span style='color: #007acc;'>v1.0 STABLE</span></b>  <span style='color: #71717a;'>|  Quimera Studio</span>")
        brand_label.setStyleSheet("font-size: 13px;")
        header_layout.addWidget(brand_label)
        header_layout.addStretch()

        btn_top_open = QPushButton("📁 Abrir Medios...")
        btn_top_open.clicked.connect(self.open_media_file)
        header_layout.addWidget(btn_top_open)

        main_layout.addWidget(self.top_header)

        self.splitter = QSplitter(Qt.Horizontal)

        # Panel Lateral (Tabs: Playlist, Favoritos, Marcadores, Biblioteca)
        self.sidebar_container = QWidget()
        self.sidebar_container.setMouseTracking(True)
        sidebar_layout = QVBoxLayout(self.sidebar_container)
        sidebar_layout.setContentsMargins(6, 6, 6, 6)

        self.sidebar_tabs = QTabWidget()

        # Tab 1: Playlist
        pl_container = QWidget()
        pl_layout = QVBoxLayout(pl_container)
        pl_layout.setContentsMargins(4, 4, 4, 4)
        self.playlist_widget = QListWidget()
        self.playlist_widget.itemDoubleClicked.connect(self.play_selected_playlist_item)
        pl_layout.addWidget(self.playlist_widget)

        pl_btns = QHBoxLayout()
        btn_add = QPushButton("➕ Añadir")
        btn_add.clicked.connect(self.open_media_file)
        btn_clear = QPushButton("🗑️ Limpiar")
        btn_clear.clicked.connect(self.clear_playlist)
        pl_btns.addWidget(btn_add)
        pl_btns.addWidget(btn_clear)
        pl_layout.addLayout(pl_btns)
        self.sidebar_tabs.addTab(pl_container, "📑 Playlist")

        # Tab 2: Favoritos
        fav_container = QWidget()
        fav_layout = QVBoxLayout(fav_container)
        fav_layout.setContentsMargins(4, 4, 4, 4)
        self.favorites_widget = QListWidget()
        self.favorites_widget.itemDoubleClicked.connect(self.play_selected_favorite_item)
        fav_layout.addWidget(self.favorites_widget)

        fav_btns = QHBoxLayout()
        btn_add_fav = QPushButton("⭐ Añadir Fav")
        btn_add_fav.clicked.connect(self.add_to_favorites)
        btn_del_fav = QPushButton("❌ Quitar")
        btn_del_fav.clicked.connect(self.remove_from_favorites)
        fav_btns.addWidget(btn_add_fav)
        fav_btns.addWidget(btn_del_fav)
        fav_layout.addLayout(fav_btns)
        self.sidebar_tabs.addTab(fav_container, "📌 Favoritos")

        # Tab 3: Marcadores
        bm_container = QWidget()
        bm_layout = QVBoxLayout(bm_container)
        bm_layout.setContentsMargins(4, 4, 4, 4)
        self.bookmarks_list = QListWidget()
        self.bookmarks_list.itemDoubleClicked.connect(self.jump_to_bookmark)
        bm_layout.addWidget(self.bookmarks_list)

        bm_btns = QHBoxLayout()
        btn_add_bm = QPushButton("📍 Marcar")
        btn_add_bm.clicked.connect(self.add_bookmark)
        btn_del_bm = QPushButton("❌ Borrar")
        btn_del_bm.clicked.connect(self.remove_bookmark)
        bm_btns.addWidget(btn_add_bm)
        bm_btns.addWidget(btn_del_bm)
        bm_layout.addLayout(bm_btns)

        self.sidebar_tabs.addTab(bm_container, "⭐ Escenas")

        # Tab 4: Biblioteca
        lib_container = QWidget()
        lib_layout = QVBoxLayout(lib_container)
        lib_layout.setContentsMargins(4, 4, 4, 4)
        self.library_list = QListWidget()
        self.library_list.itemDoubleClicked.connect(self.play_library_item)
        lib_layout.addWidget(self.library_list)
        btn_scan = QPushButton("📂 Escanear Carpeta...")
        btn_scan.clicked.connect(self.scan_media_folder)
        lib_layout.addWidget(btn_scan)
        self.sidebar_tabs.addTab(lib_container, "🎬 Biblioteca")

        last_tab = self.app_settings.get("last_tab", 0)
        if 0 <= last_tab < self.sidebar_tabs.count():
            self.sidebar_tabs.setCurrentIndex(last_tab)

        sidebar_layout.addWidget(self.sidebar_tabs)
        self.splitter.addWidget(self.sidebar_container)

        # Pantalla Central (Video + Overlay / Imagen / Splash)
        center_container = QWidget()
        center_container.setMouseTracking(True)
        center_layout = QVBoxLayout(center_container)
        center_layout.setContentsMargins(0, 0, 0, 0)

        self.media_stack = QStackedLayout()

        # Contenedor de Vídeo con Overlay de Subtítulos Real
        self.video_container = QWidget()
        self.video_container.setMouseTracking(True)
        video_stack_layout = QVBoxLayout(self.video_container)
        video_stack_layout.setContentsMargins(0, 0, 0, 0)

        self.video_widget = QVideoWidget()
        self.video_widget.setMouseTracking(True)
        self.video_widget.setStyleSheet("background-color: #000000;")
        self.video_widget.installEventFilter(self)
        self.media_player.setVideoOutput(self.video_widget)
        video_stack_layout.addWidget(self.video_widget)

        # Label de Subtítulos superpuesto dinámicamente
        self.subtitle_label = QLabel("", self.video_container)
        self.subtitle_label.setAlignment(Qt.AlignCenter)
        self.subtitle_label.setStyleSheet(
            "color: #ffffff; background-color: rgba(0, 0, 0, 190); "
            "font-size: 16px; font-weight: bold; border-radius: 4px; padding: 4px;"
        )
        self.subtitle_label.hide()

        self.media_stack.addWidget(self.video_container)

        # Vista de Imagen Estática
        self.image_label = QLabel("Visualizador de Imágenes — Quimera Studio")
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setStyleSheet("background-color: #000000; color: #71717a; font-size: 14px;")
        self.media_stack.addWidget(self.image_label)

        # Splash de Audio / Inicio
        self.audio_splash = QLabel("🐴 <b>Ponyta Provit v1.0 Stable</b> — Quimera Studio 🎶")
        self.audio_splash.setAlignment(Qt.AlignCenter)
        self.audio_splash.setStyleSheet("background-color: #070709; color: #a1a1aa; font-size: 15px;")
        self.media_stack.addWidget(self.audio_splash)

        center_layout.addLayout(self.media_stack)
        self.splitter.addWidget(center_container)

        self.splitter.setSizes([340, 1060])
        main_layout.addWidget(self.splitter, stretch=1)

        # Barra Inferior de Control
        self.control_bar = QFrame()
        self.control_bar.setObjectName("ControlBar")
        self.control_bar.setMouseTracking(True)
        control_layout = QVBoxLayout(self.control_bar)
        control_layout.setContentsMargins(15, 8, 15, 12)
        control_layout.setSpacing(6)

        # Línea de tiempo
        timeline_layout = QHBoxLayout()
        self.lbl_current_time = QLabel("00:00")

        self.time_slider = QSlider(Qt.Horizontal)
        self.time_slider.setRange(0, 1000)
        self.time_slider.sliderPressed.connect(self.on_slider_pressed)
        self.time_slider.sliderReleased.connect(self.on_slider_released)
        self.time_slider.sliderMoved.connect(self.on_slider_moved)

        self.lbl_total_time = QLabel("00:00")

        timeline_layout.addWidget(self.lbl_current_time)
        timeline_layout.addWidget(self.time_slider)
        timeline_layout.addWidget(self.lbl_total_time)
        control_layout.addLayout(timeline_layout)

        # Botones de Control y Volumen
        buttons_layout = QHBoxLayout()
        buttons_layout.addStretch()

        self.btn_mode = QPushButton("▶ Normal")
        self.btn_mode.setToolTip("Modo de reproducción (Normal / Repetir / Aleatorio)")
        self.btn_mode.clicked.connect(self.cycle_playback_mode)
        buttons_layout.addWidget(self.btn_mode)

        self.btn_prev = QPushButton("⏮ Anterior")
        self.btn_prev.clicked.connect(self.play_previous)
        buttons_layout.addWidget(self.btn_prev)

        self.btn_rewind = QPushButton("⏪ -5s")
        self.btn_rewind.clicked.connect(lambda: self.skip_time(-5000))
        buttons_layout.addWidget(self.btn_rewind)

        self.btn_play_pause = QPushButton("▶ Reproducir")
        self.btn_play_pause.setObjectName("PlayButton")
        self.btn_play_pause.clicked.connect(self.toggle_play_pause)
        buttons_layout.addWidget(self.btn_play_pause)

        self.btn_forward = QPushButton("+5s ⏩")
        self.btn_forward.clicked.connect(lambda: self.skip_time(5000))
        buttons_layout.addWidget(self.btn_forward)

        self.btn_next = QPushButton("Siguiente ⏭")
        self.btn_next.clicked.connect(self.play_next)
        buttons_layout.addWidget(self.btn_next)

        self.btn_screenshot = QPushButton("📷 Capturar")
        self.btn_screenshot.clicked.connect(self.take_screenshot)
        buttons_layout.addWidget(self.btn_screenshot)

        buttons_layout.addStretch()

        # Control de Volumen + Mute
        vol_layout = QHBoxLayout()
        vol_layout.setSpacing(6)

        self.btn_mute = QPushButton("🔊")
        self.btn_mute.setObjectName("MuteButton")
        self.btn_mute.setFixedWidth(32)
        self.btn_mute.clicked.connect(self.toggle_mute)

        self.vol_slider = QSlider(Qt.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(int(self.audio_output.volume() * 100))
        self.vol_slider.setFixedWidth(100)
        self.vol_slider.valueChanged.connect(self.change_volume)

        vol_layout.addWidget(self.btn_mute)
        vol_layout.addWidget(self.vol_slider)

        buttons_layout.addLayout(vol_layout)
        control_layout.addLayout(buttons_layout)

        main_layout.addWidget(self.control_bar)
        self.statusBar().showMessage("Ponyta Provit v1.0 Stable listo. Quimera Studio.")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'video_container') and hasattr(self, 'subtitle_label'):
            w = self.video_container.width()
            h = self.video_container.height()
            self.subtitle_label.setGeometry(int(w * 0.1), h - 70, int(w * 0.8), 50)

        if self.isFullScreen():
            if hasattr(self, 'control_bar') and self.control_bar.parent() == self.centralWidget():
                cb_height = self.control_bar.sizeHint().height()
                if self.control_bar.isVisible():
                    self.control_bar.setGeometry(0, self.height() - cb_height, self.width(), cb_height)
            if hasattr(self, 'sidebar_container') and self.sidebar_container.parent() == self.centralWidget():
                if self.sidebar_container.isVisible():
                    self.sidebar_container.setGeometry(0, 0, 340, self.height())

    def eventFilter(self, obj, event):
        if obj == self.video_widget and event.type() == QEvent.MouseMove:
            if self.isFullScreen():
                win_pos = self.video_widget.mapTo(self, event.pos())
                self.check_fullscreen_hover(win_pos)
        return super().eventFilter(obj, event)

    def mouseMoveEvent(self, event):
        if self.isFullScreen():
            self.check_fullscreen_hover(event.pos())
        super().mouseMoveEvent(event)

    def check_fullscreen_hover(self, pos):
        w, h = self.width(), self.height()

        # Borde inferior para la barra de control
        if pos.y() >= h - 70:
            if not self.control_bar.isVisible():
                self.show_control_bar_animated(True)
            self.fullscreen_hide_timer.start()

        # Borde izquierdo para la biblioteca/playlist
        elif pos.x() <= 50:
            if not self.sidebar_container.isVisible():
                self.show_sidebar_animated(True)
            self.fullscreen_hide_timer.start()

    def show_control_bar_animated(self, show=True):
        if not self.isFullScreen():
            return
        cb_height = self.control_bar.sizeHint().height()
        start_rect = self.control_bar.geometry()
        if show:
            target_rect = QRect(0, self.height() - cb_height, self.width(), cb_height)
            self.control_bar.show()
            self.control_bar.raise_()
        else:
            target_rect = QRect(0, self.height(), self.width(), cb_height)

        self.cb_anim = QPropertyAnimation(self.control_bar, b"geometry")
        self.cb_anim.setDuration(220)
        self.cb_anim.setStartValue(start_rect)
        self.cb_anim.setEndValue(target_rect)
        if not show:
            self.cb_anim.finished.connect(self.control_bar.hide)
        self.cb_anim.start()

    def show_sidebar_animated(self, show=True):
        if not self.isFullScreen():
            return
        sb_width = 340
        start_rect = self.sidebar_container.geometry()
        if show:
            target_rect = QRect(0, 0, sb_width, self.height())
            self.sidebar_container.show()
            self.sidebar_container.raise_()
        else:
            target_rect = QRect(-sb_width, 0, sb_width, self.height())

        self.sb_anim = QPropertyAnimation(self.sidebar_container, b"geometry")
        self.sb_anim.setDuration(220)
        self.sb_anim.setStartValue(start_rect)
        self.sb_anim.setEndValue(target_rect)
        if not show:
            self.sb_anim.finished.connect(self.sidebar_container.hide)
        self.sb_anim.start()

    def hide_fullscreen_panels(self):
        if self.isFullScreen():
            cursor_pos = QCursor.pos()
            local_cb = self.control_bar.mapFromGlobal(cursor_pos)
            local_sb = self.sidebar_container.mapFromGlobal(cursor_pos)

            # Si el cursor no está encima de ninguno de los paneles flotantes, ocultarlos
            if not self.control_bar.rect().contains(local_cb) and not self.sidebar_container.rect().contains(local_sb):
                if self.control_bar.isVisible():
                    self.show_control_bar_animated(False)
                if self.sidebar_container.isVisible():
                    self.show_sidebar_animated(False)
                self.fullscreen_hide_timer.stop()

    def setup_menu_bar(self):
        menubar = self.menuBar()

        # Menú Archivo
        file_menu = menubar.addMenu("Archivo")
        open_action = file_menu.addAction("Abrir Archivo...")
        open_action.setShortcut(QKeySequence("Ctrl+O"))
        open_action.triggered.connect(self.open_media_file)

        # Submenú Recientes
        self.recents_menu = file_menu.addMenu("Recientes")
        self.update_recents_menu()

        file_menu.addSeparator()
        info_action = file_menu.addAction("Información Multimedia...")
        info_action.setShortcut(QKeySequence("Ctrl+I"))
        info_action.triggered.connect(self.show_media_info)

        file_menu.addSeparator()
        settings_action = file_menu.addAction("Configuración...")
        settings_action.triggered.connect(self.open_settings_dialog)

        file_menu.addSeparator()
        exit_action = file_menu.addAction("Salir")
        exit_action.triggered.connect(self.close)

        # Menú Reproducción
        playback_menu = menubar.addMenu("Reproducción")
        play_action = playback_menu.addAction("Reproducir / Pausar")
        play_action.setShortcut(QKeySequence(Qt.Key_Space))
        play_action.triggered.connect(self.toggle_play_pause)

        speed_menu = playback_menu.addMenu("Velocidad")
        for rate in [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]:
            action = speed_menu.addAction(f"{rate}x")
            action.triggered.connect(lambda checked=False, r=rate: self.set_playback_speed(r))

        # Menú Subtítulos
        sub_menu = menubar.addMenu("Subtítulos")
        sub_load = sub_menu.addAction("Cargar archivo .srt...")
        sub_load.triggered.connect(self.load_subtitle_dialog)
        sub_menu.addSeparator()
        sub_off = sub_menu.addAction("Desactivar subtítulos")
        sub_off.triggered.connect(lambda: self.subtitle_label.hide())

        # Menú Vídeo
        video_menu = menubar.addMenu("Vídeo")
        fs_action = video_menu.addAction("Pantalla Completa (F / F11)")
        fs_action.setShortcut(QKeySequence("F11"))
        fs_action.triggered.connect(self.toggle_fullscreen)

        # Menú Herramientas
        tools_menu = menubar.addMenu("Herramientas")
        shot_action = tools_menu.addAction("Capturar fotograma")
        shot_action.setShortcut(QKeySequence("Ctrl+S"))
        shot_action.triggered.connect(self.take_screenshot)

        bm_menu_action = tools_menu.addAction("Añadir marcador de escena")
        bm_menu_action.setShortcut(QKeySequence("Ctrl+B"))
        bm_menu_action.triggered.connect(self.add_bookmark)

        # Menú Ayuda
        help_menu = menubar.addMenu("Ayuda")
        about_action = help_menu.addAction("Acerca de Ponyta Provit")
        about_action.triggered.connect(self.show_about_dialog)

    def setup_connections(self):
        self.media_player.positionChanged.connect(self.update_position)
        self.media_player.durationChanged.connect(self.update_duration)
        self.media_player.playbackStateChanged.connect(self.update_play_button_state)
        self.media_player.mediaStatusChanged.connect(self.handle_media_status)
        self.media_player.errorOccurred.connect(self.handle_media_error)

    # --- PANTALLA COMPLETA INTELIGENTE ---
    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.fullscreen_hide_timer.stop()
            self.showNormal()
            self.menuBar().show()
            self.top_header.show()

            # Restaurar paneles a su layout original
            self.sidebar_container.setParent(self.splitter)
            self.splitter.insertWidget(0, self.sidebar_container)
            self.sidebar_container.show()

            self.control_bar.setParent(self.centralWidget())
            self.centralWidget().layout().addWidget(self.control_bar)
            self.control_bar.show()

            logging.info("Saliendo de pantalla completa.")
        else:
            self.menuBar().hide()
            self.top_header.hide()

            # Extraer para volverse flotantes y ocultarse en pantalla completa
            self.sidebar_container.setParent(self.centralWidget())
            self.sidebar_container.hide()

            self.control_bar.setParent(self.centralWidget())
            self.control_bar.hide()

            self.showFullScreen()
            logging.info("Entrando en modo pantalla completa limpia con paneles flotantes.")

    # --- DRAG AND DROP & ARCHIVOS ---
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            file_path = url.toLocalFile()
            if file_path:
                self.add_to_playlist_and_recents(file_path)

        if self.current_index == -1 and self.playlist_items:
            self.play_playlist_index(0)

    def open_media_file(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Abrir Archivos Multimedia", "",
            "Archivos multimedia (*.mp4 *.mkv *.avi *.mov *.m4v *.ts *.webm *.flv *.wmv *.mp3 *.wav *.flac *.aac *.ogg *.png *.jpg *.jpeg *.bmp *.webp)"
        )
        if files:
            for f in files:
                self.add_to_playlist_and_recents(f)

            if self.current_index == -1:
                self.play_playlist_index(0)

    def add_to_playlist_and_recents(self, file_path):
        if file_path not in self.playlist_items:
            self.playlist_items.append(file_path)
            self.playlist_widget.addItem(os.path.basename(file_path))

        if file_path in self.recents_items:
            self.recents_items.remove(file_path)
        self.recents_items.insert(0, file_path)
        if len(self.recents_items) > 10:
            self.recents_items.pop()

        self.update_recents_menu()
        self.save_persistence_data()

    def update_recents_menu(self):
        self.recents_menu.clear()
        if not self.recents_items:
            self.recents_menu.addAction("Sin archivos recientes").setEnabled(False)
        else:
            for path in self.recents_items:
                filename = os.path.basename(path)
                action = self.recents_menu.addAction(filename)
                action.triggered.connect(lambda checked=False, p=path: self.open_recent_file(p))

    def open_recent_file(self, path):
        if os.path.exists(path):
            if path not in self.playlist_items:
                self.playlist_items.append(path)
                self.playlist_widget.addItem(os.path.basename(path))
            idx = self.playlist_items.index(path)
            self.play_playlist_index(idx)
        else:
            QMessageBox.warning(self, "Archivo no encontrado", f"El archivo ya no existe:\n{path}")
            logging.warning(f"Intento de abrir archivo reciente inexistente: {path}")

    def scan_media_folder(self):
        dir_path = QFileDialog.getExistingDirectory(self, "Seleccionar Carpeta para Biblioteca")
        if dir_path:
            valid_exts = ('.mp4', '.mkv', '.avi', '.mov', '.mp3', '.flac', '.wav')
            count = 0
            for root, _, files in os.walk(dir_path):
                for file in files:
                    if file.lower().endswith(valid_exts):
                        full_path = os.path.join(root, file)
                        if full_path not in self.playlist_items:
                            self.playlist_items.append(full_path)
                            self.playlist_widget.addItem(file)
                            self.library_list.addItem(file)
                            count += 1
            QMessageBox.information(self, "Biblioteca Escaneada", f"Se añadieron {count} archivos multimedia.")
            logging.info(f"Escaneo de biblioteca completado en {dir_path}. Archivos añadidos: {count}")
            self.save_persistence_data()

    def play_playlist_index(self, index):
        if 0 <= index < len(self.playlist_items):
            self.current_index = index
            self.playlist_widget.setCurrentRow(index)
            path = self.playlist_items[index]
            self.load_media(path)

    def play_selected_playlist_item(self, item):
        row = self.playlist_widget.row(item)
        self.play_playlist_index(row)

    def play_selected_favorite_item(self, item):
        row = self.favorites_widget.row(item)
        if 0 <= row < len(self.favorites_items):
            path = self.favorites_items[row]
            if path not in self.playlist_items:
                self.playlist_items.append(path)
                self.playlist_widget.addItem(os.path.basename(path))
            idx = self.playlist_items.index(path)
            self.play_playlist_index(idx)

    def play_library_item(self, item):
        row = self.library_list.row(item)
        if 0 <= row < len(self.playlist_items):
            self.play_playlist_index(row)

    def load_media(self, path):
        ext = path.lower()
        is_image = ext.endswith(('.png', '.jpg', '.jpeg', '.bmp', '.webp'))
        is_audio = ext.endswith(('.mp3', '.wav', '.flac', '.aac', '.ogg', '.wma'))

        self.media_player.stop()
        self.media_player.setSource(QUrl())
        self.subtitle_label.hide()
        self.subtitles = []

        srt_candidate = os.path.splitext(path)[0] + ".srt"
        if os.path.exists(srt_candidate):
            self.subtitles = load_srt_file(srt_candidate)
            self.statusBar().showMessage(f"Subtítulo cargado: {os.path.basename(srt_candidate)}")

        if is_image:
            self.media_stack.setCurrentIndex(1)
            pixmap = QPixmap(path)
            self.image_label.setPixmap(
                pixmap.scaled(self.image_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.lbl_current_time.setText("00:00")
            self.lbl_total_time.setText("00:00")
            self.time_slider.setValue(0)
            self.statusBar().showMessage(f"Imagen activa: {os.path.basename(path)}")
            logging.info(f"Imagen cargada: {path}")
        else:
            if is_audio:
                self.media_stack.setCurrentIndex(2)
                self.statusBar().showMessage(f"Audio activo: {os.path.basename(path)}")
            else:
                self.media_stack.setCurrentIndex(0)
                self.statusBar().showMessage(f"Vídeo activo: {os.path.basename(path)}")

            self.media_player.setSource(QUrl.fromLocalFile(path))

            if path in self.history_data and self.history_data[path] > 0:
                saved_pos = self.history_data[path]
                self.media_player.setPosition(saved_pos)
                self.statusBar().showMessage(f"Reanudando desde: {self.format_time(saved_pos)}")

            if self.app_settings.get("auto_play", True):
                self.media_player.play()
            logging.info(f"Medio cargado correctamente: {path}")

    def toggle_play_pause(self):
        if self.media_player.playbackState() == QMediaPlayer.PlayingState:
            self.media_player.pause()
        else:
            self.media_player.play()

    def update_play_button_state(self, state):
        if state == QMediaPlayer.PlayingState:
            self.btn_play_pause.setText("⏸ Pausar")
        else:
            self.btn_play_pause.setText("▶ Reproducir")

    def skip_time(self, ms):
        new_pos = max(0, min(self.media_player.duration(), self.media_player.position() + ms))
        self.media_player.setPosition(new_pos)

    def set_playback_speed(self, rate):
        self.media_player.setPlaybackRate(rate)
        self.statusBar().showMessage(f"Velocidad: {rate}x")

    def cycle_playback_mode(self):
        if self.playback_mode == "Normal":
            self.playback_mode = "Repetir"
            self.btn_mode.setText("🔁 Repetir")
        elif self.playback_mode == "Repetir":
            self.playback_mode = "Aleatorio"
            self.btn_mode.setText("🔀 Aleatorio")
        else:
            self.playback_mode = "Normal"
            self.btn_mode.setText("▶ Normal")
        logging.info(f"Modo de reproducción cambiado a: {self.playback_mode}")

    def play_next(self):
        if not self.playlist_items:
            return
        if self.playback_mode == "Aleatorio":
            next_idx = random.randint(0, len(self.playlist_items) - 1)
        elif self.playback_mode == "Repetir":
            next_idx = self.current_index
        else:
            next_idx = (self.current_index + 1) % len(self.playlist_items)
        self.play_playlist_index(next_idx)

    def play_previous(self):
        if self.playlist_items:
            prev_idx = (self.current_index - 1) % len(self.playlist_items)
            self.play_playlist_index(prev_idx)

    def handle_media_status(self, status):
        if status == QMediaPlayer.EndOfMedia:
            if self.playback_mode == "Repetir":
                self.media_player.setPosition(0)
                self.media_player.play()
            else:
                self.play_next()

    def handle_media_error(self, error, error_string):
        err_msg = f"Error multimedia detectado: {error_string}"
        logging.error(err_msg)
        QMessageBox.critical(self, "Error de Reproducción",
                             f"No se pudo reproducir el archivo.\nMotivo: {error_string}\nSe registró el fallo en ponyta.log.")
        self.statusBar().showMessage("Error: Archivo dañado o formato no compatible.")

    def clear_playlist(self):
        self.playlist_items.clear()
        self.playlist_widget.clear()
        self.library_list.clear()
        self.media_player.stop()
        self.media_player.setSource(QUrl())
        self.media_stack.setCurrentIndex(2)
        self.current_index = -1
        self.save_persistence_data()
        self.statusBar().showMessage("Playlist limpiada.")

    def change_volume(self, value):
        vol = value / 100.0
        self.audio_output.setVolume(vol)
        if vol > 0 and self.is_muted:
            self.is_muted = False
            self.btn_mute.setText("🔊")
        elif vol == 0 and not self.is_muted:
            self.is_muted = True
            self.btn_mute.setText("🔇")

    def toggle_mute(self):
        if not self.is_muted:
            self.previous_volume = self.audio_output.volume()
            self.vol_slider.setValue(0)
            self.is_muted = True
            self.btn_mute.setText("🔇")
        else:
            self.vol_slider.setValue(int(self.previous_volume * 100) if self.previous_volume > 0 else 80)
            self.is_muted = False
            self.btn_mute.setText("🔊")

    def update_position(self, position):
        if not self.is_duration_dragging:
            duration = self.media_player.duration()
            if duration > 0:
                self.time_slider.setValue(int((position / duration) * 1000))
            self.lbl_current_time.setText(self.format_time(position))

            if 0 <= self.current_index < len(self.playlist_items):
                current_path = self.playlist_items[self.current_index]
                self.history_data[current_path] = position

            if self.subtitles:
                active_text = ""
                for start, end, text in self.subtitles:
                    if start <= position <= end:
                        active_text = text
                        break
                if active_text:
                    self.subtitle_label.setText(active_text)
                    self.subtitle_label.show()
                else:
                    self.subtitle_label.hide()

    def update_duration(self, duration):
        self.lbl_total_time.setText(self.format_time(duration))

    def on_slider_pressed(self):
        self.is_duration_dragging = True

    def on_slider_released(self):
        self.is_duration_dragging = False
        duration = self.media_player.duration()
        pos = int((self.time_slider.value() / 1000.0) * duration)
        self.media_player.setPosition(pos)

    def on_slider_moved(self, value):
        duration = self.media_player.duration()
        pos = int((value / 1000.0) * duration)
        self.lbl_current_time.setText(self.format_time(pos))

    def format_time(self, ms):
        sec = ms // 1000
        mins = sec // 60
        secs = sec % 60
        return f"{mins:02d}:{secs:02d}"

    def take_screenshot(self):
        folder = self.app_settings.get("capture_folder", "Screenshots")
        os.makedirs(folder, exist_ok=True)
        shot_path = os.path.join(folder, f"quimera_shot_{os.urandom(4).hex()}.png")
        screenshot = self.video_widget.grab()
        screenshot.save(shot_path, "PNG")
        self.statusBar().showMessage(f"Captura guardada: {shot_path}")
        logging.info(f"Captura de pantalla guardada en {shot_path}")
        QMessageBox.information(self, "Captura Exitosa", f"Fotograma guardado en:\n{shot_path}")

    def load_subtitle_dialog(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Cargar Subtítulo SRT", "", "Archivos SRT (*.srt)")
        if file_path:
            self.subtitles = load_srt_file(file_path)
            QMessageBox.information(self, "Subtítulos cargados",
                                    f"Se cargaron {len(self.subtitles)} líneas de subtítulos.")

    def add_to_favorites(self):
        if 0 <= self.current_index < len(self.playlist_items):
            path = self.playlist_items[self.current_index]
            if path not in self.favorites_items:
                self.favorites_items.append(path)
                self.favorites_widget.addItem(os.path.basename(path))
                self.save_persistence_data()
                self.statusBar().showMessage("Añadido a Favoritos.")
                logging.info(f"Añadido a favoritos: {path}")

    def remove_from_favorites(self):
        selected = self.favorites_widget.selectedItems()
        if selected:
            for item in selected:
                row = self.favorites_widget.row(item)
                self.favorites_widget.takeItem(row)
                if 0 <= row < len(self.favorites_items):
                    self.favorites_items.pop(row)
            self.save_persistence_data()

    def add_bookmark(self):
        if 0 <= self.current_index < len(self.playlist_items):
            current_file = os.path.basename(self.playlist_items[self.current_index])
            pos_ms = self.media_player.position()
            pos_text = self.lbl_current_time.text()
            bm_key = f"{current_file} [{pos_text}]"

            self.bookmarks[bm_key] = {"path": self.playlist_items[self.current_index], "position": pos_ms}
            self.bookmarks_list.addItem(bm_key)
            self.save_persistence_data()
            self.statusBar().showMessage(f"Marcador guardado: {bm_key}")
            logging.info(f"Marcador guardado: {bm_key}")
        else:
            QMessageBox.warning(self, "Aviso", "Reproduce un archivo multimedia activo.")

    def remove_bookmark(self):
        selected_items = self.bookmarks_list.selectedItems()
        if selected_items:
            for item in selected_items:
                key = item.text()
                if key in self.bookmarks:
                    del self.bookmarks[key]
                self.bookmarks_list.takeItem(self.bookmarks_list.row(item))
            self.save_persistence_data()

    def jump_to_bookmark(self, item):
        key = item.text()
        if key in self.bookmarks:
            data = self.bookmarks[key]
            path = data["path"]
            pos = data["position"]
            if path in self.playlist_items:
                idx = self.playlist_items.index(path)
                self.play_playlist_index(idx)
                self.media_player.setPosition(pos)

    def show_media_info(self):
        if 0 <= self.current_index < len(self.playlist_items):
            path = self.playlist_items[self.current_index]
            file_info = QFileInfo(path)

            dialog = QDialog(self)
            dialog.setWindowTitle("Información Multimedia — Quimera Studio")
            dialog.resize(460, 320)

            layout = QFormLayout(dialog)
            layout.addRow("<b>Archivo:</b>", QLabel(file_info.fileName()))
            layout.addRow("<b>Ruta:</b>", QLabel(file_info.absoluteFilePath()))
            layout.addRow("<b>Tamaño:</b>", QLabel(f"{file_info.size() / (1024 * 1024):.2f} MB"))
            layout.addRow("<b>Duración:</b>", QLabel(self.lbl_total_time.text()))
            layout.addRow("<b>Creado:</b>",
                          QLabel(file_info.birthTime().toString() if file_info.birthTime().isValid() else "N/D"))
            layout.addRow("<b>Pipeline:</b>", QLabel("Quimera Studio Stable v1.0"))

            btn_close = QPushButton("Cerrar")
            btn_close.clicked.connect(dialog.accept)
            layout.addRow(btn_close)
            dialog.exec()
        else:
            QMessageBox.warning(self, "Aviso", "No hay archivo activo.")

    def open_settings_dialog(self):
        dialog = SettingsDialog(self, self.app_settings)
        if dialog.exec() == QDialog.Accepted:
            self.app_settings = dialog.settings
            self.save_settings()
            self.audio_output.setVolume(self.app_settings.get("default_volume", 0.8))
            self.vol_slider.setValue(int(self.app_settings.get("default_volume", 0.8) * 100))
            QMessageBox.information(self, "Configuración Actualizada", "Los cambios se han guardado correctamente.")

    def show_about_dialog(self):
        QMessageBox.about(
            self,
            "Acerca de Ponyta Provit v1.0 Stable",
            "<h3>Ponyta Provit v1.0 Stable</h3>"
            "<p><b>Desarrollado por:</b> César Neftalí Ureña</p>"
            "<p><b>Marca / Propietario:</b> Quimera Studio</p>"
            "<hr>"
            "<p><b>Notas de la versión (Patch Fixes):</b></p>"
            "<ul>"
            "<li><b>Fix:</b> Pantalla completa limpia con F11 / F y paneles flotantes interactivos por hover.</li>"
            "<li><b>Fix:</b> Sistema robusto de persistencia y logs (ponyta.log).</li>"
            "<li><b>Añadido:</b> Pestaña de favoritos y control de archivos recientes.</li>"
            "<li><b>Añadido:</b> Modos de reproducción (Repetir / Aleatorio).</li>"
            "</ul>"
        )

    # --- PERSISTENCIA JSON ---
    def save_persistence_data(self):
        try:
            with open(PLAYLIST_FILE, "w", encoding="utf-8") as f:
                json.dump(self.playlist_items, f, indent=4)
            with open(HISTORY_FILE, "w", encoding="utf-8") as f:
                json.dump(self.history_data, f, indent=4)
            with open(BOOKMARKS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.bookmarks, f, indent=4)
            with open(FAVORITES_FILE, "w", encoding="utf-8") as f:
                json.dump(self.favorites_items, f, indent=4)
            with open(RECENTS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.recents_items, f, indent=4)
        except Exception as e:
            logging.error(f"Error guardando datos de persistencia: {e}")

    def load_persistence_data(self):
        try:
            if os.path.exists(PLAYLIST_FILE):
                with open(PLAYLIST_FILE, "r", encoding="utf-8") as f:
                    items = json.load(f)
                    for path in items:
                        if os.path.exists(path):
                            self.playlist_items.append(path)
                            self.playlist_widget.addItem(os.path.basename(path))
            if os.path.exists(FAVORITES_FILE):
                with open(FAVORITES_FILE, "r", encoding="utf-8") as f:
                    items = json.load(f)
                    for path in items:
                        if os.path.exists(path):
                            self.favorites_items.append(path)
                            self.favorites_widget.addItem(os.path.basename(path))
            if os.path.exists(RECENTS_FILE):
                with open(RECENTS_FILE, "r", encoding="utf-8") as f:
                    self.recents_items = json.load(f)
                    self.update_recents_menu()
            if os.path.exists(HISTORY_FILE):
                with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                    self.history_data = json.load(f)
            if os.path.exists(BOOKMARKS_FILE):
                with open(BOOKMARKS_FILE, "r", encoding="utf-8") as f:
                    self.bookmarks = json.load(f)
                    for bm_key in self.bookmarks:
                        self.bookmarks_list.addItem(bm_key)
            logging.info("Datos de persistencia cargados con éxito.")
        except Exception as e:
            logging.error(f"Error cargando persistencia: {e}")

    def closeEvent(self, event):
        self.save_persistence_data()
        self.save_settings()
        logging.info("Ponyta Provit cerrado correctamente.")
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_F11 or event.key() == Qt.Key_F:
            self.toggle_fullscreen()
        elif event.key() == Qt.Key_M:
            self.toggle_mute()
        elif event.key() == Qt.Key_Left:
            self.skip_time(-5000)
        elif event.key() == Qt.Key_Right:
            self.skip_time(5000)
        elif event.key() == Qt.Key_Up:
            self.vol_slider.setValue(min(100, self.vol_slider.value() + 5))
        elif event.key() == Qt.Key_Down:
            self.vol_slider.setValue(max(0, self.vol_slider.value() - 5))
        else:
            super().keyPressEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = PonytaProbitStableWindow()
    window.show()
    sys.exit(app.exec())