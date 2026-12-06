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

from PySide6.QtCore import QObject, QPoint, QPropertyAnimation, QRectF, Qt, QTimer, Property, Signal
from PySide6.QtGui import QColor, QCursor, QPainter
from PySide6.QtWidgets import (QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QSizePolicy, QSlider, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

import ponyta_gaming as gaming
import ponyta_icons as icons

GAMING_DEFAULTS = {
    "gaming_range": 0,       # 0 auto, 1 limitado, 2 completo
    "gaming_matrix": 0,      # 0 auto, 1 BT.709, 2 BT.601
    "gaming_perf": 0,        # panel de rendimiento y temperaturas (solo mide si esta encendido)
    "gaming_vsync": 1,       # 1 sin tearing, 0 latencia minima
    "gaming_smooth": 1,      # 1 priorizar 60 fps, 0 maxima resolucion (lo decide gaming_mode)
    "gaming_mode": "",       # "" automatico, o "alto:tipo" con tipo n60 (nativo 60), n30 (nativo lento), fg
    "gaming_framegen": 0,    # 0 apagada, 1 fijar a 60, 2 libre (al refresco de la pantalla)
    "gaming_fg_engine": 0,   # 0 Galope (propio), 1 AMD FSR 3 (experimental)
    "gaming_caps": {},       # fps reales medidos por capturadora y resolucion: {"nombre": {"1080": 30.0}}
    "gaming_scaling": 3,     # 3 AMD FSR 1, 1 suave, 0 pixel exacto, 2 RTX VSR, 5 DLSS, 4 sin reescalado (ninguno marcado)
    "gaming_volume": 100,
    "gaming_mute": False,
}

RANGE_NAMES = {1: "Completo (0–255)", 2: "Limitado (16–235)"}
MATRIX_NAMES = {1: "BT.709", 2: "BT.601"}
STD_HEIGHTS = (2160, 1440, 1080, 720)   # resoluciones de consola; el resto de modos del driver no se ofrecen


def tier_name(h):
    return "4K" if h == 2160 else f"{h}p"


def parse_tiers(text):
    """'1200:60,1080:60,720:60' (lo que anuncia el driver) -> [(1080, 60.0), (720, 60.0)]."""
    adv = {}
    for item in (text or "").split(","):
        h, _, f = item.partition(":")
        if h.isdigit():
            adv[int(h)] = float(f or 0)
    tiers = [(h, adv[h]) for h in STD_HEIGHTS if h in adv]
    if not tiers and adv:   # capturadoras raras: al menos la mayor que ofrezca
        h = max(adv)
        tiers = [(h, adv[h])]
    return tiers


def mode_options(tiers, caps):
    """Opciones de captura que de verdad funcionan con esta capturadora.

    El driver anuncia modos que luego no cumple (el MS2109 dice 1080p60 y da 30), asi que lo que
    decide es lo medido: un modo nativo de 60 solo se ofrece si la capturadora los da de verdad (o
    aun no se ha medido); si no, queda bloqueado y se ofrecen su velocidad real y la generacion
    de fotogramas para llegar a 60. Devuelve [(clave, titulo, descripcion, bloqueado)]."""
    out = []
    for i, (h, adv) in enumerate(tiers):
        name = tier_name(h)
        real = caps.get(str(h))
        if adv >= 50 and (real is None or real >= adv * 0.85):
            sub = "Nativo" if real else "Nativo · se comprueba al elegirlo"
            if i > 0:
                sub = "60 reales · la capturadora reduce la imagen" if real else "Reduce la imagen · se comprueba al elegirlo"
            out.append((f"{h}:n60", f"{name} · 60 fps", sub, False))
            continue
        if adv >= 50:
            out.append((f"{h}:n60", f"{name} · 60 fps", f"No disponible: tu capturadora da {real:.0f} fps", True))
        elif i == 0:
            out.append((f"{h}:n60", f"{name} · 60 fps", "No disponible: tu capturadora no lo ofrece", True))
        slow = real if real else adv
        out.append((f"{h}:n30", f"{name} · {slow:.0f} fps", "Nativo, sin efectos", False))
        out.append((f"{h}:fg", f"{name} · Generación → 60", "Fotogramas intermedios · ≈+20 ms", False))
    return out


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


class ToggleSwitch(QWidget):
    """Interruptor deslizante (mas claro que una casilla)."""
    toggled = Signal(bool)

    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self._checked = checked
        self._pos = 1.0 if checked else 0.0
        self._on, self._off, self._knob = QColor("#e8541e"), QColor("#3a3a3f"), QColor("#ffffff")
        self.setFixedSize(40, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(140)

    def set_colors(self, on, off, knob):
        self._on, self._off, self._knob = QColor(on), QColor(off), QColor(knob)
        self.update()

    def isChecked(self):
        return self._checked

    def setChecked(self, on):
        if on != self._checked:
            self._checked = on
            self._anim.stop()
            self._anim.setEndValue(1.0 if on else 0.0)
            self._anim.start()
            self.toggled.emit(on)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setChecked(not self._checked)

    def _get_knob(self):
        return self._pos

    def _set_knob(self, v):
        self._pos = v
        self.update()

    knob = Property(float, _get_knob, _set_knob)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        c = QColor(self._off)
        on = QColor(self._on)
        t = self._pos
        c.setRgbF(c.redF() + (on.redF() - c.redF()) * t, c.greenF() + (on.greenF() - c.greenF()) * t,
                  c.blueF() + (on.blueF() - c.blueF()) * t)
        p.setBrush(c)
        if not self.isEnabled():
            p.setOpacity(0.45)
        r = QRectF(0, 0, self.width(), self.height())
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 6
        p.setBrush(self._knob)
        p.drawEllipse(QRectF(3 + (r.width() - d - 6) * t, 3, d, d))


class OptionTile(QFrame):
    """Mosaico seleccionable con titulo y una linea de descripcion."""
    clicked = Signal()

    def __init__(self, title, subtitle, parent=None):
        super().__init__(parent)
        self.setObjectName("OptionTile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("selected", False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(1)
        t = QLabel(title)
        t.setObjectName("TileTitle")
        sub = QLabel(subtitle)
        sub.setObjectName("TileSub")
        sub.setWordWrap(True)
        for w in (t, sub):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lay.addWidget(w)

    def set_locked(self, on, tip=""):
        self.setProperty("locked", on)
        self.setCursor(Qt.CursorShape.ForbiddenCursor if on else Qt.CursorShape.PointingHandCursor)
        if tip:
            self.setToolTip(tip)
        self.set_selected(False)

    def set_selected(self, on):
        self.setProperty("selected", on)
        self.style().unpolish(self)
        self.style().polish(self)
        for child in self.findChildren(QLabel):
            child.style().unpolish(child)
            child.style().polish(child)

    def mouseReleaseEvent(self, event):
        if (event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint())
                and not self.property("locked")):
            self.clicked.emit()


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
        self._shown_fps = 0.0
        self._run_cfg = None       # (alto maximo, fluidez) con el que se arranco la captura
        self._tiers_text = None
        self._mode_tiles = {}
        self._device = ""
        self._fs = False
        self._last_cursor = QPoint()
        self._last_move = 0.0
        self.bridge = _Bridge()
        self.bridge.started.connect(self._on_started)
        self._perf_wanted = False
        self.perf_timer = QTimer(self)   # solo corre con el panel abierto y la opcion encendida
        self.perf_timer.setInterval(1000)
        self.perf_timer.timeout.connect(self._perf_tick)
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

    # ------------------------------------------------------------------ panel de ajustes
    def _card(self, lay, title, subtitle=""):
        """Tarjeta con titulo; devuelve el layout donde van sus controles."""
        card = QFrame()
        card.setObjectName("GamingCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 12, 14, 14)
        cl.setSpacing(8)
        head = QLabel(title)
        head.setObjectName("GamingCardTitle")
        cl.addWidget(head)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setObjectName("SectionHint")
            sub.setWordWrap(True)
            cl.addWidget(sub)
        lay.addWidget(card)
        return cl

    def _segmented(self, items, key, on_change):
        """Botones unidos (como un interruptor de varias posiciones)."""
        box = QFrame()
        box.setObjectName("Segmented")
        hl = QHBoxLayout(box)
        hl.setContentsMargins(3, 3, 3, 3)
        hl.setSpacing(2)
        group = QButtonGroup(box)
        group.setExclusive(True)
        current = self.settings.get(key)
        for text, value in items:
            b = QPushButton(text)
            b.setObjectName("SegButton")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setChecked(value == current)
            b.setProperty("value", value)
            group.addButton(b)
            hl.addWidget(b, 1)
        group.buttonClicked.connect(lambda b: on_change(b.property("value")))
        box.group = group
        return box

    def _switch_row(self, text, hint, key, on_change):
        row = QHBoxLayout()
        row.setSpacing(10)
        texts = QVBoxLayout()
        texts.setSpacing(1)
        t = QLabel(text)
        t.setObjectName("GamingOption")
        texts.addWidget(t)
        if hint:
            h = QLabel(hint)
            h.setObjectName("SectionHint")
            h.setWordWrap(True)
            texts.addWidget(h)
        sw = ToggleSwitch(bool(self.settings.get(key)))
        sw.toggled.connect(on_change)
        row.addLayout(texts, 1)
        row.addWidget(sw, 0, Qt.AlignmentFlag.AlignTop)
        return row, sw

    def _build_panel(self):
        panel = QFrame()
        panel.setObjectName("GamingPanel")
        panel.setFixedWidth(340)
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("GamingPanelInner")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(14, 14, 14, 18)
        lay.setSpacing(12)

        # Cifras en vivo
        tiles = QHBoxLayout()
        tiles.setSpacing(8)
        self.live = {}
        for key, unit in (("fps", "fps"), ("lat", "ms de retraso"), ("res", "resolución")):
            t = QFrame()
            t.setObjectName("StatTile")
            tl = QVBoxLayout(t)
            tl.setContentsMargins(10, 8, 10, 8)
            tl.setSpacing(0)
            v = QLabel("—")
            v.setObjectName("StatBig")
            u = QLabel(unit)
            u.setObjectName("StatUnit")
            tl.addWidget(v)
            tl.addWidget(u)
            tiles.addWidget(t, 1)
            self.live[key] = v
        lay.addLayout(tiles)

        # Escalado: mosaicos que se eligen con un clic
        cl = self._card(lay, "Calidad de imagen", "Cómo se agranda la imagen de la consola hasta tu pantalla. "
                                                   "Vuelve a pulsar la opción marcada para no reescalar nada.")
        grid = QGridLayout()
        grid.setSpacing(8)
        self.scale_tiles = {}
        options = [(3, "AMD FSR", "Más nítido · ligero"), (1, "Suave", "El más ligero"),
                   (0, "Píxel exacto", "Para juegos retro"), (2, "RTX VSR", "NVIDIA · gasta más"),
                   (5, "NVIDIA DLSS", "RTX · reconstruye detalle")]
        for i, (value, title, sub) in enumerate(options):
            tile = OptionTile(title, sub)
            tile.clicked.connect(lambda v=value: self._choose_scaling(4 if self.settings.get("gaming_scaling") == v else v))
            grid.addWidget(tile, i // 2, i % 2)
            self.scale_tiles[value] = tile
        self.scale_tiles[3].setToolTip("AMD FidelityFX Super Resolution 1: bordes más definidos casi sin gasto. "
                                       "Funciona en cualquier gráfica.")
        self.scale_tiles[2].setToolTip("RTX Video Super Resolution (gráficas NVIDIA RTX). Se ve muy bien, pero hace "
                                       "trabajar mucho más a la gráfica.\nHay que activarlo también en la NVIDIA App: "
                                       "Sistema › Vídeo › Superresolución.")
        self.scale_tiles[5].setToolTip("NVIDIA DLSS (gráficas RTX). Solo agranda la imagen: no genera fotogramas.\n"
                                       "La primera vez tarda un par de segundos en cargar. Usa más memoria que "
                                       "AMD FSR (unos 400 MB).")
        cl.addLayout(grid)
        self.scale_live = QLabel()
        self.scale_live.setObjectName("GamingOption")
        self.scale_live.setWordWrap(True)
        cl.addWidget(self.scale_live)
        self.scale_warn = QLabel("La Superresolución está apagada en la NVIDIA App, así que RTX VSR no hace nada. "
                                 "Actívala en NVIDIA App › Sistema › Vídeo › Superresolución, o usa AMD FSR.")
        self.scale_warn.setObjectName("GamingWarn")
        self.scale_warn.setWordWrap(True)
        self.scale_warn.hide()
        cl.addWidget(self.scale_warn)
        self._choose_scaling(self.settings.get("gaming_scaling", 3), save=False)

        # Senal: solo lo que la capturadora da de verdad
        cl = self._card(lay, "Señal de la consola", "Solo aparecen los modos que tu capturadora da de verdad: "
                                                     "Ponyta los mide, porque el driver a veces promete más.")
        self.mode_box = QWidget()
        self.mode_grid = QGridLayout(self.mode_box)
        self.mode_grid.setContentsMargins(0, 0, 0, 0)
        self.mode_grid.setSpacing(8)
        cl.addWidget(self.mode_box)
        self._rebuild_modes()
        self.mode_note = QLabel()
        self.mode_note.setObjectName("GamingWarn")
        self.mode_note.setWordWrap(True)
        self.mode_note.hide()
        cl.addWidget(self.mode_note)
        recheck = QPushButton("Volver a comprobar mi capturadora")
        recheck.setObjectName("LinkButton")
        recheck.setCursor(Qt.CursorShape.PointingHandCursor)
        recheck.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        recheck.setToolTip("Olvida lo medido y vuelve a probar los modos de 60 fps (con la consola encendida).")
        recheck.clicked.connect(self._recheck_caps)
        cl.addWidget(recheck, 0, Qt.AlignmentFlag.AlignLeft)
        row, self.sw_vsync = self._switch_row("Sin cortes en la imagen", "Apágalo para el mínimo retraso posible.",
                                              "gaming_vsync",
                                              lambda on: self._set("gaming_vsync", "vsync", 1 if on else 0))
        cl.addLayout(row)

        # Generacion de fotogramas
        cl = self._card(lay, "Generación de fotogramas", "Inventa fotogramas intermedios cuando el juego va más "
                                                          "lento que tu pantalla (por ejemplo, de 30 a 60).")
        self.seg_fg = self._segmented([("Apagada", 0), ("Fijar a 60", 1), ("Libre", 2)], "gaming_framegen",
                                      self._on_framegen)
        self.seg_fg.group.buttons()[0].setToolTip("Sin generación: se ven los fotogramas que da la consola.")
        self.seg_fg.group.buttons()[1].setToolTip("Siempre 60 fps, también en pantallas de 120 o 144 Hz.")
        self.seg_fg.group.buttons()[2].setToolTip("Hasta el refresco de tu pantalla (120, 144 Hz…). Gasta más.")
        cl.addWidget(self.seg_fg)
        lab = QLabel("Motor")
        lab.setObjectName("GamingOption")
        cl.addWidget(lab)
        engines = QGridLayout()
        engines.setSpacing(8)
        self.engine_tiles = {}
        for i, (value, title, sub, tip) in enumerate([
                (0, "Galope Frame Generation", "Creado para Ponyta · cualquier velocidad",
                 "Galope Frame Generation: creado para Ponyta. Calcula el movimiento entre dos fotogramas reales de "
                 "la consola y dibuja los de en medio. Funciona en cualquier gráfica y sirve para cualquier "
                 "velocidad (30, 40, 45 fps…)."),
                (1, "AMD FSR 3", "Experimental · solo de 30 a 60",
                 "AMD FSR 3 (experimental): la generación de AMD, pensada para juegos que le dan la profundidad de "
                 "cada píxel. Con un vídeo no la tiene, así que puede deformar algunas zonas.\nSolo inventa el "
                 "fotograma de en medio (de 30 a 60). Usa unos 250 MB más de memoria.")]):
            tile = OptionTile(title, sub)
            tile.setToolTip(tip)
            tile.clicked.connect(lambda v=value: self._choose_engine(v))
            engines.addWidget(tile, 0, i)
            self.engine_tiles[value] = tile
        cl.addLayout(engines)
        self._choose_engine(self.settings.get("gaming_fg_engine", 0), save=False)
        self.fg_live = QLabel()
        self.fg_live.setObjectName("GamingOption")
        self.fg_live.setWordWrap(True)
        cl.addWidget(self.fg_live)
        hint = QLabel("Añade unos 20 ms de retraso (medio fotograma del juego). Si el juego ya va a 60 no hace nada. "
                      "Si en Calidad de imagen tienes RTX VSR o NVIDIA DLSS, mientras genera se usa AMD FSR.")
        hint.setObjectName("SectionHint")
        hint.setWordWrap(True)
        cl.addWidget(hint)

        # Audio
        cl = self._card(lay, "Audio de la consola")
        row = QHBoxLayout()
        row.setSpacing(10)
        self.vol_icon = QLabel()
        self.vol_icon.setFixedSize(18, 18)
        self.vol = QSlider(Qt.Orientation.Horizontal)
        self.vol.setObjectName("GamingVolume")
        self.vol.setRange(0, 100)
        self.vol.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.vol.setValue(int(self.settings.get("gaming_volume", 100)))
        self.vol.valueChanged.connect(self._on_volume)
        self.vol.sliderReleased.connect(self.window.save_settings)
        self.vol_label = QLabel(f"{self.vol.value()} %")
        self.vol_label.setObjectName("StatUnit")
        self.vol_label.setFixedWidth(38)
        self.vol_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.vol_icon)
        row.addWidget(self.vol, 1)
        row.addWidget(self.vol_label)
        cl.addLayout(row)

        # Rendimiento y temperaturas (opcional)
        cl = self._card(lay, "Rendimiento y temperaturas")
        row, self.sw_perf = self._switch_row("Mostrar en este panel",
                                             "Mide la gráfica y la CPU una vez por segundo, solo mientras este "
                                             "panel está abierto.", "gaming_perf", self._on_perf)
        cl.addLayout(row)
        self.perf_box = QWidget()
        grid = QGridLayout(self.perf_box)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        self.perf_labels = {}
        self.perf_names = {}
        rows = [("gpu", "Gráfica"), ("temp", "Temperatura"), ("power", "Consumo"), ("load", "Uso de gráfica"),
                ("vram", "Memoria de vídeo"), ("clock", "Reloj"), ("fan", "Ventilador"), ("cpu", "Procesador"),
                ("ram", "Memoria")]
        for i, (key, text) in enumerate(rows):
            name = QLabel(text)
            name.setObjectName("StatName")
            value = QLabel("—")
            value.setObjectName("GamingOption")
            value.setWordWrap(True)
            grid.addWidget(name, i, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(value, i, 1)
            self.perf_labels[key] = value
            self.perf_names[key] = name
        grid.setColumnStretch(1, 1)
        self.perf_note = QLabel("")
        self.perf_note.setObjectName("SectionHint")
        self.perf_note.setWordWrap(True)
        grid.addWidget(self.perf_note, len(rows), 0, 1, 2)
        cl.addWidget(self.perf_box)
        self.perf_box.setVisible(bool(self.settings.get("gaming_perf")))

        # Color (avanzado, plegado)
        cl = self._fold(lay, "Color", "Normalmente se acierta solo. Cámbialo si los negros se ven grises o "
                                      "las sombras se pierden (compáralo con la tele por el HDMI OUT).")
        lab = QLabel("Rango")
        lab.setObjectName("GamingOption")
        cl.addWidget(lab)
        self.seg_range = self._segmented([("Auto", 0), ("Limitado", 1), ("Completo", 2)], "gaming_range",
                                         lambda v: self._set("gaming_range", "range", v))
        cl.addWidget(self.seg_range)
        lab = QLabel("Matriz")
        lab.setObjectName("GamingOption")
        cl.addWidget(lab)
        self.seg_matrix = self._segmented([("Auto", 0), ("BT.709", 1), ("BT.601", 2)], "gaming_matrix",
                                          lambda v: self._set("gaming_matrix", "matrix", v))
        cl.addWidget(self.seg_matrix)

        # Detalles tecnicos (plegado)
        cl = self._fold(lay, "Detalles técnicos")
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        self.stat_labels = {}
        rows = [("device", "Capturadora"), ("signal", "Señal"), ("format", "Formato"), ("fps", "Fotogramas"),
                ("game", "Juego"),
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
        cl.addLayout(grid)
        hint = QLabel("«Retraso de Ponyta» es lo que tarda cada fotograma desde la capturadora hasta la pantalla. "
                      "La capturadora y el monitor añaden lo suyo.")
        hint.setObjectName("SectionHint")
        hint.setWordWrap(True)
        cl.addWidget(hint)

        self._set_framegen(self.settings.get("gaming_framegen", 0))
        lay.addStretch(1)
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        return panel

    def _fold(self, lay, title, hint=""):
        """Tarjeta plegable para lo que casi nunca hace falta tocar."""
        card = QFrame()
        card.setObjectName("GamingCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 8, 14, 8)
        cl.setSpacing(8)
        head = QToolButton()
        head.setObjectName("FoldHead")
        head.setText(title)
        head.setCheckable(True)
        head.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        head.setArrowType(Qt.ArrowType.RightArrow)
        head.setCursor(Qt.CursorShape.PointingHandCursor)
        head.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        head.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 6)
        bl.setSpacing(8)
        if hint:
            h = QLabel(hint)
            h.setObjectName("SectionHint")
            h.setWordWrap(True)
            bl.addWidget(h)
        body.hide()

        def toggle(on):
            body.setVisible(on)
            head.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        head.toggled.connect(toggle)
        cl.addWidget(head)
        cl.addWidget(body)
        lay.addWidget(card)
        return bl

    def _choose_engine(self, value, save=True):
        if value not in self.engine_tiles:
            value = 0
        for v, tile in self.engine_tiles.items():
            tile.set_selected(v == value)
        if save:
            self._set("gaming_fg_engine", "fg_engine", value)

    def _choose_scaling(self, value, save=True):
        if value not in self.scale_tiles and value != 4:
            value = 3
        for v, tile in self.scale_tiles.items():
            tile.set_selected(v == value)
        if save:
            self._set("gaming_scaling", "scaling", value)

    def set_theme(self, pal):
        self.pal = pal
        self.bar_icon.setPixmap(icons.pixmap("gamepad", pal["accent"], 44).scaled(
            22, 22, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self.btn_settings.setIcon(icons.icon("settings", pal["text"]))
        self.btn_exit.setIcon(icons.icon("exit", pal["text"]))
        self.msg_icon.setPixmap(icons.pixmap("gamepad", pal["dim"], 96))
        self.vol_icon.setPixmap(icons.pixmap("volume", pal["muted"], 36).scaled(
            18, 18, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self.sw_vsync.set_colors(pal["accent"], pal["border_hi"], "#ffffff")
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
        e.set_option("framegen", self.settings.get("gaming_framegen", 0))
        e.set_option("fg_engine", self.settings.get("gaming_fg_engine", 0))

    # ------------------------------------------------------------------ modos de captura
    def _capture_cfg(self):
        """(alto maximo, fluidez) para arrancar segun el modo elegido."""
        # Nunca se baja de resolucion por cuenta propia: la consola manda la suya y se respeta.
        # Si la capturadora no da 60 ahi, se ofrecen las opciones y se elige (720p solo si se pide).
        h, _, kind = (self.settings.get("gaming_mode") or "").partition(":")
        return (int(h) if h.isdigit() else 2160), 0

    def _device_caps(self, device=None):
        caps = self.settings.setdefault("gaming_caps", {})
        return caps.setdefault(device or self._device or "", {})

    def _rebuild_modes(self):
        while self.mode_grid.count():
            w = self.mode_grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        self._mode_tiles = {}
        opts = mode_options(parse_tiers(self._tiers_text), self._device_caps())
        if not opts:
            wait = QLabel("Aparecerán en cuanto Ponyta detecte tu capturadora.")
            wait.setObjectName("SectionHint")
            wait.setWordWrap(True)
            self.mode_grid.addWidget(wait, 0, 0, 1, 2)
        for i, (key, title, sub, locked) in enumerate(opts):
            tile = OptionTile(title, sub)
            if locked:
                tile.set_locked(True, "Tu capturadora no llega a 60 fps reales en este modo. Usa su velocidad "
                                      "nativa o la generación de fotogramas para llegar a 60.")
            else:
                tile.clicked.connect(lambda k=key: self._choose_mode(k))
            self.mode_grid.addWidget(tile, i // 2, i % 2)
            self._mode_tiles[key] = tile
        self._highlight_mode()

    def _current_mode_key(self):
        mode = self.settings.get("gaming_mode") or ""
        if mode:
            return mode
        s = self._last_stats or {}   # automatico: la mayor resolucion, a lo que de la capturadora
        h = s.get("height", 0)
        real = self._device_caps().get(str(h))
        if real is not None and real < s.get("fps_nominal", 0) * 0.85:
            return f"{h}:fg" if self.settings.get("gaming_framegen") else f"{h}:n30"
        return f"{h}:n60"

    def _highlight_mode(self):
        cur = self._current_mode_key()
        for key, tile in self._mode_tiles.items():
            if not tile.property("locked"):
                tile.set_selected(key == cur)

    def _choose_mode(self, key):
        kind = key.partition(":")[2]
        self.settings["gaming_mode"] = key
        fg = self.settings.get("gaming_framegen", 0)
        if kind == "fg" and not fg:
            fg = 1
        elif kind == "n30":
            fg = 0
        self._set_framegen(fg)
        self.mode_note.hide()
        self._highlight_mode()
        self.window.save_settings()
        self._restart_if_needed()

    def _restart_if_needed(self):
        if self.running and self._capture_cfg() != self._run_cfg:   # el modo se elige al arrancar
            self.stats_timer.stop()
            self.engine.stop()
            self.running = False
            self._fps = 0.0
            self._try_start()

    def _recheck_caps(self):
        self.settings.setdefault("gaming_caps", {}).pop(self._device or "", None)
        self.settings["gaming_mode"] = ""
        self.mode_note.hide()
        self.window.save_settings()
        self._rebuild_modes()
        self._run_cfg = None
        self._restart_if_needed()

    def _set_framegen(self, value):
        self.settings["gaming_framegen"] = value
        # Con generacion la imagen va siempre sincronizada con la pantalla (un fotograma por refresco)
        self.sw_vsync.blockSignals(True)   # solo se muestra; no cambia la preferencia guardada
        self.sw_vsync.setChecked(bool(value) or bool(self.settings.get("gaming_vsync")))
        self.sw_vsync.blockSignals(False)
        self.sw_vsync.setEnabled(not value)
        self.sw_vsync.setToolTip("La generación de fotogramas siempre va sincronizada con tu pantalla." if value else "")
        for b in self.seg_fg.group.buttons():
            b.setChecked(b.property("value") == value)
        if self.engine and self.engine.available:
            self.engine.set_option("framegen", value)

    def _on_framegen(self, value):
        self._set_framegen(value)
        h, _, kind = (self.settings.get("gaming_mode") or "").partition(":")
        if kind == "n30" and value:
            self.settings["gaming_mode"] = f"{h}:fg"
        elif kind == "fg" and not value:
            self.settings["gaming_mode"] = f"{h}:n30"
        self._highlight_mode()
        self.window.save_settings()

    def _learn_probe(self, s):
        """Guarda lo que la capturadora da de verdad en cada resolucion (medido por el motor)."""
        probe = s.get("probe") or ""
        parts = probe.split(":")
        if len(parts) != 3 or probe == getattr(self, "_probe_seen", None):
            return
        self._probe_seen = probe
        h, adv, real = int(parts[0]), float(parts[1]), float(parts[2])
        if real < 5:   # sin imagen no se puede medir nada fiable
            return
        caps = self._device_caps()
        if caps.get(str(h)) == real:
            return
        caps[str(h)] = real
        self.window.save_settings()
        mode = self.settings.get("gaming_mode") or ""
        if adv >= 50 and real < adv * 0.85 and mode in ("", f"{h}:n60"):
            # El 60 nativo no se cumple: se sigue en esta resolucion a su velocidad real y se explica
            fg = self.settings.get("gaming_framegen")
            self.settings["gaming_mode"] = f"{h}:{'fg' if fg else 'n30'}"
            lower = [t for t, _ in parse_tiers(self._tiers_text) if t < h]
            alt = f" o {tier_name(lower[0])} · 60 (la capturadora reduce la imagen)" if lower else ""
            self.mode_note.setText(f"Tu capturadora da {real:.0f} fps reales a {tier_name(h)} aunque promete "
                                   f"{adv:.0f}. Sigues en {tier_name(h)} a {real:.0f} fps; para más fluidez elige "
                                   f"«Generación → 60»{alt}.")
            self.mode_note.show()
        self._rebuild_modes()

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
        self._update_perf()

    # ------------------------------------------------------------------ rendimiento y temperaturas
    def _on_perf(self, on):
        self.settings["gaming_perf"] = 1 if on else 0
        self.window.save_settings()
        self.perf_box.setVisible(on)
        self._update_perf()

    def _update_perf(self):
        """Mide solo si la opcion esta encendida, el panel se ve y el Gaming Mode esta abierto."""
        want = (bool(self.settings.get("gaming_perf")) and self.active and self.panel.isVisible()
                and self.engine is not None and self.engine.available)
        if want and not self.perf_timer.isActive():
            # Abrir NVML y los contadores tarda ~0,2 s: se hace aparte para no congelar la ventana
            engine = self.engine

            def warm_up():
                engine.perf()
                if not self._perf_wanted:   # se apago mientras arrancaba: no dejarlo abierto
                    engine.perf_stop()
            self._perf_wanted = True
            threading.Thread(target=warm_up, daemon=True).start()
            self.perf_timer.start()
        elif not want and self.perf_timer.isActive():
            self._perf_wanted = False
            self.perf_timer.stop()
            self.engine.perf_stop()   # suelta NVML y los contadores de Windows

    def _perf_tick(self):
        if not self.engine or not self.engine.available:
            return
        d = self.engine.perf()
        L = self.perf_labels

        def ok(k):
            v = d.get(k, -1)
            return isinstance(v, (int, float)) and v >= 0

        L["gpu"].setText(d.get("gpu_name") or "—")
        if ok("gpu_temp"):
            t = d["gpu_temp"]
            L["temp"].setText(f"{t:.0f} °C" + (" · caliente" if t >= 85 else " · templada" if t >= 75 else ""))
        else:
            L["temp"].setText("—")
        if ok("gpu_power_w"):
            lim = f" de {d['gpu_power_limit_w']:.0f} W" if ok("gpu_power_limit_w") else ""
            L["power"].setText(f"{d['gpu_power_w']:.1f} W{lim}")
        else:
            L["power"].setText("—")
        load = []
        if ok("gpu_util"):
            load.append(f"{d['gpu_util']:.0f} %")
        elif ok("gpu3d"):
            load.append(f"{d['gpu3d']:.0f} %")
        if ok("gpu3d_self"):
            load.append(f"Ponyta {d['gpu3d_self']:.0f} %")
        L["load"].setText(" · ".join(load) or "—")
        vram = []
        if ok("vram_used_mb") and ok("vram_total_mb"):
            vram.append(f"{d['vram_used_mb'] / 1024:.1f} / {d['vram_total_mb'] / 1024:.1f} GB")
        if ok("vram_self_mb"):
            vram.append(f"Ponyta {d['vram_self_mb']:.0f} MB")
        L["vram"].setText(" · ".join(vram) or "—")
        L["clock"].setText(f"{d['gpu_clock_mhz']:.0f} MHz" if ok("gpu_clock_mhz") else "—")
        fan = ok("gpu_fan")
        L["fan"].setText(f"{d['gpu_fan']:.0f} %" if fan else "—")
        L["fan"].setVisible(fan)
        self.perf_names["fan"].setVisible(fan)
        cpu = []
        if ok("cpu"):
            cpu.append(f"{d['cpu']:.0f} %")
        if ok("cpu_self"):
            cpu.append(f"Ponyta {d['cpu_self']:.1f} %")
        L["cpu"].setText(" · ".join(cpu) or "—")
        ram = []
        if ok("ram_self_mb"):
            ram.append(f"Ponyta {d['ram_self_mb']:.0f} MB")
        if ok("ram_used_pct"):
            ram.append(f"sistema {d['ram_used_pct']:.0f} %")
        L["ram"].setText(" · ".join(ram) or "—")
        if d.get("nvml"):
            note = "La temperatura del procesador no se puede leer sin un controlador especial."
        else:
            note = ("Temperatura y consumo solo están disponibles en gráficas NVIDIA por ahora. "
                    "El uso y la memoria se miden en cualquier gráfica.")
        self.perf_note.setText(note)

    # ------------------------------------------------------------------ ciclo de vida
    def start(self):
        self.active = True
        QTimer.singleShot(0, self._update_perf)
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
            max_h, smooth = self._capture_cfg()
            self.engine.set_option("smooth", smooth)
            self.engine.set_option("framegen", self.settings.get("gaming_framegen", 0))
            self._run_cfg = (max_h, smooth)
            r = self.engine.start(hwnd, "", max_h, True)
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
        self._update_perf()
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
            shown = (s.get("shown", 0) - prev.get("shown", 0)) / (s["seconds"] - prev["seconds"])
            self._shown_fps = shown if self._shown_fps == 0 else self._shown_fps * 0.6 + shown * 0.4
        self._last_stats = s
        self._device = s.get("device", "")
        if s.get("tiers") and s.get("tiers") != self._tiers_text:
            self._tiers_text = s["tiers"]
            self._rebuild_modes()
        self._learn_probe(s)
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
            fps_txt = (f"juego {s.get('game_fps', 0):.0f} → {self._shown_fps:.0f} fps" if s.get("fg_active")
                       else f"{self._fps:.0f} fps")
            self.status.setText(f"{s.get('device', '')}  ·  {res}  ·  {fps_txt}  ·  {lat:.1f} ms")
        if self.panel.isVisible():
            # RTX VSR: solo se ofrece en graficas NVIDIA, y se avisa si esta apagada en la NVIDIA App
            self.scale_tiles[2].setVisible(bool(s.get("vsr_available")) or self.settings.get("gaming_scaling") == 2)
            self.scale_tiles[5].setVisible(bool(s.get("vsr_available")) or self.settings.get("gaming_scaling") == 5)
            self.scale_warn.setVisible(self.settings.get("gaming_scaling") == 2 and s.get("vsr_state") == 2)
            self._highlight_mode()
            if s.get("height") and s.get("out_height"):
                src_h, out_h = s["height"], s["out_height"]
                vh = min(out_h, s.get("out_width", 0) * src_h / max(1, s["width"]))   # alto real de la imagen
                if self.settings.get("gaming_scaling") == 4:
                    self.scale_live.setText(f"Sin reescalado: {src_h}p a su tamaño original.")
                elif vh > src_h * 1.02:
                    self.scale_live.setText(f"Agrandando de {src_h}p a {vh:.0f}p.")
                elif vh < src_h * 0.98:
                    self.scale_live.setText(f"La ventana es más pequeña que la imagen ({src_h}p → {vh:.0f}p). "
                                            "En pantalla completa se ve entera.")
                else:
                    self.scale_live.setText(f"Tu pantalla muestra {src_h}p tal cual: no hace falta agrandar "
                                            "(se nota en pantallas más grandes, como 1440p o 4K).")
            fg_on = s.get("fg_active")
            shown_fps = self._shown_fps if fg_on else self._fps
            self.live["fps"].setText("—" if no_signal else f"{shown_fps:.0f}")
            game = s.get("game_fps", 0)
            if not self.settings.get("gaming_framegen"):
                self.fg_live.setText("")
            elif no_signal:
                self.fg_live.setText("Esperando imagen de la consola…")
            elif s.get("fg_engine") == -1:
                self.fg_live.setText("AMD FSR 3 no está disponible en esta gráfica: se usa Galope Frame Generation.")
            elif fg_on:
                motor = "AMD FSR 3" if s.get("fg_engine") == 1 else "Galope Frame Generation"
                self.fg_live.setText(f"{motor}: juego {game:.0f} fps → pantalla {self._shown_fps:.0f} fps  ·  "
                                     f"+{s.get('fg_delay_ms', 0):.0f} ms")
                if s.get("fg_light") and s.get("fg_engine") != 1:
                    self.fg_live.setText(self.fg_live.text() + "\nModo ligero: tu gráfica no llegaba a tiempo "
                                         "(¿portátil con batería?), así que el movimiento se calcula más barato.")
            else:
                self.fg_live.setText(f"En espera: el juego ya va a {game:.0f} fps, no hace falta generar." if game
                                     else "Midiendo el juego…")
            self.live["lat"].setText(f"{lat:.1f}")
            self.live["res"].setText(f"{s['height']}p" if s.get("height") else "—")
            L = self.stat_labels
            L["device"].setText(s.get("device", "—"))
            L["signal"].setText("Sin señal" if no_signal else f"{res} a {s.get('fps_nominal', 0):.0f} Hz")
            L["format"].setText(s.get("format", "—"))
            real = s.get("fps_real", 0)
            L["fps"].setText(f"{self._fps:.1f} por segundo" +
                             (f" (la capturadora da {real:.0f})" if real and real < s.get("fps_nominal", 0) * 0.7 else ""))
            L["game"].setText(f"{s.get('game_fps', 0):.0f} fps reales" +
                              (f" · se muestran {self._shown_fps:.0f}" if s.get("fg_active") else ""))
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
