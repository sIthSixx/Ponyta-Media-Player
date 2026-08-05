# ponyta_provit.py
#
# Ponyta Provit — Reproductor Multimedia Avanzado (v2.0)
# Quimera Studios
#
# Requiere:
# pip install PySide6

import sys
import os
from PySide6.QtCore import Qt, QUrl, QTimer
from PySide6.QtGui import QColor, QFont, QPixmap, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QFrame, QLabel, QPushButton, QSlider, QFileDialog, QStackedLayout,
    QListWidget, QSplitter, QMenuBar, QMenu, QMessageBox
)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget


# ==============================================================================
# ESTILO VISUAL PROFESIONAL (TEMA OSCURO INDUSTRIAL / VOYAGER)
# ==============================================================================
PONYTA_THEME = """
    QMainWindow, QWidget {
        background-color: #141416;
        color: #e4e4e7;
        font-family: 'Segoe UI', -apple-system, sans-serif;
        font-size: 11px;
    }
    QMenuBar {
        background-color: #18181b;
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
        background-color: #27272a;
        color: #ffffff;
    }
    QMenu {
        background-color: #18181b;
        color: #e4e4e7;
        border: 1px solid #27272a;
    }
    QMenu::item {
        padding: 6px 20px;
    }
    QMenu::item:selected {
        background-color: #007acc;
        color: white;
    }
    QFrame#ControlBar {
        background-color: #18181b;
        border-top: 1px solid #27272a;
    }
    QFrame#SidebarFrame {
        background-color: #18181b;
        border-right: 1px solid #27272a;
    }
    QPushButton {
        background-color: #27272a;
        color: #f4f4f5;
        border: 1px solid #3f3f46;
        border-radius: 4px;
        padding: 5px 12px;
        font-weight: 500;
    }
    QPushButton:hover {
        background-color: #3f3f46;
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
    QListWidget {
        background-color: #121214;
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
# VENTANA PRINCIPAL: PONYTA PROVIT V2.0
# ==============================================================================
class PonytaProbitWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ponyta Provit — Media Suite Avanzada")
        self.resize(1300, 800)

        # Motor multimedia
        self.media_player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.media_player.setAudioOutput(self.audio_output)

        self.playlist_items = []
        self.current_index = -1
        self.is_duration_dragging = False

        self.init_ui()
        self.setup_menu_bar()
        self.setup_connections()

    def init_ui(self):
        self.setStyleSheet(PONYTA_THEME)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Contenedor principal con Splitter (Panel Lateral + Reproductor)
        splitter = QSplitter(Qt.Horizontal)

        # 1. PANEL LATERAL (Biblioteca y Playlist)
        sidebar = QFrame()
        sidebar.setObjectName("SidebarFrame")
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(10, 10, 10, 10)

        sidebar_layout.addWidget(QLabel("<b>📑 LISTA DE REPRODUCCIÓN</b>"))
        
        self.playlist_widget = QListWidget()
        self.playlist_widget.itemDoubleClicked.connect(self.play_selected_playlist_item)
        sidebar_layout.addWidget(self.playlist_widget)

        playlist_btn_layout = QHBoxLayout()
        btn_add_files = QPushButton("➕ Añadir")
        btn_add_files.clicked.connect(self.open_media_file)
        btn_clear = QPushButton("🗑️ Limpiar")
        btn_clear.clicked.connect(self.clear_playlist)
        playlist_btn_layout.addWidget(btn_add_files)
        playlist_btn_layout.addWidget(btn_clear)
        sidebar_layout.addLayout(playlist_btn_layout)

        splitter.addWidget(sidebar)

        # 2. PANTALLA CENTRAL (Monitor de Video / Imágenes / Audio)
        center_container = QWidget()
        center_layout = QVBoxLayout(center_container)
        center_layout.setContentsMargins(0, 0, 0, 0)

        self.media_stack = QStackedLayout()

        # Vista de Video
        self.video_widget = QVideoWidget()
        self.video_widget.setStyleSheet("background-color: #000000;")
        self.media_player.setVideoOutput(self.video_widget)
        self.media_stack.addWidget(self.video_widget)

        # Vista de Imagen Estática
        self.image_label = QLabel("Ningún archivo activo")
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setStyleSheet("background-color: #000000; color: #71717a; font-size: 14px;")
        self.media_stack.addWidget(self.image_label)

        # Pantalla de inicio / Audio
        self.audio_splash = QLabel("🐴 <b>Ponyta Provit</b> — Listo para Reproducir 🎶")
        self.audio_splash.setAlignment(Qt.AlignCenter)
        self.audio_splash.setStyleSheet("background-color: #09090b; color: #a1a1aa; font-size: 15px;")
        self.media_stack.addWidget(self.audio_splash)

        center_layout.addLayout(self.media_stack)
        splitter.addWidget(center_container)

        splitter.setSizes([320, 980])
        main_layout.addWidget(splitter, stretch=1)

        # 3. BARRA INFERIOR DE CONTROL Y TIMELINE
        control_bar = QFrame()
        control_bar.setObjectName("ControlBar")
        control_layout = QVBoxLayout(control_bar)
        control_layout.setContentsMargins(15, 8, 15, 10)
        control_layout.setSpacing(6)

        # Línea de tiempo interactiva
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

        # Botones de Reproducción y Volumen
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

        buttons_layout.addStretch()

        # Control de Volumen
        vol_layout = QHBoxLayout()
        vol_layout.addWidget(QLabel("🔊"))
        self.vol_slider = QSlider(Qt.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(80)
        self.vol_slider.setFixedWidth(90)
        self.vol_slider.valueChanged.connect(lambda v: self.audio_output.setVolume(v / 100.0))
        vol_layout.addWidget(self.vol_slider)

        buttons_layout.addLayout(vol_layout)
        control_layout.addLayout(buttons_layout)

        main_layout.addWidget(control_bar)
        self.statusBar().showMessage("Ponyta Provit inicializado correctamente.")

    def setup_menu_bar(self):
        menubar = self.menuBar()

        # Menú Archivo
        file_menu = menubar.addMenu("Archivo")
        open_action = file_menu.addAction("Abrir Archivo...")
        open_action.setShortcut(QKeySequence("Ctrl+O"))
        open_action.triggered.connect(self.open_media_file)
        file_menu.addSeparator()
        exit_action = file_menu.addAction("Salir")
        exit_action.triggered.connect(self.close)

        # Menú Reproducción
        playback_menu = menubar.addMenu("Reproducción")
        play_action = playback_menu.addAction("Reproducir / Pausar")
        play_action.setShortcut(QKeySequence(Qt.Key_Space))
        play_action.triggered.connect(self.toggle_play_pause)

        # Menú Vídeo
        video_menu = menubar.addMenu("Vídeo")
        fs_action = video_menu.addAction("Pantalla Completa")
        fs_action.setShortcut(QKeySequence("F"))
        fs_action.triggered.connect(self.toggle_fullscreen)

        # Menú Audio
        audio_menu = menubar.addMenu("Audio")
        mute_action = audio_menu.addAction("Silenciar / Activar Audio")
        mute_action.setShortcut(QKeySequence("M"))
        mute_action.triggered.connect(self.toggle_mute)

        # Menú Ayuda
        help_menu = menubar.addMenu("Ayuda")
        about_action = help_menu.addAction("Acerca de Ponyta Provit")
        about_action.triggered.connect(lambda: QMessageBox.information(self, "Acerca de", "Ponyta Provit v2.0\nEl reproductor multimedia definitivo."))

    def setup_connections(self):
        self.media_player.positionChanged.connect(self.update_position)
        self.media_player.durationChanged.connect(self.update_duration)
        self.media_player.playbackStateChanged.connect(self.update_play_button_state)
        self.media_player.mediaStatusChanged.connect(self.handle_media_status)

    def open_media_file(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Abrir Archivos Multimedia", "",
            "Archivos Multimedia (*.mp4 *.mkv *.avi *.mov *.mp3 *.wav *.flac *.aac *.png *.jpg *.jpeg)"
        )
        if files:
            for f in files:
                self.playlist_items.append(f)
                self.playlist_widget.addItem(os.path.basename(f))
            
            if self.current_index == -1:
                self.play_playlist_index(0)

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
        is_image = ext.endswith(('.png', '.jpg', '.jpeg'))
        is_audio = ext.endswith(('.mp3', '.wav', '.flac', '.aac', '.ogg'))

        if is_image:
            self.media_player.stop()
            pixmap = QPixmap(path)
            self.image_label.setPixmap(pixmap.scaled(self.image_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.media_stack.setCurrentIndex(1)
            self.lbl_current_time.setText("00:00")
            self.lbl_total_time.setText("00:00")
            self.time_slider.setValue(0)
            self.statusBar().showMessage(f"Imagen: {os.path.basename(path)}")
        elif is_audio:
            self.media_stack.setCurrentIndex(2)
            self.media_player.setSource(QUrl.fromLocalFile(path))
            self.media_player.play()
            self.statusBar().showMessage(f"Audio: {os.path.basename(path)}")
        else:
            self.media_stack.setCurrentIndex(0)
            self.media_player.setSource(QUrl.fromLocalFile(path))
            self.media_player.play()
            self.statusBar().showMessage(f"Video: {os.path.basename(path)}")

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
        self.media_stack.setCurrentIndex(2)
        self.current_index = -1
        self.statusBar().showMessage("Lista de reproducción limpiada.")

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
            self.menuBar().show()
        else:
            self.showFullScreen()
            self.menuBar().hide()

    def toggle_mute(self):
        current_vol = self.audio_output.volume()
        if current_vol > 0:
            self.audio_output.setVolume(0.0)
            self.statusBar().showMessage("Silenciado")
        else:
            self.audio_output.setVolume(0.8)
            self.statusBar().showMessage("Audio activado")

    def update_position(self, position):
        if not self.is_duration_dragging:
            duration = self.media_player.duration()
            if duration > 0:
                self.time_slider.setValue(int((position / duration) * 1000))
            self.lbl_current_time.setText(self.format_time(position))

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