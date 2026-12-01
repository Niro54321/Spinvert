"""The drop window, drawn as a liquid-glass card over the screen behind it."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from spinvert import APP_NAME
from spinvert.glassui import HEADER, MARGIN, GlassFrame
from spinvert.theme import ACCENT, app_icon, draw_mark, glyph_icon as font_icon, ui_font
from spinvert.wheel import KEY_NAMES


class DropWindow(QWidget):
    def __init__(self, controller):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.controller = controller
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setAcceptDrops(True)
        self.resize(500, 430)
        self.frame = GlassFrame(self, APP_NAME)
        self.over = False

        settings = QPushButton("Settings")
        settings.setIcon(font_icon("\uE713", 14, "#D9D6E6"))
        settings.clicked.connect(controller.show_settings)
        hide = QPushButton("Hide to tray")
        hide.setIcon(font_icon("\uE921", 14, "#D9D6E6"))
        hide.clicked.connect(self.hide)
        top = QHBoxLayout()
        top.addStretch()
        top.addWidget(self.frame.close_button(self.hide))
        bottom = QHBoxLayout()
        bottom.addWidget(settings)
        self.shot = QPushButton("Screenshot")
        self.shot.setIcon(font_icon("\uE722", 14, "#D9D6E6"))
        self.shot.clicked.connect(controller.take_screenshot)
        bottom.addWidget(self.shot)
        bottom.addStretch()
        bottom.addWidget(hide)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(MARGIN + 14, MARGIN + 10, MARGIN + 16, MARGIN + 14)
        layout.addLayout(top)
        layout.addStretch()
        layout.addLayout(bottom)
        self.frame.style_children()

    def refresh_backdrop(self) -> None:
        self.frame.refresh_backdrop()

    def place(self) -> None:
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.move(screen.center().x() - self.width() // 2, screen.center().y() - self.height() // 2)

    # window events

    def moveEvent(self, event):
        self.frame.moved()

    def resizeEvent(self, event):
        self.frame.resized()

    def mousePressEvent(self, event):
        self.frame.press(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()

    def closeEvent(self, event):
        event.ignore()
        self.hide()
        self.controller.note_still_running()

    # dropping files

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.over = True
            self.update()

    def dragMoveEvent(self, event):
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def dragLeaveEvent(self, event):
        self.over = False
        self.update()

    def dropEvent(self, event):
        self.over = False
        self.update()
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        if paths:
            # Open the wheel after the drop finishes, so Explorer is not kept waiting.
            QTimer.singleShot(0, lambda: self.controller.open_files(paths))

    # painting

    def paintEvent(self, event):
        p = QPainter(self)
        self.frame.paint(p)
        look = self.frame.look
        card = self.frame.card()

        zone = QRectF(card.left() + 18, card.top() + HEADER + 2, card.width() - 36, card.height() - HEADER - 124)
        accent = ACCENT["convert"]
        if self.over:
            fill, edge = QColor(accent), QColor(accent)
            fill.setAlpha(46)
            edge.setAlpha(230)
        else:
            fill, edge = QColor(255, 255, 255, 7), QColor(255, 255, 255, 52)
        pen = QPen(edge, 1.2, Qt.PenStyle.DashLine)
        pen.setDashPattern([4, 4])
        p.setPen(pen)
        p.setBrush(fill)
        p.drawRoundedRect(zone, 14, 14)
        size = 52
        draw_mark(p, QRectF(zone.center().x() - size / 2, zone.top() + 26, size, size))
        p.setFont(ui_font(18, QFont.Weight.DemiBold))
        p.setPen(look.text)
        p.drawText(QRectF(zone.left(), zone.top() + 90, zone.width(), 26), Qt.AlignmentFlag.AlignCenter,
                   "Drop files here")
        p.setFont(ui_font(12))
        p.setPen(look.muted)
        p.drawText(QRectF(zone.left(), zone.top() + 116, zone.width(), 20), Qt.AlignmentFlag.AlignCenter,
                   "then pick a format on the wheel")

        s = self.controller.settings
        tip = (f"Faster: start dragging any file in File Explorer, then press "
               f"{KEY_NAMES[s.convert_key]} to convert or {KEY_NAMES[s.tools_key]} for tools. "
               f"Let go over a format. Esc cancels.")
        p.setPen(look.muted)
        p.drawText(QRectF(card.left() + 20, zone.bottom() + 12, card.width() - 40, 46),
                   Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, tip)
        p.end()
