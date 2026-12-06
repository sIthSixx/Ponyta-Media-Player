# Ponyta Media Player - pantalla del Gaming Mode
# Kimera Studio - Licencia GPL-3.0
#
# Una vista limpia para jugar con una capturadora: arriba una barra fina (estado, audio,
# engranaje, pantalla completa y Salir), el video en el centro y, al pulsar el engranaje,
# un panel lateral con los ajustes y el rendimiento. El video lo dibuja el motor nativo
# directamente en la GPU sobre `NativeSurface`.

import logging
import threading
import time

from PySide6.QtCore import QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QSizePolicy, QSlider, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

import ponyta_gaming as gaming
import ponyta_icons as icons

GAMING_DEFAULTS = {
    "gaming_range": 0,       # 0 auto, 1 limitado, 2 completo
    "gaming_matrix": 0,      # 0 auto, 1 BT.709, 2 BT.601
    "gaming_vsync": 1,       # 1 sin tearing, 0 latencia minima
    "gaming_smooth": 1,      # 1 priorizar 60 fps, 0 maxima resolucion
    "gaming_scaling": 1,     # 1 suave, 0 pixel exacto, 2 RTX Video Super Resolution
    "gaming_volume": 100,
    "gaming_mute": False,
}

RANGE_NAMES = {1: "Completo (0–255)", 2: "Limitado (16–235)"}
MATRIX_NAMES = {1: "BT.709", 2: "BT.601"}


class NativeSurface(QWidget):
    """Ventana nativa en la que el motor presenta el video con DirectX (Qt no pinta aqui)."""
    resized = Signal(int, int)
    doubleClicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        for attr in (Qt.WidgetAttribute.WA_NativeWindow, Qt.WidgetAttribute.WA_PaintOnScreen,
                     Qt.WidgetAttribute.WA_NoSystemBackground, Qt.WidgetAttribute.WA_OpaquePaintEvent):
            self.setAttribute(attr, True)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEngine(self):
        return None

    def paintEvent(self, event):
        pass

    def physical_size(self):
        dpr = self.devicePixelRatioF()
        return max(16, round(self.width() * dpr)), max(16, round(self.height() * dpr))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resized.emit(*self.physical_size())

    def mouseDoubleClickEvent(self, event):
        self.doubleClicked.emit()


class _Bridge(QObject):
    started = Signal(int, str)


