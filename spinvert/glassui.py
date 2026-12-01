"""Liquid-glass windows: a frameless card over a frosted snapshot of the screen
behind it, and a style sheet that makes the controls on it match.

Used by the drop window and the settings window.
"""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter
from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QPushButton

from spinvert import glass
from spinvert.theme import (FILL, FILL_DOWN, FILL_HOVER, INK, LINE, LINE_STRONG, MUTED, ON_DARK, POPUP, RADIUS,
                            VIOLET, VIOLET_EDGE, VIOLET_HOVER, VIOLET_SOFT, draw_mark, icon_font,
                            thin_pen, ui_font)
from spinvert.util import app_data_dir

MARGIN = 26      # room around the card for its shadow
CARD_RADIUS = 18
HEADER = 52


def _icons() -> dict[str, str]:
    """Small images the style sheet needs (check mark, drop-down arrows), drawn once."""
    folder = app_data_dir() / "ui-1"
    folder.mkdir(exist_ok=True)
    paths = {}
    for name, color, points in [
            ("check", "#FFFFFF", [(8, 17), (14, 23), (25, 10)]),
            ("arrow-light", "#FFFFFF", [(9, 13), (16, 20), (23, 13)]),
            ("arrow-dark", "#17171F", [(9, 13), (16, 20), (23, 13)])]:
        path = folder / f"{name}.png"
        if not path.exists():
            img = QImage(32, 32, QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(Qt.GlobalColor.transparent)
            p = QPainter(img)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(color), 3.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                          Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline([QPointF(x, y) for x, y in points])
            p.end()
            img.save(str(path))
        paths[name] = path.as_posix()
    return paths


def style_sheet(look=None) -> str:
    """Every control on the dark ink glass: quiet hairline buttons, a violet
    primary button, and violet only for what is checked or selected."""
    icons = _icons()
    arrow = icons["arrow-light"]
    return f"""
        QLabel, QCheckBox {{ color: {INK}; background: transparent; }}
        QLabel[muted="true"] {{ color: {MUTED}; font-size: 12px; }}
        QLabel[heading="true"] {{ color: {INK}; font-weight: 600; }}
        QLabel[chip="true"] {{ color: {MUTED}; background: rgba(255,255,255,0.04); border: 1px solid {LINE};
                               border-radius: 10px; padding: 2px 9px; font-size: 12px; }}
        QLabel[chip="true"][on="true"] {{ color: {INK}; }}
        QLabel[section="true"] {{ color: {MUTED}; font-size: 11px; font-weight: 600;
                                  letter-spacing: 0.6px; padding-top: 4px; }}
        QPushButton {{ color: {INK}; background: {FILL}; border: 1px solid {LINE};
                       border-radius: {RADIUS}px; padding: 6px 14px; font-weight: 500; min-height: 18px; }}
        QPushButton:hover {{ background: {FILL_HOVER}; border-color: {LINE_STRONG}; }}
        QPushButton:pressed {{ background: {FILL_DOWN}; }}
        QPushButton:disabled {{ color: rgba(237,235,245,0.35); background: rgba(255,255,255,0.03);
                                border-color: rgba(255,255,255,0.05); }}
        QPushButton:focus {{ outline: none; }}
        QPushButton[primary="true"] {{ color: white; background: {VIOLET}; border: 1px solid {VIOLET_EDGE};
                                       font-weight: 600; }}
        QPushButton[primary="true"]:hover {{ background: {VIOLET_HOVER}; }}
        QPushButton[primary="true"]:pressed {{ background: #6F4FF0; }}
        QPushButton[round="true"] {{ padding: 0; border-radius: 8px; background: transparent;
                                     border: 1px solid transparent; color: {MUTED}; min-height: 0; }}
        QPushButton[round="true"]:hover {{ background: {FILL_HOVER}; color: {INK}; }}
        QPushButton[round="true"][close="true"]:hover {{ background: rgba(255,107,122,0.85); color: white; }}
        QPushButton[segment="true"] {{ padding: 5px 11px; border-radius: 8px; font-weight: 500;
                                       color: rgba(237,235,245,0.80); background: transparent;
                                       border: 1px solid transparent; }}
        QPushButton[segment="true"]:hover {{ color: {INK}; background: {FILL_HOVER}; }}
        QPushButton[segment="true"]:checked {{ color: white; background: {VIOLET_SOFT};
                                               border: 1px solid {VIOLET_EDGE}; }}
        QPushButton[tool="true"] {{ padding: 0; border-radius: 8px; }}
        QWidget[segbar="true"] {{ background: rgba(0,0,0,0.22); border: 1px solid {LINE}; border-radius: 11px; }}
        QPushButton[swatch="true"] {{ padding: 0; border-radius: 13px; border: 2px solid {LINE_STRONG}; }}
        QPushButton[swatch="true"]:checked {{ border: 3px solid {VIOLET}; }}
        QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit[field="true"] {{
            color: {INK}; background: rgba(0,0,0,0.22); border: 1px solid {LINE};
            border-radius: {RADIUS}px; padding: 5px 10px; min-height: 20px;
            selection-background-color: {VIOLET}; selection-color: white; }}
        QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{ border-color: {LINE_STRONG}; }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {VIOLET_EDGE}; }}
        QLineEdit:disabled {{ color: {MUTED}; }}
        QComboBox::drop-down {{ border: none; width: 28px; }}
        QComboBox::down-arrow {{ image: url({arrow}); width: 11px; height: 11px; }}
        QComboBox QAbstractItemView {{ color: {INK}; background: {POPUP}; outline: none;
                                       border: 1px solid {LINE_STRONG}; border-radius: 8px; padding: 4px;
                                       selection-background-color: {VIOLET_SOFT}; selection-color: white; }}
        QCheckBox {{ spacing: 10px; }}
        QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px;
                                border: 1px solid {LINE_STRONG}; background: rgba(0,0,0,0.22); }}
        QCheckBox::indicator:hover {{ border-color: {VIOLET_EDGE}; }}
        QCheckBox::indicator:checked {{ background: {VIOLET}; border-color: {VIOLET};
                                        image: url({icons["check"]}); }}
        QSlider {{ min-height: 20px; }}
        QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: rgba(255,255,255,0.12); }}
        QSlider::sub-page:horizontal {{ height: 4px; border-radius: 2px; background: {VIOLET}; }}
        QSlider::handle:horizontal {{ width: 16px; height: 16px; margin: -6px 0; border-radius: 8px;
                                      background: white; border: 3px solid {VIOLET}; }}
        QSlider::handle:horizontal:hover {{ border-color: {VIOLET_HOVER}; }}
        QToolTip {{ color: {INK}; background: {POPUP}; border: 1px solid {LINE_STRONG}; padding: 4px 6px; }}
        QMenu {{ color: {INK}; background: {POPUP}; border: 1px solid {LINE_STRONG}; padding: 4px; }}
        QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
        QMenu::item:selected {{ background: {VIOLET_SOFT}; }}
        QWidget[card="true"] {{ background: rgba(255,255,255,0.035); border: 1px solid rgba(255,255,255,0.07);
                                border-radius: 12px; }}
        QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
        QListWidget, QTableWidget {{ color: {INK}; background: rgba(0,0,0,0.18); border: 1px solid {LINE};
                                     border-radius: 10px; padding: 4px; outline: none; }}
        QListWidget::item {{ padding: 3px 6px; border-radius: 6px; }}
        QListWidget::item:hover {{ background: rgba(255,255,255,0.05); }}
        QListWidget::item:selected, QTableWidget::item:selected {{ background: {VIOLET_SOFT};
                                                                   color: white; border-radius: 6px; }}
        QHeaderView::section {{ color: {MUTED}; background: transparent; border: none; font-weight: 600;
                                padding: 4px; }}
        QTableWidget {{ gridline-color: transparent; }}
        QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button,
        QDoubleSpinBox::down-button {{ width: 0; border: none; }}
        QScrollBar:vertical {{ width: 8px; background: transparent; margin: 2px; }}
        QScrollBar::handle:vertical {{ background: rgba(255,255,255,0.14); border-radius: 3px; min-height: 30px; }}
        QScrollBar::handle:vertical:hover {{ background: rgba(255,255,255,0.24); }}
        QScrollBar:horizontal {{ height: 8px; background: transparent; margin: 2px; }}
        QScrollBar::handle:horizontal {{ background: rgba(255,255,255,0.14); border-radius: 3px; min-width: 30px; }}
        QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
        QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
    """


def _shadow_image(width: int, height: int) -> QImage:
    """A soft drop shadow for the card, like box-shadow: 0 16px 40px rgba(0,0,0,.28)."""
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (MARGIN, MARGIN + 8, width - MARGIN, height - MARGIN + 4), CARD_RADIUS, fill=110)
    mask = mask.filter(ImageFilter.GaussianBlur(13))
    rgba = Image.merge("RGBA", (Image.new("L", mask.size, 0),) * 3 + (mask,))
    return QImage(rgba.tobytes(), width, height, width * 4, QImage.Format.Format_RGBA8888).copy()


