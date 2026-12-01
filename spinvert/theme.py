"""Colours and the app icon, drawn in code (no image files to ship)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from io import BytesIO

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontInfo, QIcon, QLinearGradient, QPainter, QPainterPath, QPainterPathStroker, QPen,
                           QPixmap)

ACCENT = {"convert": QColor("#7C5CFF"), "tools": QColor("#06B6D4")}
MARK = [QColor("#7C5CFF"), QColor("#06B6D4"), QColor("#F472B6"), QColor("#34D399")]

# Design tokens. One dark ink glass everywhere, tinted toward the violet accent;
# the accent marks only the main action and what is selected.
INK = "#EDEBF5"          # text
MUTED = "#9C98B0"        # secondary text
SURFACE = QColor(17, 15, 28, 214)   # laid over the frosted screen behind a window
FILL = "rgba(255,255,255,0.06)"     # controls at rest
FILL_HOVER = "rgba(255,255,255,0.11)"
FILL_DOWN = "rgba(255,255,255,0.04)"
LINE = "rgba(255,255,255,0.10)"     # hairline edges
LINE_STRONG = "rgba(255,255,255,0.18)"
VIOLET = "#7C5CFF"
VIOLET_HOVER = "#8E73FF"
VIOLET_SOFT = "rgba(124,92,255,0.20)"
VIOLET_EDGE = "rgba(150,124,255,0.65)"
POPUP = "#1C1929"        # menus, lists that open, tooltips
DANGER = "#FF6B7A"
RADIUS = 9               # controls
FONT_FAMILIES = ("Segoe UI Variable Text", "Segoe UI")


def ui_font(px: int = 13, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    """The interface font: Segoe UI Variable on Windows 11, Segoe UI before it."""
    for family in FONT_FAMILIES:
        font = QFont(family)
        if QFontInfo(font).family() == family:
            break
    font.setPixelSize(px)
    font.setWeight(weight)
    return font


def icon_font(px: int = 14) -> QFont:
    font = QFont("Segoe Fluent Icons")
    font.setPixelSize(px)
    return font


def ring_segment(center: QPointF, r_in: float, r_out: float, start: float, sweep: float) -> QPainterPath:
    """Annular sector. Angles in degrees, Qt style (counter-clockwise from 3 o'clock)."""
    outer = QRectF(center.x() - r_out, center.y() - r_out, 2 * r_out, 2 * r_out)
    inner = QRectF(center.x() - r_in, center.y() - r_in, 2 * r_in, 2 * r_in)
    path = QPainterPath()
    path.arcMoveTo(outer, start)
    path.arcTo(outer, start, sweep)
    path.arcTo(inner, start + sweep, -sweep)
    path.closeSubpath()
    return path


def pill_segment(center: QPointF, r_in: float, r_out: float, center_angle: float, span: float,
                 gap: float, rounding: float) -> QPainterPath:
    """A wheel segment with an even gap to its neighbours and rounded corners."""
    g = gap + 2 * rounding
    ri, ro = r_in + rounding, r_out - rounding

    def half(r):
        return math.degrees(math.asin(min(0.99, g / (2 * r))))

    so, eo = center_angle - span / 2 + half(ro), center_angle + span / 2 - half(ro)
    si, ei = center_angle - span / 2 + half(ri), center_angle + span / 2 - half(ri)
    outer = QRectF(center.x() - ro, center.y() - ro, 2 * ro, 2 * ro)
    inner = QRectF(center.x() - ri, center.y() - ri, 2 * ri, 2 * ri)
    path = QPainterPath()
    path.arcMoveTo(outer, so)
    path.arcTo(outer, so, eo - so)
    path.arcTo(inner, ei, si - ei)
    path.closeSubpath()
    if rounding:
        stroker = QPainterPathStroker()
        stroker.setWidth(2 * rounding)
        stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        path = path.united(stroker.createStroke(path)).simplified()
    return path


def annulus(center: QPointF, r_in: float, r_out: float) -> QPainterPath:
    outer = QPainterPath()
    outer.addEllipse(center, r_out, r_out)
    inner = QPainterPath()
    inner.addEllipse(center, r_in, r_in)
    return outer.subtracted(inner)


@dataclass(frozen=True)
class Glass:
    """Colours for frosted glass over a dark or a bright background."""
    tint: QColor
    sheen: int
    rim_top: int
    rim_bottom: int
    outline: QColor
    shadow: int
    segment: QColor
    segment_edge: QColor
    hover: QColor
    hover_text: QColor
    text: QColor
    text_shadow: QColor
    muted: QColor
    hub: QColor
    pill: QColor


ON_DARK = Glass(tint=SURFACE, sheen=10, rim_top=34, rim_bottom=10,
                outline=QColor(0, 0, 0, 130), shadow=96,
                segment=QColor(255, 255, 255, 12), segment_edge=QColor(255, 255, 255, 30),
                hover=QColor(VIOLET), hover_text=QColor("white"),
                text=QColor(INK), text_shadow=QColor(0, 0, 0, 0),
                muted=QColor(MUTED), hub=QColor(255, 255, 255, 14),
                pill=QColor(255, 255, 255, 20))


def draw_mark(p: QPainter, rect: QRectF) -> None:
    """The Spinvert mark: the format wheel on a violet tile, one choice lit."""
    size = min(rect.width(), rect.height())
    tile = QRectF(rect.center().x() - size / 2, rect.center().y() - size / 2, size, size)
    c = tile.center()
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    radius = size * 0.26
    fill = QLinearGradient(tile.topLeft(), tile.bottomRight())
    fill.setColorAt(0.0, QColor("#9B82FF"))
    fill.setColorAt(0.55, QColor("#7354FA"))
    fill.setColorAt(1.0, QColor("#4B2BD8"))
    p.setBrush(fill)
    p.drawRoundedRect(tile, radius, radius)
    if size >= 32:  # light along the top edge
        shine = QLinearGradient(tile.topLeft(), QPointF(tile.left(), tile.top() + size * 0.5))
        shine.setColorAt(0.0, QColor(255, 255, 255, 46))
        shine.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setBrush(shine)
        p.drawRoundedRect(tile, radius, radius)
    r_out, r_in = size * 0.33, size * 0.19
    if size >= 40:
        gap, rounding = size * 0.035, size * 0.018
        for i in range(6):
            angle = 90 - 30 - i * 60  # the lit one sits top right
            centre = c
            if i == 0:  # the chosen format steps out of the wheel, as on hover
                lift = size * 0.035
                centre = QPointF(c.x() + lift * math.cos(math.radians(angle)),
                                 c.y() - lift * math.sin(math.radians(angle)))
            p.setBrush(QColor(255, 255, 255, 255 if i == 0 else 78))
            p.drawPath(pill_segment(centre, r_in, r_out, angle, 60, gap, rounding))
    else:  # too small for six parts: a ring with one bright quarter
        p.setBrush(QColor(255, 255, 255, 105))
        p.drawPath(annulus(c, r_in, r_out))
        p.setBrush(QColor("white"))
        p.drawPath(ring_segment(c, r_in, r_out, 0, 90))
    p.setBrush(QColor("white"))
    p.drawEllipse(c, size * 0.085, size * 0.085)
    p.restore()


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_mark(p, QRectF(0, 0, size, size))
        p.end()
        icon.addPixmap(pm)
    return icon


def save_ico(path) -> None:
    """Write the icon as .ico for the Send to shortcut."""
    from PIL import Image

    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    app_icon().pixmap(256, 256).save(buf, "PNG")
    Image.open(BytesIO(bytes(buf.data()))).save(
        path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)])


def soft_text(p: QPainter, rect: QRectF, text: str, color: QColor, shadow: QColor,
              flags=Qt.AlignmentFlag.AlignCenter) -> None:
    """Text with a soft shadow under it, so it reads on any glass."""
    if shadow.alpha():
        faint = QColor(shadow)
        faint.setAlpha(shadow.alpha() // 2)
        for (dx, dy), pen in (((0, 2), faint), ((1, 1), faint), ((-1, 1), faint), ((0, 1), shadow)):
            p.setPen(pen)
            p.drawText(rect.translated(dx, dy), flags, text)
    p.setPen(color)
    p.drawText(rect, flags, text)


def thin_pen(color: QColor, width: float = 1.0) -> QPen:
    pen = QPen(color)
    pen.setWidthF(width)
    return pen


def glyph_icon(glyph: str, size: int = 16, color: str = "white") -> QIcon:
    """A Segoe Fluent Icons glyph as an icon for a button."""
    pm = QPixmap(size + 4, size + 4)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setFont(icon_font(size))
    p.setPen(QColor(color))
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, glyph)
    p.end()
    return QIcon(pm)
