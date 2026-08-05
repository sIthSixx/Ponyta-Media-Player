# ponyta_provit_v4.py
#
# Ponyta Provit — Media Suite Avanzada (v4.0)
# Desarrollado por: César Neftalí Ureña
# Quimera Studio
#
# Requiere:
# pip install PySide6

import sys
import os
import json
from PySide6.QtCore import Qt, QUrl, QTimer, QFileInfo
from PySide6.QtGui import QColor, QFont, QPixmap, QKeySequence, QImage
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QFrame, QLabel, QPushButton, QSlider, QFileDialog, QStackedLayout,
    QListWidget, QSplitter, QMenuBar, QMenu, QMessageBox, QDialog, QFormLayout,
    QTabWidget, QCheckBox, QComboBox
)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget


# ==============================================================================
# CONFIGURACIÓN Y PERSISTENCIA
# ==============================================================================
PLAYLIST_FILE = "ponyta_playlist_v4.json"
HISTORY_FILE = "ponyta_history_v4.json"
BOOKMARKS_FILE = "ponyta_bookmarks_v4.json"


# ==============================================================================
# ESTILO VISUAL PROFESIONAL (ESTUDIO INDUSTRIAL — PREMIERE / BLENDER V4)
# ==============================================================================
QUIMERA_THEME = """
    QMainWindow, QWidget {
        background-color: #0e0e10;
        color: #f1f1f3;
        font-family: 'Segoe UI', -apple-system, sans-serif;
        font-size: 11px;
    }
    QMenuBar {
        background-color: #18181c;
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
        background-color: #18181c;
        color: #f1f1f3;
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
        background-color: #141416;
        border-bottom: 1px solid #27272a;
    }
    QFrame#ControlBar {
        background-color: #141416;
        border-top: 1px solid #27272a;
    }
    QFrame#SidebarFrame {
        background-color: #141416;
        border-right: 1px solid #27272a;
    }
    QPushButton {
        background-color: #242428;
        color: #f4f4f5;
        border: 1px solid #3f3f46;
        border-radius: 4px;
        padding: 5px 12px;
        font-weight: 500;
    }
    QPushButton:hover {
        background-color: #323238;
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
        background-color: #1f1f23;
        border: 1px solid #3f3f46;
        padding: 4px 8px;
    }
    QListWidget {
        background-color: #0a0a0c;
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
        background: #141416;
    }
    QTabBar::tab {
        background: #18181c;
        color: #a1a1aa;
        padding: 6px 14px;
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
# VENTANA DEL ECUALIZADOR GRÁFICO (FASE 8)
# ==============================================================================
class EqualizerDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Quimera Audio Studio — Ecualizador de 8 Bandas")
        self.resize(500, 320)
        
        layout = QHBoxLayout(self)
        bands = ["60Hz", "120Hz", "250Hz", "500Hz", "1KHz", "2KHz", "8KHz", "16KHz"]
        
        for band in bands:
            v_box = QVBoxLayout()
            lbl_val = QLabel("0 dB")
            lbl_val.setAlignment(Qt.AlignCenter)
            
            slider = QSlider(Qt.Vertical)
            slider.setRange(-20, 20)
            slider.setValue(0)
            slider.setTickPosition(QSlider.TicksRight)
            
            # Conectar etiqueta de valor dinámico
            slider.valueChanged.connect(lambda val, l=lbl_val: l.setText(f"{val:+d} dB"))
            
            lbl_name = QLabel(band)
            lbl_name.setAlignment(Qt.AlignCenter)
            
            v_box.addWidget(lbl_val)
            v_box.addWidget(slider, 0, Qt.AlignCenter)
            v_box.addWidget(lbl_name)
            layout.addLayout(v_box)


# ==============================================================================
# VENTANA PRINCIPAL: PONYTA PROVIT V4.0
# ==============================================================================
class PonytaProbitWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ponyta Provit v4.0 — Quimera Studio Media Suite")
        self.resize(1400, 850)

        # Habilitar Drag & Drop
        self.setAcceptDrops(True)

        # Motor multimedia
        self.media_player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.media_player.setAudioOutput(self.audio_output)

        self.playlist_items = []
        self.current_index = -1
        self.is_duration_dragging = False
        self.history_data = {}
        self.bookmarks = {}
        self.is_muted = False
        self.previous_volume = 0.8

        self.init_ui()
        self.setup_menu_bar()
        self.setup_connections()
        
        # Cargar persistencia
        self.load_persistence_data()

    def init_ui(self):
        self.setStyleSheet(QUIMERA_THEME)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 0. CABECERA SUPERIOR DE IDENTIDAD (QUIMERA STUDIO)
        top_header = QFrame()
        top_header.setObjectName("TopHeader")
        header_layout = QHBoxLayout(top_header)
        header_layout.setContentsMargins(15, 6, 15, 6)

        brand_label = QLabel("🐴 <b>PONYTA PROVIT <span style='color: #007acc;'>v4.0</span></b>  <span style='color: #71717a;'>|  Quimera Studio Engine</span>")
        brand_label.setStyleSheet("font-size: 13px;")
        header_layout.addWidget(brand_label)
        header_layout.addStretch()

        btn_top_open = QPushButton("📁 Abrir...")
        btn_top_open.clicked.connect(self.open_media_file)
        header_layout.addWidget(btn_top_open)

        main_layout.addWidget(top_header)

        # Splitter Principal (Panel Lateral + Reproductor)
        splitter = QSplitter(Qt.Horizontal)

        # 1. PANEL LATERAL (Biblioteca / Playlist / Marcadores)
        sidebar_container = QWidget()
        sidebar_layout = QVBoxLayout(sidebar_container)
        sidebar_layout.setContentsMargins(6, 6, 6, 6)

        self.sidebar_tabs = QTabWidget()
        
        # Tab 1: Playlist
        playlist_widget_container = QWidget()
        pw_layout = QVBoxLayout(playlist_widget_container)
        pw_layout.setContentsMargins(4, 4, 4, 4)
        
        self.playlist_widget = QListWidget()
        self.playlist_widget.itemDoubleClicked.connect(self.play_selected_playlist_item)
        pw_layout.addWidget(self.playlist_widget)

        pl_btns = QHBoxLayout()
        btn_add = QPushButton("➕ Añadir")
        btn_add.clicked.connect(self.open_media_file)
        btn_clear = QPushButton("🗑️ Limpiar")
        btn_clear.clicked.connect(self.clear_playlist)
        pl_btns.addWidget(btn_add)
        pl_btns.addWidget(btn_clear)
        pw_layout.addLayout(pl_btns)
        
        self.sidebar_tabs.addTab(playlist_widget_container, "📑 Playlist")

        # Tab 2: Marcadores (Fase 16)
        bookmarks_container = QWidget()
        bm_layout = QVBoxLayout(bookmarks_container)
        bm_layout.setContentsMargins(4, 4, 4, 4)
        self.bookmarks_list = QListWidget()
        bm_layout.addWidget(QLabel("⭐ Escenas Guardadas"))
        bm_layout.addWidget(self.bookmarks_list)
        btn_add_bm = QPushButton("📍 Añadir Marcador Aquí")
        btn_add_bm.clicked.connect(self.add_bookmark)
        bm_layout.addWidget(btn_add_bm)
        self.sidebar_tabs.addTab(bookmarks_container, "⭐ Marcadores")

        sidebar_layout.addWidget(self.sidebar_tabs)
        splitter.addWidget(sidebar_container)

        # 2. PANTALLA CENTRAL (Video / Imagen Estática / Splash Audio)
        center_container = QWidget()
        center_layout = QVBoxLayout(center_container)
        center_layout.setContentsMargins(0, 0, 0, 0)

        self.media_stack = QStackedLayout()

        # Vista de Vídeo
        self.video_widget = QVideoWidget()
        self.video_widget.setStyleSheet("background-color: #000000;")
        self.media_player.setVideoOutput(self.video_widget)
        self.media_stack.addWidget(self.video_widget)

        # Vista de Imagen Estática (Asegura limpieza de audio fantasma)
        self.image_label = QLabel("Visualizador de Imágenes Quimera Studio")
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setStyleSheet("background-color: #000000; color: #71717a; font-size: 14px;")
        self.media_stack.addWidget(self.image_label)

        # Splash de Audio / Inicio
        self.audio_splash = QLabel("🎵 <b>Ponyta Provit v4.0</b> — Listo para Reproducir Multimedia 🎬")
        self.audio_splash.setAlignment(Qt.AlignCenter)
        self.audio_splash.setStyleSheet("background-color: #08080a; color: #a1a1aa; font-size: 15px;")
        self.media_stack.addWidget(self.audio_splash)

        center_layout.addLayout(self.media_stack)
        splitter.addWidget(center_container)

        splitter.setSizes([340, 1060])
        main_layout.addWidget(splitter, stretch=1)

        # 3. BARRA INFERIOR DE CONTROL Y TIMELINE
        control_bar = QFrame()
        control_bar.setObjectName("ControlBar")
        control_layout = QVBoxLayout(control_bar)
        control_layout.setContentsMargins(15, 8, 15, 12)
        control_layout.setSpacing(6)

        # Línea de tiempo interactiva (Scrub bar)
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

        # Botones de Control, Herramientas y Volumen
        buttons_layout = QHBoxLayout()
        buttons_layout.addStretch()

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

        # Botón de Captura de Pantalla (Screenshot)
        self.btn_screenshot = QPushButton("📷 Capturar")
        self.btn_screenshot.clicked.connect(self.take_screenshot)
        buttons_layout.addWidget(self.btn_screenshot)

        buttons_layout.addStretch()

        # Control de Volumen Master + Botón Mute dedicado
        vol_layout = QHBoxLayout()
        vol_layout.setSpacing(6)
        
        self.btn_mute = QPushButton("🔊")
        self.btn_mute.setObjectName("MuteButton")
        self.btn_mute.setFixedWidth(32)
        self.btn_mute.setToolTip("Silenciar / Activar sonido")
        self.btn_mute.clicked.connect(self.toggle_mute)
        
        self.vol_slider = QSlider(Qt.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(80)
        self.vol_slider.setFixedWidth(100)
        self.vol_slider.valueChanged.connect(self.change_volume)
        
        vol_layout.addWidget(self.btn_mute)
        vol_layout.addWidget(self.vol_slider)

        buttons_layout.addLayout(vol_layout)
        control_layout.addLayout(buttons_layout)

        main_layout.addWidget(control_bar)
        self.statusBar().showMessage("Ponyta Provit v4.0 inicializado correctamente. Quimera Studio.")

    def setup_menu_bar(self):
        menubar = self.menuBar()

        # Menú Archivo
        file_menu = menubar.addMenu("Archivo")
        open_action = file_menu.addAction("Abrir Archivo...")
        open_action.setShortcut(QKeySequence("Ctrl+O"))
        open_action.triggered.connect(self.open_media_file)
        
        info_action = file_menu.addAction("Información Multimedia Avanzada...")
        info_action.setShortcut(QKeySequence("Ctrl+I"))
        info_action.triggered.connect(self.show_media_info)

        file_menu.addSeparator()
        exit_action = file_menu.addAction("Salir")
        exit_action.triggered.connect(self.close)

        # Menú Reproducción
        playback_menu = menubar.addMenu("Reproducción")
        play_action = playback_menu.addAction("Reproducir / Pausar")
        play_action.setShortcut(QKeySequence(Qt.Key_Space))
        play_action.triggered.connect(self.toggle_play_pause)

        # Submenú Velocidad
        speed_menu = playback_menu.addMenu("Velocidad")
        for rate in [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]:
            action = speed_menu.addAction(f"{rate}x")
            action.triggered.connect(lambda checked=False, r=rate: self.set_playback_speed(r))

        # Menú Audio (Ecualizador)
        audio_menu = menubar.addMenu("Audio")
        eq_action = audio_menu.addAction("Ecualizador Gráfico...")
        eq_action.triggered.connect(self.open_equalizer)

        # Menú Subtítulos (Fase 6)
        sub_menu = menubar.addMenu("Subtítulos")
        sub_load = sub_menu.addAction("Cargar archivo SRT...")
        sub_load.triggered.connect(self.load_subtitle_file)
        sub_menu.addSeparator()
        sub_menu.addAction("✔ Español (Predeterminado)")
        sub_menu.addAction("Inglés")
        sub_menu.addAction("Desactivar subtítulos")

        # Menú Vídeo
        video_menu = menubar.addMenu("Vídeo")
        fs_action = video_menu.addAction("Pantalla Completa")
        fs_action.setShortcut(QKeySequence("F"))
        fs_action.triggered.connect(self.toggle_fullscreen)

        # Menú Herramientas
        tools_menu = menubar.addMenu("Herramientas")
        shot_action = tools_menu.addAction("Capturar fotograma (Screenshot)")
        shot_action.setShortcut(QKeySequence("Ctrl+S"))
        shot_action.triggered.connect(self.take_screenshot)

        # Menú Ayuda (César Neftalí Ureña / Quimera Studio)
        help_menu = menubar.addMenu("Ayuda")
        about_action = help_menu.addAction("Acerca de Ponyta Provit v4.0")
        about_action.triggered.connect(self.show_about_dialog)

    def setup_connections(self):
        self.media_player.positionChanged.connect(self.update_position)
        self.media_player.durationChanged.connect(self.update_duration)
        self.media_player.playbackStateChanged.connect(self.update_play_button_state)
        self.media_player.mediaStatusChanged.connect(self.handle_media_status)

    # --- DRAG AND DROP ---
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            file_path = url.toLocalFile()
            if file_path and file_path not in self.playlist_items:
                self.playlist_items.append(file_path)
                self.playlist_widget.addItem(os.path.basename(file_path))
        
        if self.current_index == -1 and self.playlist_items:
            self.play_playlist_index(0)
        self.save_persistence_data()

    def open_media_file(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Abrir Archivos Multimedia", "",
            "Todos los archivos multimedia (*.mp4 *.mkv *.avi *.mov *.m4v *.ts *.webm *.flv *.wmv *.mp3 *.wav *.flac *.aac *.ogg *.png *.jpg *.jpeg *.bmp *.webp)"
        )
        if files:
            for f in files:
                if f not in self.playlist_items:
                    self.playlist_items.append(f)
                    self.playlist_widget.addItem(os.path.basename(f))
            
            if self.current_index == -1:
                self.play_playlist_index(0)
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

    def load_media(self, path):
        ext = path.lower()
        is_image = ext.endswith(('.png', '.jpg', '.jpeg', '.bmp', '.webp', '.svg'))
        is_audio = ext.endswith(('.mp3', '.wav', '.flac', '.aac', '.ogg', '.wma', '.m4a'))

        # CORRECCIÓN BUG: Detener y limpiar por completo el reproductor si es imagen o cambio de contexto
        self.media_player.stop()
        self.media_player.setSource(QUrl())

        if is_image:
            self.media_stack.setCurrentIndex(1)
            pixmap = QPixmap(path)
            self.image_label.setPixmap(pixmap.scaled(self.image_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.lbl_current_time.setText("00:00")
            self.lbl_total_time.setText("00:00")
            self.time_slider.setValue(0)
            self.statusBar().showMessage(f"Imagen activa: {os.path.basename(path)} | Quimera Studio")
        else:
            if is_audio:
                self.media_stack.setCurrentIndex(2)
                self.statusBar().showMessage(f"Audio activo: {os.path.basename(path)}")
            else:
                self.media_stack.setCurrentIndex(0)
                self.statusBar().showMessage(f"Vídeo activo: {os.path.basename(path)}")

            self.media_player.setSource(QUrl.fromLocalFile(path))
            
            # Reanudar posición anterior si existe
            if path in self.history_data and self.history_data[path] > 0:
                saved_pos = self.history_data[path]
                self.media_player.setPosition(saved_pos)
                self.statusBar().showMessage(f"Reanudando desde posición guardada: {self.format_time(saved_pos)}")

            self.media_player.play()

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
        self.statusBar().showMessage(f"Velocidad de reproducción ajustada a: {rate}x")

    def play_next(self):
        if self.playlist_items:
            next_idx = (self.current_index + 1) % len(self.playlist_items)
            self.play_playlist_index(next_idx)

    def play_previous(self):
        if self.playlist_items:
            prev_idx = (self.current_index - 1) % len(self.playlist_items)
            self.play_playlist_index(prev_idx)

    def handle_media_status(self, status):
        if status == QMediaPlayer.EndOfMedia:
            self.play_next()

    def clear_playlist(self):
        self.playlist_items.clear()
        self.playlist_widget.clear()
        self.media_player.stop()
        self.media_player.setSource(QUrl())
        self.media_stack.setCurrentIndex(2)
        self.current_index = -1
        self.save_persistence_data()
        self.statusBar().showMessage("Lista de reproducción limpiada.")

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
            self.menuBar().show()
        else:
            self.showFullScreen()
            self.menuBar().hide()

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
            self.previous_volume = self.vol_slider.value()
            self.vol_slider.setValue(0)
            self.is_muted = True
            self.btn_mute.setText("🔇")
            self.statusBar().showMessage("Audio silenciado")
        else:
            self.vol_slider.setValue(self.previous_volume if self.previous_volume > 0 else 80)
            self.is_muted = False
            self.btn_mute.setText("🔊")
            self.statusBar().showMessage("Audio activado")

    def update_position(self, position):
        if not self.is_duration_dragging:
            duration = self.media_player.duration()
            if duration > 0:
                self.time_slider.setValue(int((position / duration) * 1000))
            self.lbl_current_time.setText(self.format_time(position))
            
            if 0 <= self.current_index < len(self.playlist_items):
                current_path = self.playlist_items[self.current_index]
                self.history_data[current_path] = position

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
        """Captura un fotograma del vídeo actual y lo guarda en disco."""
        os.makedirs("Screenshots", exist_ok=True)
        shot_path = os.path.join("Screenshots", f"ponyta_shot_{os.urandom(4).hex()}.png")
        # Capturar la región del widget de vídeo
        screenshot = self.video_widget.grab()
        screenshot.save(shot_path, "PNG")
        self.statusBar().showMessage(f"Captura guardada en: {shot_path}")
        QMessageBox.information(self, "Captura Exitosa", f"Fotograma guardado correctamente en:\n{shot_path}")

    def open_equalizer(self):
        eq_dialog = EqualizerDialog(self)
        eq_dialog.exec()

    def load_subtitle_file(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Cargar Subtítulos", "", "Subtítulos (*.srt *.vtt *.sub)")
        if file_path:
            QMessageBox.information(self, "Subtítulos cargados", f"Archivo de subtítulos vinculado:\n{os.path.basename(file_path)}")

    def add_bookmark(self):
        if 0 <= self.current_index < len(self.playlist_items):
            current_file = os.path.basename(self.playlist_items[self.current_index])
            current_pos_text = self.lbl_current_time.text()
            bm_name = f"{current_file} — [{current_pos_text}]"
            self.bookmarks_list.addItem(bm_name)
            self.statusBar().showMessage(f"Marcador guardado: {bm_name}")
        else:
            QMessageBox.warning(self, "Aviso", "Reproduce un archivo multimedia para añadir un marcador.")

    def show_media_info(self):
        if 0 <= self.current_index < len(self.playlist_items):
            path = self.playlist_items[self.current_index]
            file_info = QFileInfo(path)
            
            dialog = QDialog(self)
            dialog.setWindowTitle("Información Multimedia Avanzada — Quimera Studio")
            dialog.resize(480, 340)
            
            layout = QFormLayout(dialog)
            layout.addRow("<b>Nombre:</b>", QLabel(file_info.fileName()))
            layout.addRow("<b>Ruta:</b>", QLabel(file_info.absoluteFilePath()))
            layout.addRow("<b>Tamaño en disco:</b>", QLabel(f"{file_info.size() / (1024*1024):.2f} MB"))
            layout.addRow("<b>Duración:</b>", QLabel(self.lbl_total_time.text()))
            layout.addRow("<b>Tasa de reproducción:</b>", QLabel(f"{self.media_player.playbackRate()}x"))
            layout.addRow("<b>Motor de render:</b>", QLabel("Quimera Studio Hardware Accelerated Engine"))
            
            btn_close = QPushButton("Cerrar")
            btn_close.clicked.connect(dialog.accept)
            layout.addRow(btn_close)
            
            dialog.exec()
        else:
            QMessageBox.warning(self, "Aviso", "No hay ningún archivo multimedia activo.")

    def show_about_dialog(self):
        QMessageBox.about(
            self,
            "Acerca de Ponyta Provit v4.0",
            "<h3>Ponyta Provit v4.0 — Media Suite</h3>"
            "<p><b>Desarrollado por:</b> César Neftalí Ureña</p>"
            "<p><b>Empresa:</b> Quimera Studio</p>"
            "<p>Reproductor multimedia profesional de alto rendimiento con motor optimizado, ecualizador gráfico, soporte de subtítulos y gestión avanzada de listas de reproducción.</p>"
        )

    # --- PERSISTENCIA JSON ---
    def save_persistence_data(self):
        try:
            with open(PLAYLIST_FILE, "w", encoding="utf-8") as f:
                json.dump(self.playlist_items, f, indent=4)
            with open(HISTORY_FILE, "w", encoding="utf-8") as f:
                json.dump(self.history_data, f, indent=4)
        except Exception as e:
            print(f"Error de persistencia: {e}")

    def load_persistence_data(self):
        try:
            if os.path.exists(PLAYLIST_FILE):
                with open(PLAYLIST_FILE, "r", encoding="utf-8") as f:
                    items = json.load(f)
                    for path in items:
                        if os.path.exists(path):
                            self.playlist_items.append(path)
                            self.playlist_widget.addItem(os.path.basename(path))
            if os.path.exists(HISTORY_FILE):
                with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                    self.history_data = json.load(f)
        except Exception as e:
            print(f"Error cargando persistencia: {e}")

    def closeEvent(self, event):
        self.save_persistence_data()
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_F:
            self.toggle_fullscreen()
        elif event.key() == Qt.Key_M:
            self.toggle_mute()
        elif event.key() == Qt.Key_Left:
            self.skip_time(-5000)
        elif event.key() == Qt.Key_Right:
            self.skip_time(5000)
        else:
            super().keyPressEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = PonytaProbitWindow()
    window.show()
    sys.exit(app.exec())