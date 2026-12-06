"""Iconos vectoriales de Ponyta Media Player.

Se dibujan con QPainter sobre una rejilla de 24x24, asi se ven nitidos a
cualquier escala y toman el color del tema activo. No hace falta ningun
archivo de imagen ni libreria extra.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF


def _poly(*pts):
    return QPolygonF([QPointF(x, y) for x, y in pts])


def _arrow_head(p, tip, angle_deg, size=3.2):
    a = math.radians(angle_deg)
    left = QPointF(tip.x() - size * math.cos(a - 0.6), tip.y() - size * math.sin(a - 0.6))
    right = QPointF(tip.x() - size * math.cos(a + 0.6), tip.y() - size * math.sin(a + 0.6))
    path = QPainterPath(left)
    path.lineTo(tip)
    path.lineTo(right)
    p.drawPath(path)


def _play(p):
    p.setBrush(p.pen().color())
    p.drawPolygon(_poly((7.5, 5), (19, 12), (7.5, 19)))


def _pause(p):
    p.setBrush(p.pen().color())
    p.drawRoundedRect(QRectF(6.5, 5, 3.6, 14), 1, 1)
    p.drawRoundedRect(QRectF(13.9, 5, 3.6, 14), 1, 1)


def _prev(p):
    p.setBrush(p.pen().color())
    p.drawRoundedRect(QRectF(5, 5.5, 2, 13), 0.8, 0.8)
    p.drawPolygon(_poly((19, 5.5), (9, 12), (19, 18.5)))


def _next(p):
    p.setBrush(p.pen().color())
    p.drawRoundedRect(QRectF(17, 5.5, 2, 13), 0.8, 0.8)
    p.drawPolygon(_poly((5, 5.5), (15, 12), (5, 18.5)))


def _back(p):
    p.setBrush(p.pen().color())
    p.drawPolygon(_poly((12, 6.5), (3.5, 12), (12, 17.5)))
    p.drawPolygon(_poly((20.5, 6.5), (12, 12), (20.5, 17.5)))


def _forward(p):
    p.setBrush(p.pen().color())
    p.drawPolygon(_poly((3.5, 6.5), (12, 12), (3.5, 17.5)))
    p.drawPolygon(_poly((12, 6.5), (20.5, 12), (12, 17.5)))


def _speaker(p):
    p.save()
    p.setBrush(p.pen().color())
    p.drawPolygon(_poly((3.5, 9.5), (7.5, 9.5), (12, 5.5), (12, 18.5), (7.5, 14.5), (3.5, 14.5)))
    p.restore()


def _volume(p):
    _speaker(p)
    p.drawArc(QRectF(10, 8.5, 7, 7), -50 * 16, 100 * 16)
    p.drawArc(QRectF(8.5, 5, 13, 14), -50 * 16, 100 * 16)


def _volume_low(p):
    _speaker(p)
    p.drawArc(QRectF(10, 8.5, 7, 7), -50 * 16, 100 * 16)


def _mute(p):
    _speaker(p)
    p.drawLine(QPointF(15.5, 9.5), QPointF(20.5, 14.5))
    p.drawLine(QPointF(20.5, 9.5), QPointF(15.5, 14.5))


def _camera(p):
    path = QPainterPath()
    path.addRoundedRect(QRectF(3, 7.5, 18, 12), 2.5, 2.5)
    p.drawPath(path)
    p.drawPolyline(_poly((8.5, 7.5), (10, 5), (14, 5), (15.5, 7.5)))
    p.drawEllipse(QPointF(12, 13.5), 3.4, 3.4)


def _fullscreen(p):
    for pts in (((4, 9), (4, 4), (9, 4)), ((15, 4), (20, 4), (20, 9)),
                ((20, 15), (20, 20), (15, 20)), ((9, 20), (4, 20), (4, 15))):
        p.drawPolyline(_poly(*pts))


def _exit_fullscreen(p):
    for pts in (((4, 9), (9, 9), (9, 4)), ((15, 4), (15, 9), (20, 9)),
                ((20, 15), (15, 15), (15, 20)), ((9, 20), (9, 15), (4, 15))):
        p.drawPolyline(_poly(*pts))


def _order(p):
    for y in (7, 12, 17):
        p.drawLine(QPointF(9, y), QPointF(20, y))
    p.save()
    p.setBrush(p.pen().color())
    for y in (7, 12, 17):
        p.drawEllipse(QPointF(5, y), 0.9, 0.9)
    p.restore()


def _repeat(p, one=False):
    top = QPainterPath(QPointF(4, 12))
    top.lineTo(4, 10.5)
    top.arcTo(QRectF(4, 6.5, 8, 8), 180, -90)
    top.lineTo(19.5, 6.5)
    p.drawPath(top)
    _arrow_head(p, QPointF(19.5, 6.5), 0)
    bottom = QPainterPath(QPointF(20, 12))
    bottom.lineTo(20, 13.5)
    bottom.arcTo(QRectF(12, 9.5, 8, 8), 0, -90)
    bottom.lineTo(4.5, 17.5)
    p.drawPath(bottom)
    _arrow_head(p, QPointF(4.5, 17.5), 180)
    if one:
        f = QFont("Segoe UI")
        f.setPixelSize(7)
        f.setBold(True)
        p.save()
        p.setFont(f)
        p.drawText(QRectF(8, 8.5, 8, 7), Qt.AlignmentFlag.AlignCenter, "1")
        p.restore()


def _repeat_one(p):
    _repeat(p, one=True)


def _shuffle(p):
    a = QPainterPath(QPointF(3, 17))
    a.lineTo(6.5, 17)
    a.cubicTo(11, 17, 12, 7, 17, 7)
    a.lineTo(20.5, 7)
    p.drawPath(a)
    _arrow_head(p, QPointF(20.5, 7), 0)
    b = QPainterPath(QPointF(3, 7))
    b.lineTo(6.5, 7)
    b.cubicTo(11, 7, 12, 17, 17, 17)
    b.lineTo(20.5, 17)
    p.drawPath(b)
    _arrow_head(p, QPointF(20.5, 17), 0)


def _folder(p):
    path = QPainterPath(QPointF(3, 7))
    path.lineTo(3, 18)
    path.quadTo(3, 19.5, 4.5, 19.5)
    path.lineTo(19.5, 19.5)
    path.quadTo(21, 19.5, 21, 18)
    path.lineTo(21, 9.5)
    path.quadTo(21, 8, 19.5, 8)
    path.lineTo(11.5, 8)
    path.lineTo(9.5, 5.5)
    path.lineTo(4.5, 5.5)
    path.quadTo(3, 5.5, 3, 7)
    p.drawPath(path)


def _add(p):
    p.drawLine(QPointF(12, 5), QPointF(12, 19))
    p.drawLine(QPointF(5, 12), QPointF(19, 12))


def _trash(p):
    p.drawLine(QPointF(4, 7), QPointF(20, 7))
    p.drawPolyline(_poly((9, 7), (9, 4.5), (15, 4.5), (15, 7)))
    p.drawPolyline(_poly((6, 7), (7, 20), (17, 20), (18, 7)))
    p.drawLine(QPointF(10, 11), QPointF(10, 16))
    p.drawLine(QPointF(14, 11), QPointF(14, 16))


def _star(p, filled=False):
    pts = []
    for i in range(10):
        r = 8.5 if i % 2 == 0 else 3.8
        a = math.radians(-90 + i * 36)
        pts.append((12 + r * math.cos(a), 12.6 + r * math.sin(a)))
    if filled:
        p.setBrush(p.pen().color())
    p.drawPolygon(_poly(*pts))


def _star_filled(p):
    _star(p, filled=True)


def _bookmark(p):
    p.drawPolygon(_poly((6.5, 4), (17.5, 4), (17.5, 20), (12, 15.5), (6.5, 20)))


def _film(p):
    p.drawRoundedRect(QRectF(3.5, 4.5, 17, 15), 2, 2)
    p.drawLine(QPointF(8, 4.5), QPointF(8, 19.5))
    p.drawLine(QPointF(16, 4.5), QPointF(16, 19.5))
    for y in (8.5, 12, 15.5):
        p.drawLine(QPointF(3.5, y), QPointF(8, y))
        p.drawLine(QPointF(16, y), QPointF(20.5, y))


def _settings(p):
    p.drawEllipse(QPointF(12, 12), 3, 3)
    path = QPainterPath()
    teeth = 8
    for i in range(teeth * 2):
        r = 8.6 if i % 2 == 0 else 6.6
        a = math.radians(i * 180 / teeth - 11)
        a2 = math.radians((i + 1) * 180 / teeth - 11)
        p1 = QPointF(12 + r * math.cos(a), 12 + r * math.sin(a))
        p2 = QPointF(12 + r * math.cos(a2), 12 + r * math.sin(a2))
        if i == 0:
            path.moveTo(p1)
        else:
            path.lineTo(p1)
        path.lineTo(p2)
    path.closeSubpath()
    p.drawPath(path)


def _info(p):
    p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
    p.drawLine(QPointF(12, 11), QPointF(12, 16.5))
    p.save()
    p.setBrush(p.pen().color())
    p.drawEllipse(QPointF(12, 7.8), 0.6, 0.6)
    p.restore()


def _close(p):
    p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
    p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))


def _download(p):
    p.drawLine(QPointF(12, 4), QPointF(12, 15))
    p.drawPolyline(_poly((7.5, 10.5), (12, 15), (16.5, 10.5)))
    p.drawPolyline(_poly((4, 16), (4, 20), (20, 20), (20, 16)))


def _subtitles(p):
    p.drawRoundedRect(QRectF(3, 5.5, 18, 13), 2.5, 2.5)
    f = QFont("Segoe UI")
    f.setPixelSize(7)
    f.setBold(True)
    p.save()
    p.setFont(f)
    p.drawText(QRectF(3, 5.5, 18, 13), Qt.AlignmentFlag.AlignCenter, "CC")
    p.restore()


def _playlist(p):
    for y in (6.5, 11.5):
        p.drawLine(QPointF(4, y), QPointF(20, y))
    p.drawLine(QPointF(4, 16.5), QPointF(12, 16.5))
    p.save()
    p.setBrush(p.pen().color())
    p.drawPolygon(_poly((15, 14), (20, 17), (15, 20)))
    p.restore()


def _music(p):
    p.drawPolyline(_poly((9, 17), (9, 5.5), (19, 4), (19, 15.5)))
    p.save()
    p.setBrush(p.pen().color())
    p.drawEllipse(QPointF(7, 17.5), 2.4, 2)
    p.drawEllipse(QPointF(17, 16), 2.4, 2)
    p.restore()


def _external(p):
    p.drawPolyline(_poly((13, 4), (20, 4), (20, 11)))
    p.drawLine(QPointF(20, 4), QPointF(11, 13))
    p.drawPolyline(_poly((17, 14), (17, 20), (4, 20), (4, 7), (10, 7)))


def _gamepad(p):
    path = QPainterPath()
    path.moveTo(7, 7.5)
    path.lineTo(17, 7.5)
    path.cubicTo(20, 7.5, 21.5, 11, 22, 15)
    path.cubicTo(22.4, 18, 20.5, 19.5, 18.6, 17.8)
    path.lineTo(16.2, 15.5)
    path.lineTo(7.8, 15.5)
    path.lineTo(5.4, 17.8)
    path.cubicTo(3.5, 19.5, 1.6, 18, 2, 15)
    path.cubicTo(2.5, 11, 4, 7.5, 7, 7.5)
    p.drawPath(path)
    p.drawLine(QPointF(7.5, 9.8), QPointF(7.5, 13.2))
    p.drawLine(QPointF(5.8, 11.5), QPointF(9.2, 11.5))
    p.save()
    p.setBrush(p.pen().color())
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(16, 10.4), 1.1, 1.1)
    p.drawEllipse(QPointF(18, 12.6), 1.1, 1.1)
    p.restore()


def _exit(p):
    p.drawPolyline(_poly((10, 4.5), (5, 4.5), (5, 19.5), (10, 19.5)))
    p.drawLine(QPointF(10, 12), QPointF(20, 12))
    p.drawPolyline(_poly((16, 8), (20, 12), (16, 16)))


_DRAWERS = {
    "gamepad": _gamepad, "exit": _exit,
    "play": _play, "pause": _pause, "prev": _prev, "next": _next,
    "back": _back, "forward": _forward,
    "volume": _volume, "volume_low": _volume_low, "mute": _mute,
    "camera": _camera, "fullscreen": _fullscreen, "exit_fullscreen": _exit_fullscreen,
    "order": _order, "repeat": _repeat, "repeat_one": _repeat_one, "shuffle": _shuffle,
    "folder": _folder, "add": _add, "trash": _trash, "star": _star, "star_filled": _star_filled,
    "bookmark": _bookmark, "film": _film, "settings": _settings, "info": _info,
    "close": _close, "download": _download, "subtitles": _subtitles, "playlist": _playlist,
    "music": _music, "external": _external,
}


def pixmap(name, color, size=48):
    """Dibuja el icono `name` en un QPixmap transparente de size x size."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    p.scale(size / 24.0, size / 24.0)
    pen = QPen(QColor(color), 1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    _DRAWERS[name](p)
    p.end()
    return pm


def icon(name, color, disabled_color=None):
    ic = QIcon()
    for s in (24, 48, 96):
        ic.addPixmap(pixmap(name, color, s))
        if disabled_color:
            ic.addPixmap(pixmap(name, disabled_color, s), QIcon.Mode.Disabled)
    return ic