class GlassFrame(QObject):
    """Makes a frameless window a glass card. The window forwards its paint,
    move, resize and mouse-press events here."""

    look_changed = Signal(object)

    def __init__(self, widget, title: str):
        super().__init__(widget)
        self.widget = widget
        self.title = title
        self.backdrop = None
        self.look = ON_DARK
        self._shadow = None
        widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(60)
        self._settle.timeout.connect(self.update_look)

    def card(self) -> QRectF:
        return QRectF(self.widget.rect()).adjusted(MARGIN, MARGIN - 6, -MARGIN, -MARGIN - 6)

    def refresh_backdrop(self) -> None:
        """Snapshot the monitor behind the window. Call while it is hidden."""
        try:
            snap = glass.snapshot_for(self.widget)
            self.backdrop = glass.Backdrop(snap) if snap else None
        except Exception:
            self.backdrop = None
        self.update_look(force=True)

    def update_look(self, force: bool = False) -> None:
        look = ON_DARK  # one look on any background: the ink glass hides what is behind enough to read
        if force or look is not self.look:
            self.look = look
            self.style_children()
            self.look_changed.emit(look)
        self.widget.update()

    def style_children(self) -> None:
        self.widget.setStyleSheet(style_sheet(self.look))

    def icon_button(self, glyph: str, slot, tip: str = "") -> QPushButton:
        """A small square title-bar button with a Segoe Fluent Icons glyph."""
        button = QPushButton(glyph)
        button.setFixedSize(30, 30)
        button.setFont(icon_font(10))
        button.setProperty("round", True)
        button.setToolTip(tip)
        button.clicked.connect(slot)
        return button

    def close_button(self, slot) -> QPushButton:
        button = self.icon_button("\uE8BB", slot, "Close")
        button.setProperty("close", True)
        return button

    # events the window forwards

    def moved(self) -> None:
        self.widget.update()
        self._settle.start()

    def resized(self) -> None:
        self._shadow = None

    def press(self, event) -> bool:
        """Drag the window by its header."""
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < MARGIN + HEADER:
            self.widget.windowHandle().startSystemMove()
            return True
        return False

    def paint(self, p: QPainter) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        look = self.look
        if self._shadow is None:
            self._shadow = _shadow_image(self.widget.width(), self.widget.height())
        p.drawImage(0, 0, self._shadow)

        card = self.card()
        shape = QPainterPath()
        shape.addRoundedRect(card, CARD_RADIUS, CARD_RADIUS)
        p.save()
        p.setClipPath(shape)
        src = self.backdrop.source(glass.window_rect(self.widget)) if self.backdrop else None
        if src is not None:
            p.drawImage(QRectF(self.widget.rect()), self.backdrop.image, src)
            p.fillPath(shape, look.tint)
        else:
            p.fillPath(shape, QColor(22, 20, 34))
        # a faint violet glow from the top, so the glass reads as lit, not grey
        glow = QLinearGradient(card.topLeft(), QPointF(card.left(), card.top() + 220))
        glow.setColorAt(0.0, QColor(124, 92, 255, 22))
        glow.setColorAt(1.0, QColor(124, 92, 255, 0))
        p.fillPath(shape, glow)
        p.restore()
        # hairline edge, brighter along the top
        rim = QLinearGradient(card.topLeft(), card.bottomLeft())
        rim.setColorAt(0.0, QColor(255, 255, 255, 40))
        rim.setColorAt(0.25, QColor(255, 255, 255, 18))
        rim.setColorAt(1.0, QColor(255, 255, 255, 12))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(rim, 1))
        p.drawRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), CARD_RADIUS, CARD_RADIUS)
        p.setPen(thin_pen(look.outline, 1))
        p.drawRoundedRect(card.adjusted(-0.5, -0.5, 0.5, 0.5), CARD_RADIUS + 0.5, CARD_RADIUS + 0.5)

        draw_mark(p, QRectF(card.left() + 18, card.top() + 17, 20, 20))
        p.setFont(ui_font(14, QFont.Weight.DemiBold))
        p.setPen(look.text)
        p.drawText(QRectF(card.left() + 46, card.top() + 12, card.width() - 110, 30),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.title)
