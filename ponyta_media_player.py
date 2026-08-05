# bonitaprobit.py
#
# Bonita Probit - Reproductor Multimedia Universal
# Quimera Studios
#
# Requiere:
# pip install PySide6

import sys
import os
from PySide6.QtCore import Qt, QUrl, QTimer
from PySide6.QtGui import QColor, QFont, QPixmap, QIcon
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QFrame, QLabel, QPushButton, QSlider, QFileDialog, QStackedLayout,
    QStyle, QMessageBox
)
from PySide6.QtCore import QStorageInfo
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget


# ==============================================================================
# ESTILO VISUAL PROFESIONAL (MODO OSCURO BONITA PROBIT)
# ==============================================================================
PROBIT_DARK_THEME = """
    QMainWindow, QWidget {
        background-color: #121214;
        color: #e4e4e7;
        font-family: 'Segoe UI', -apple-system, sans-serif;
        font-size: 12px;
    }
    QFrame#TopBar {
        background-color: #18181b;
        border-bottom: 1px solid #27272a;
    }
    QFrame#ControlBar {
        background-color: #18181b;
        border-top: 1px solid #27272a;
    }
    QPushButton {
        background-color: #27272a;
        color: #f4f4f5;
        border: 1px solid #3f3f46;
        border-radius: 4px;
        padding: 6px 14px;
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
    QSlider::groove:horizontal {
        height: 6px;
        background: #27272a;
        border-radius: 3px;
    }
    QSlider::sub-page:horizontal {
        background: #007acc;
        border-radius: 3px;
    }
    QSlider::handle:horizontal {
        background: #fafafa;
        width: 14px;
        margin: -4px 0;
        border-radius: 7px;
    }
    QSlider::handle:horizontal:hover {
        background: #38bdf8;
    }
"""