class GamingPage(QWidget):
    exitRequested = Signal()
    fullscreenRequested = Signal()

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.settings = window.settings
        for k, v in GAMING_DEFAULTS.items():
            self.settings.setdefault(k, v)
        self.engine = None
        self.active = False
        self.running = False
        self._starting = False
        self._last_stats = None
        self._fps = 0.0
        self._fs = False
        self._last_cursor = QPoint()
        self._last_move = 0.0
        self.bridge = _Bridge()
        self.bridge.started.connect(self._on_started)
        self._build()

        self.stats_timer = QTimer(self)
        self.stats_timer.setInterval(500)
        self.stats_timer.timeout.connect(self._tick)
        self.retry_timer = QTimer(self)
        self.retry_timer.setSingleShot(True)
        self.retry_timer.setInterval(2000)
        self.retry_timer.timeout.connect(self._try_start)
        self.fs_timer = QTimer(self)
        self.fs_timer.setInterval(120)
        self.fs_timer.timeout.connect(self._fullscreen_tick)

    # ------------------------------------------------------------------ UI
    def _tool(self, tip, slot, checkable=False):
        b = QToolButton()
        b.setToolTip(tip)
        b.setFixedSize(34, 34)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setCheckable(checkable)
        b.clicked.connect(slot)
        return b

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Barra superior
        self.bar = QFrame()
        self.bar.setObjectName("GamingBar")
        bl = QHBoxLayout(self.bar)
        bl.setContentsMargins(14, 6, 10, 6)
        bl.setSpacing(8)
        self.bar_icon = QLabel()
        self.bar_icon.setFixedSize(22, 22)
        title = QLabel("GAMING MODE")
        title.setObjectName("GamingTitle")
        self.status = QLabel("Preparando…")
        self.status.setObjectName("GamingStatus")
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.btn_mute = self._tool("Silenciar el audio de la consola  (M)", self.toggle_mute, checkable=True)
        self.btn_settings = self._tool("Ajustes y rendimiento", self.toggle_panel, checkable=True)
        self.btn_fs = self._tool("Pantalla completa  (F)", self.fullscreenRequested.emit)
        self.btn_exit = QPushButton("  Salir")
        self.btn_exit.setToolTip("Volver al reproductor  (Ctrl+G)")
        self.btn_exit.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_exit.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_exit.clicked.connect(self.exitRequested.emit)
        bl.addWidget(self.bar_icon)
        bl.addWidget(title)
        bl.addSpacing(10)
        bl.addWidget(self.status, 1)
        for w in (self.btn_mute, self.btn_settings, self.btn_fs):
            bl.addWidget(w)
        bl.addSpacing(4)
        bl.addWidget(self.btn_exit)
        root.addWidget(self.bar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.stack = QStackedWidget()
        self.stack.setObjectName("GamingStage")

        # Mensaje (buscando / sin capturadora / error)
        self.message = QWidget()
        ml = QVBoxLayout(self.message)
        ml.addStretch(1)
        self.msg_icon = QLabel()
        self.msg_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.msg_title = QLabel()
        self.msg_title.setObjectName("GamingMsgTitle")
        self.msg_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.msg_text = QLabel()
        self.msg_text.setObjectName("GamingMsgText")
        self.msg_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.msg_text.setWordWrap(True)
        for w in (self.msg_icon, self.msg_title, self.msg_text):
            ml.addWidget(w)
        ml.addStretch(1)
        self.stack.addWidget(self.message)

        self.surface = NativeSurface()
        self.surface.resized.connect(self._on_surface_resized)
        self.surface.doubleClicked.connect(self.fullscreenRequested.emit)
        self.stack.addWidget(self.surface)
        body.addWidget(self.stack, 1)

        self.panel = self._build_panel()
        self.panel.hide()
        body.addWidget(self.panel)
        root.addLayout(body, 1)

    def _section(self, lay, text):
        lab = QLabel(text.upper())
        lab.setObjectName("GamingSection")
        lay.addSpacing(6)
        lay.addWidget(lab)

    def _combo(self, items, key, option):
        c = QComboBox()
        c.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for text, value in items:
            c.addItem(text, value)
        idx = c.findData(self.settings.get(key))
        c.setCurrentIndex(max(0, idx))
        c.currentIndexChanged.connect(lambda _i, c=c, key=key, option=option: self._set(key, option, c.currentData()))
        return c

    def _build_panel(self):
        panel = QFrame()
        panel.setObjectName("GamingPanel")
        panel.setFixedWidth(320)
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        inner.setObjectName("GamingPanelInner")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(18, 12, 18, 18)
        lay.setSpacing(8)

        self._section(lay, "Imagen")
        lay.addWidget(QLabel("Rango de color"))
        self.cmb_range = self._combo([("Automático (medido en la señal)", 0), ("Limitado (16–235)", 1),
                                      ("Completo (0–255)", 2)], "gaming_range", "range")
        lay.addWidget(self.cmb_range)
        lay.addWidget(QLabel("Matriz de color"))
        self.cmb_matrix = self._combo([("Automática", 0), ("BT.709 (HD)", 1), ("BT.601 (SD / JPEG)", 2)],
                                      "gaming_matrix", "matrix")
        lay.addWidget(self.cmb_matrix)
        lay.addWidget(QLabel("Escalado"))
        self.cmb_scaling = self._combo([("Suave", 1), ("Píxel exacto", 0),
                                         ("RTX Video Super Resolution (NVIDIA)", 2)], "gaming_scaling", "scaling")
        lay.addWidget(self.cmb_scaling)
        hint = QLabel("RTX Video Super Resolution mejora la imagen al agrandarla (gráficas RTX). Actívalo también "
                      "en la NVIDIA App: Sistema › Vídeo › Superresolución.")
        hint.setObjectName("SectionHint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        hint = QLabel("Si los negros se ven grises o las sombras se pierden, prueba a cambiar el rango de color. "
                      "Puedes compararlo con la tele a través del HDMI OUT de la capturadora.")
        hint.setObjectName("SectionHint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self._section(lay, "Latencia")
        lay.addWidget(QLabel("Prioridad"))
        self.cmb_smooth = QComboBox()
        self.cmb_smooth.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for text, value in [("Fluidez (60 fps)", 1), ("Nitidez (máxima resolución)", 0)]:
            self.cmb_smooth.addItem(text, value)
        self.cmb_smooth.setCurrentIndex(max(0, self.cmb_smooth.findData(self.settings.get("gaming_smooth", 1))))
        self.cmb_smooth.currentIndexChanged.connect(self._on_smooth)
        lay.addWidget(self.cmb_smooth)
        hint = QLabel("Algunas capturadoras anuncian 1080p a 60 fps pero solo dan 30. En «Fluidez», Ponyta lo "
                      "detecta y baja la resolución lo justo para ir a 60.")
        hint.setObjectName("SectionHint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.chk_vsync = QCheckBox("Sin tearing (sincronización vertical)")
        self.chk_vsync.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.chk_vsync.setChecked(bool(self.settings.get("gaming_vsync", 1)))
        self.chk_vsync.toggled.connect(lambda on: self._set("gaming_vsync", "vsync", 1 if on else 0))
        lay.addWidget(self.chk_vsync)
        hint = QLabel("Desactívalo para la latencia mínima. Puede verse una línea de corte si tu pantalla "
                      "no tiene G-Sync / FreeSync.")
        hint.setObjectName("SectionHint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self._section(lay, "Audio")
        row = QHBoxLayout()
        self.vol = QSlider(Qt.Orientation.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.vol.setValue(int(self.settings.get("gaming_volume", 100)))
        self.vol.valueChanged.connect(self._on_volume)
        self.vol_label = QLabel(f"{self.vol.value()} %")
        self.vol_label.setFixedWidth(40)
        row.addWidget(self.vol, 1)
        row.addWidget(self.vol_label)
        lay.addLayout(row)

        self._section(lay, "Rendimiento")
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(5)
        self.stat_labels = {}
        rows = [("device", "Capturadora"), ("signal", "Señal"), ("format", "Formato"), ("fps", "Fotogramas"),
                ("latency", "Retraso de Ponyta"), ("color", "Color"), ("scaler", "Escalado"), ("adapter", "Gráfica"),
                ("audio", "Audio"), ("audio_out", "Sale por")]
        for i, (key, text) in enumerate(rows):
            name = QLabel(text)
            name.setObjectName("StatName")
            value = QLabel("—")
            value.setObjectName("StatValue")
            value.setWordWrap(True)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            grid.addWidget(name, i, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(value, i, 1)
            self.stat_labels[key] = value
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        hint = QLabel("«Retraso de Ponyta» es lo que tarda el fotograma desde que sale de la capturadora hasta "
                      "la pantalla. La capturadora y el monitor añaden lo suyo.")
        hint.setObjectName("SectionHint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch(1)
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        return panel

    def set_theme(self, pal):
        self.pal = pal
        self.bar_icon.setPixmap(icons.pixmap("gamepad", pal["accent"], 44).scaled(
            22, 22, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self.btn_settings.setIcon(icons.icon("settings", pal["text"]))
        self.btn_exit.setIcon(icons.icon("exit", pal["text"]))
        self.msg_icon.setPixmap(icons.pixmap("gamepad", pal["dim"], 96))
        self._update_mute_icon()
        self._update_fs_icon()

    def _update_mute_icon(self):
        muted = self.btn_mute.isChecked()
        self.btn_mute.setIcon(icons.icon("mute" if muted else "volume", self.pal["accent"] if muted else self.pal["text"]))

    def _update_fs_icon(self):
        self.btn_fs.setIcon(icons.icon("exit_fullscreen" if self._fs else "fullscreen", self.pal["text"]))
        self.btn_fs.setToolTip("Salir de pantalla completa  (Esc)" if self._fs else "Pantalla completa  (F)")

    def _show_message(self, title, text):
        self.msg_title.setText(title)
        self.msg_text.setText(text)
        self.stack.setCurrentWidget(self.message)

    # ------------------------------------------------------------------ opciones
    def _set(self, key, option, value):
        self.settings[key] = value
        if self.engine and self.engine.available:
            self.engine.set_option(option, value)
        self.window.save_settings()

    def _apply_options(self):
        e = self.engine
        e.set_option("range", self.settings["gaming_range"])
        e.set_option("matrix", self.settings["gaming_matrix"])
        e.set_option("vsync", self.settings["gaming_vsync"])
        e.set_option("scaling", self.settings["gaming_scaling"])
        e.set_option("volume", self.settings["gaming_volume"] / 100.0)
        e.set_option("mute", 1 if self.settings["gaming_mute"] else 0)

    def _on_smooth(self, _index):
        self.settings["gaming_smooth"] = self.cmb_smooth.currentData()
        self.window.save_settings()
        if self.running:   # el modo de captura se elige al arrancar: se reinicia la captura
            self.stats_timer.stop()
            self.engine.stop()
            self.running = False
            self._fps = 0.0
            self._try_start()

    def _on_volume(self, v):
        self.vol_label.setText(f"{v} %")
        self.settings["gaming_volume"] = v
        if self.engine and self.engine.available:
            self.engine.set_option("volume", v / 100.0)

    def toggle_mute(self):
        if self.sender() is not self.btn_mute:
            self.btn_mute.setChecked(not self.btn_mute.isChecked())
        muted = self.btn_mute.isChecked()
        self._set("gaming_mute", "mute", 1 if muted else 0)
        self._update_mute_icon()

    def toggle_panel(self):
        show = not self.panel.isVisible()
        self.panel.setVisible(show)
        self.btn_settings.setChecked(show)

    # ------------------------------------------------------------------ ciclo de vida
    def start(self):
        self.active = True
        self.btn_mute.setChecked(bool(self.settings.get("gaming_mute")))
        self._update_mute_icon()
        if self.engine is None:
            self.engine = gaming.Engine()
        if not self.engine.available:
            self._show_message("El Gaming Mode no está disponible", self.engine.error)
            self.status.setText("Motor no disponible")
            return
        self._try_start()

    def _try_start(self):
        if not self.active or self._starting or self.running:
            return
        self._starting = True
        if self.stack.currentWidget() is not self.surface:
            self._show_message("Buscando tu capturadora…", "Conéctala por USB y enciende la consola.")
        self.status.setText("Buscando capturadora…")
        hwnd = int(self.surface.winId())
        threading.Thread(target=self._start_worker, args=(hwnd,), daemon=True).start()

    def _start_worker(self, hwnd):
        try:
            self.engine.set_option("smooth", self.settings.get("gaming_smooth", 1))
            r = self.engine.start(hwnd, "", 2160, True)
            err = self.engine.last_error() if r != 0 else ""
        except Exception as e:  # nunca debe tumbar la interfaz
            r, err = -2, str(e)
        self.bridge.started.emit(r, err)

    def _on_started(self, result, error):
        self._starting = False
        if not self.active:
            self.engine.stop()
            return
        if result == 0:
            self.running = True
            self._apply_options()
            self.stack.setCurrentWidget(self.surface)
            self.engine.resize(*self.surface.physical_size())
            self._last_stats = None
            self.stats_timer.start()
            logging.info("Gaming Mode: captura iniciada.")
        else:
            if result == gaming.NO_DEVICE:
                self._show_message("Conecta tu capturadora",
                                   "Conéctala por USB al PC y la consola a su HDMI IN. Ponyta la detecta sola "
                                   "en cuanto aparezca: no hace falta elegir nada.")
                self.status.setText("Esperando una capturadora…")
            else:
                self._show_message("No se pudo iniciar la captura", error or "Error desconocido.")
                self.status.setText("Error")
                logging.warning(f"Gaming Mode: {error}")
            self.retry_timer.start()

    def stop(self):
        self.active = False
        self.retry_timer.stop()
        self.stats_timer.stop()
        self.set_fullscreen_mode(False)
        if self.engine and self.engine.available and not self._starting:
            self.engine.stop()
        self.running = False
        self.window.save_settings()

    def _on_surface_resized(self, w, h):
        if self.running and self.engine:
            self.engine.resize(w, h)

    # ------------------------------------------------------------------ estadisticas
    def _tick(self):
        s = self.engine.stats()
        if not s.get("running"):
            return
        prev = self._last_stats
        if prev and s["seconds"] > prev["seconds"]:
            inst = (s["frames"] - prev["frames"]) / (s["seconds"] - prev["seconds"])
            self._fps = inst if self._fps == 0 else self._fps * 0.6 + inst * 0.4
        self._last_stats = s
        state = s.get("capture_state")
        if state in (3, 4):   # error o desconectada: volver a buscar sola
            self.stats_timer.stop()
            self.engine.stop()
            self.running = False
            self._fps = 0.0
            self._show_message("Se perdió la capturadora", (s.get("error") or "") + "\nBuscando de nuevo…")
            self.retry_timer.start()
            return
        no_signal = prev is not None and s["frames"] == prev["frames"]
        res = f"{s['width']}×{s['height']}" if s.get("width") else "—"
        lat = s.get("latency_avg_ms", 0.0)
        if no_signal:
            self.status.setText(f"{s.get('device', '')}  ·  sin señal: enciende la consola")
        else:
            self.status.setText(f"{s.get('device', '')}  ·  {res}  ·  {self._fps:.0f} fps  ·  {lat:.1f} ms")
        if self.panel.isVisible():
            L = self.stat_labels
            L["device"].setText(s.get("device", "—"))
            L["signal"].setText("Sin señal" if no_signal else f"{res} a {s.get('fps_nominal', 0):.0f} Hz")
            L["format"].setText(s.get("format", "—"))
            real = s.get("fps_real", 0)
            L["fps"].setText(f"{self._fps:.1f} por segundo" +
                             (f" (la capturadora da {real:.0f})" if real and real < s.get("fps_nominal", 0) * 0.7 else ""))
            L["latency"].setText(f"{lat:.2f} ms" + (" · sin tearing" if self.settings["gaming_vsync"] else
                                                    " · latencia mínima"))
            L["color"].setText(f"{MATRIX_NAMES.get(s.get('matrix'), '—')} · {RANGE_NAMES.get(s.get('range'), '—')}")
            L["adapter"].setText(s.get("adapter", "—"))
            L["scaler"].setText(s.get("scaler", "—") or "—")
            astate = s.get("audio_state")
            L["audio"].setText({1: s.get("audio_device", ""), 2: "Sin audio emparejado",
                                3: "Error: " + s.get("error", "")}.get(astate, "—"))
            L["audio_out"].setText(s.get("audio_output", "—") or "—")

    # ------------------------------------------------------------------ pantalla completa
    def set_fullscreen_mode(self, on):
        self._fs = on
        self._update_fs_icon()
        if on:
            self._last_move = time.monotonic()
            self._last_cursor = QCursor.pos()
            self.fs_timer.start()
        else:
            self.fs_timer.stop()
            self.bar.show()
            self.surface.unsetCursor()

    def _fullscreen_tick(self):
        pos = QCursor.pos()
        local = self.mapFromGlobal(pos)
        if pos != self._last_cursor:
            self._last_cursor = pos
            self._last_move = time.monotonic()
            self.surface.unsetCursor()
            if local.y() <= 10:
                self.bar.show()
        idle = time.monotonic() - self._last_move
        over_bar = self.bar.isVisible() and local.y() <= self.bar.height() + 4
        if idle > 2.5 and not over_bar and not self.panel.isVisible():
            self.bar.hide()
            self.surface.setCursor(Qt.CursorShape.BlankCursor)