# ==============================================================================
# VENTANA PRINCIPAL DE BONITA PROBIT
# ==============================================================================
class BonitaProbitWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Bonita Probit - Reproductor Universal")
        self.resize(1100, 700)

        # Motor multimedia
        self.media_player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.media_player.setAudioOutput(self.audio_output)

        self.is_duration_dragging = False

        self.init_ui()
        self.setup_connections()

    def init_ui(self):
        self.setStyleSheet(PROBIT_DARK_THEME)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 1. BARRA SUPERIOR (Menú y Abrir Archivos / CD)
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(15, 8, 15, 8)

        logo_label = QLabel("🎵 <b>Bonita Probit</b> <span style='color: #007acc;'>Media Suite</span>")
        logo_label.setStyleSheet("font-size: 14px;")
        top_layout.addWidget(logo_label)

        top_layout.addStretch()

        btn_open = QPushButton("📁 Abrir Archivo...")
        btn_open.clicked.connect(self.open_media_file)
        top_layout.addWidget(btn_open)

        btn_cd = QPushButton("💿 Reproducir CD / DVD")
        btn_cd.clicked.connect(self.detect_and_play_cd)
        top_layout.addWidget(btn_cd)

        main_layout.addWidget(top_bar)

        # 2. PANTALLA CENTRAL (Stack para Video, Imágenes y Audio)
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
        self.image_label = QLabel("Ningún archivo multimedia cargado")
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setStyleSheet("background-color: #000000; color: #71717a; font-size: 14px;")
        self.media_stack.addWidget(self.image_label)

        # Vista por defecto para Audio / Pantalla de inicio
        self.audio_splash = QLabel("🎵 Bonita Probit Listos para Reproducir 💿")
        self.audio_splash.setAlignment(Qt.AlignCenter)
        self.audio_splash.setStyleSheet("background-color: #09090b; color: #a1a1aa; font-size: 16px;")
        self.media_stack.addWidget(self.audio_splash)

        center_layout.addLayout(self.media_stack)
        main_layout.addWidget(center_container, stretch=1)

        # 3. BARRA INFERIOR DE CONTROL Y TIMELINE
        control_bar = QFrame()
        control_bar.setObjectName("ControlBar")
        control_layout = QVBoxLayout(control_bar)
        control_layout.setContentsMargins(15, 10, 15, 12)
        control_layout.setSpacing(8)

        # Línea de tiempo (Scrub Bar) y Etiquetas de Tiempo
        timeline_layout = QHBoxLayout()
        self.lbl_current_time = QLabel("00:00")
        self.lbl_current_time.setStyleSheet("color: #a1a1aa; font-size: 11px;")
        
        self.time_slider = QSlider(Qt.Horizontal)
        self.time_slider.setRange(0, 1000)
        self.time_slider.sliderPressed.connect(self.on_slider_pressed)
        self.time_slider.sliderReleased.connect(self.on_slider_released)
        self.time_slider.sliderMoved.connect(self.on_slider_moved)

        self.lbl_total_time = QLabel("00:00")
        self.lbl_total_time.setStyleSheet("color: #a1a1aa; font-size: 11px;")

        timeline_layout.addWidget(self.lbl_current_time)
        timeline_layout.addWidget(self.time_slider)
        timeline_layout.addWidget(self.lbl_total_time)
        control_layout.addLayout(timeline_layout)

        # Botones de Reproducción (Atrás, Play/Pause, Adelante)
        buttons_layout = QHBoxLayout()
        buttons_layout.addStretch()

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

        buttons_layout.addStretch()

        # Control de Volumen Master
        vol_layout = QHBoxLayout()
        vol_label = QLabel("🔊")
        self.vol_slider = QSlider(Qt.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(80)
        self.vol_slider.setFixedWidth(100)
        self.vol_slider.valueChanged.connect(lambda v: self.audio_output.setVolume(v / 100.0))
        vol_layout.addWidget(vol_label)
        vol_layout.addWidget(self.vol_slider)

        buttons_layout.addLayout(vol_layout)
        control_layout.addLayout(buttons_layout)

        main_layout.addWidget(control_bar)
        self.statusBar().showMessage("Bonita Probit inicializado y listo.")

    def setup_connections(self):
        self.media_player.positionChanged.connect(self.update_position)
        self.media_player.durationChanged.connect(self.update_duration)
        self.media_player.playbackStateChanged.connect(self.update_play_button_state)

    def open_media_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Abrir Archivo Multimedia", "",
            "Todos los archivos (*.mp4 *.mkv *.avi *.mov *.mp3 *.wav *.flac *.aac *.png *.jpg *.jpeg)"
        )
        if file_path:
            self.load_media(file_path)

    def load_media(self, path):
        ext = path.lower()
        is_image = ext.endswith(('.png', '.jpg', '.jpeg'))
        is_audio = ext.endswith(('.mp3', '.wav', '.flac', '.aac', '.ogg'))

        if is_image:
            self.media_player.stop()
            pixmap = QPixmap(path)
            self.image_label.setPixmap(pixmap.scaled(self.image_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.media_stack.setCurrentIndex(1)  # Mostrar imagen
            self.lbl_current_time.setText("00:00")
            self.lbl_total_time.setText("00:00")
            self.time_slider.setValue(0)
            self.statusBar().showMessage(f"Imagen cargada: {os.path.basename(path)}")
        elif is_audio:
            self.media_stack.setCurrentIndex(2)  # Mostrar splash de audio
            self.media_player.setSource(QUrl.fromLocalFile(path))
            self.media_player.play()
            self.statusBar().showMessage(f"Reproduciendo audio: {os.path.basename(path)}")
        else:
            self.media_stack.setCurrentIndex(0)  # Mostrar video
            self.media_player.setSource(QUrl.fromLocalFile(path))
            self.media_player.play()
            self.statusBar().showMessage(f"Reproduciendo video: {os.path.basename(path)}")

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

    def update_position(self, position):
        if not self.is_duration_dragging:
            duration = self.media_player.duration()
            if duration > 0:
                slider_val = int((position / duration) * 1000)
                self.time_slider.setValue(slider_val)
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

    def detect_and_play_cd(self):
        """Escanea unidades de disco óptico (CD/DVD/Blu-ray) conectadas al sistema."""
        cd_paths = []
        for storage in QStorageInfo.mountedVolumes():
            # Identificar unidades de CD-ROM / extraíbles o unidades de tipo CD
            if storage.fileSystemType().lower() in ('cdda', 'iso9660', 'udf') or storage.device().startswith('/dev/sr') or 'cdrom' in storage.rootPath().lower():
                cd_paths.append(storage.rootPath())
        
        # En Windows, buscar unidades con etiquetas de CD/DVD o explorar letras de unidades comunes
        if sys.platform == "win32":
            import ctypes
            drives = []
            bitmask = ctypes.windll.kernel32.GetLogicalDrives()
            for letter in range(26):
                if bitmask & (1 << letter):
                    drive_letter = f"{chr(65 + letter)}:\\"
                    drive_type = ctypes.windll.kernel32.GetDriveTypeW(drive_letter)
                    # DRIVE_CDROM = 5
                    if drive_type == 5:
                        drives.append(drive_letter)
            cd_paths.extend(drives)

        if cd_paths:
            target_cd = cd_paths[0]
            self.statusBar().showMessage(f"Unidad de CD detectada en: {target_cd}")
            # Buscar archivos multimedia en el CD
            audio_files = []
            for root, dirs, files in os.walk(target_cd):
                for file in files:
                    if file.lower().endswith(('.cda', '.wav', '.mp3', '.flac', '.vob', '.mp4')):
                        audio_files.append(os.path.join(root, file))
            
            if audio_files:
                self.load_media(audio_files[0])
                QMessageBox.information(self, "CD Detectado", f"Reproduciendo pista desde el disco en {target_cd}")
            else:
                QMessageBox.warning(self, "CD Vacío", f"Se encontró la unidad de CD en {target_cd}, pero no contiene archivos de audio o video compatibles legibles.")
        else:
            QMessageBox.information(self, "Sin Unidad de CD", "No se detectó ninguna bandeja de CD/DVD activa o con disco en este momento en el equipo.")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = BonitaProbitWindow()
    window.show()
    sys.exit(app.exec())