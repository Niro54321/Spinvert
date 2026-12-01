"""Screenshots: freeze every screen, let the user drag an area (or click for the
whole screen), and hand the picture to the screenshot editor.

Also the global shortcut (Ctrl+Alt+S unless changed in Settings) that starts a
screenshot from anywhere, through Windows' RegisterHotKey.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontInfo, QFontMetricsF, QGuiApplication, QKeySequence, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

ACCENT = QColor("#7C5CFF")
DIM = QColor(8, 6, 20, 130)  # over the rest of the screen, tinted toward the accent
GLASS = QColor(20, 17, 34, 228)  # buttons and labels: dark glass with the same tint


def _font(px: int, weight: QFont.Weight) -> QFont:
    font = QFont("Segoe UI Variable Text")
    if not QFontInfo(font).exactMatch():
        font = QFont("Segoe UI")
    font.setPixelSize(px)
    font.setWeight(weight)
    return font


class SnipOverlay(QWidget):
    """One frozen screen. Drag to choose an area; a click takes all of it. Then
    ✓ opens it in the editor, Copy puts it on the clipboard straight away, and
    ✗ lets the user choose again."""

    BUTTON = 36  # diameter of the ✗, Copy and ✓ buttons (all the same)
    ORDER = ("no", "copy", "ok")

    def __init__(self, screen, shot: QPixmap, done, started=None):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.screen_, self.shot, self.done, self.started = screen, shot, done, started
        self.start = self.end = None
        self.pending = None  # the chosen area waiting for ✓ or ✗ (None area = whole screen)
        self.waiting = False
        self.hover = None  # "no", "copy", "ok" or None: the button under the mouse
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.setGeometry(screen.geometry())

    def _rect(self) -> QRectF:
        if self.start is None or self.end is None:
            return QRectF()
        return QRectF(self.start, self.end).normalized()

    def reset(self):
        self.start = self.end = self.pending = None
        self.waiting = False
        self.hover = None
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()

    def _bar(self) -> QRectF:
        """The glass capsule that holds the buttons: under the area's bottom-right
        corner, or above it, or inside it when the area fills the screen."""
        d, pad, gap, margin, n = self.BUTTON, 6, 6, 12, len(self.ORDER)
        w, h = n * d + (n - 1) * gap + 2 * pad, d + 2 * pad
        if self.pending is None:  # whole screen: in the middle
            return QRectF(self.width() / 2 - w / 2, self.height() / 2 - h / 2, w, h)
        r = self.pending
        y = r.bottom() + margin
        if y + h > self.height() - 4:
            y = r.top() - margin - h
        if y < 4:
            y = r.bottom() - margin - h
        x = min(max(r.right() - w, 8.0), self.width() - w - 8)
        return QRectF(x, y, w, h)

    def _buttons(self) -> dict[str, QRectF]:
        """✗, Copy and ✓, the same size, side by side in the capsule."""
        d, pad, gap = self.BUTTON, 6, 6
        bar = self._bar()
        return {name: QRectF(bar.left() + pad + i * (d + gap), bar.top() + pad, d, d)
                for i, name in enumerate(self.ORDER)}

    def _button_at(self, pos: QPointF):
        return next((name for name, box in self._buttons().items() if box.contains(pos)), None)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.drawPixmap(self.rect(), self.shot)
        dim = QPainterPath()
        dim.addRect(QRectF(self.rect()))
        r = self.pending if self.pending is not None else self._rect()
        if not r.isEmpty():
            hole = QPainterPath()
            hole.addRect(r)
            dim = dim.subtracted(hole)
        p.fillPath(dim, DIM)
        if not r.isEmpty():
            self._frame(p, r)
            ratio = self.shot.width() / max(1, self.width())
            text = f"{round(r.width() * ratio)} × {round(r.height() * ratio)}"
            self._pill(p, text, QPointF(r.left(), max(6.0, r.top() - 36)))
        if self.waiting:
            self._choice(p)
            hint = [("Enter", "edit"), ("Ctrl+C", "copy"), ("Esc", "choose again")]
        else:
            hint = [("Drag", "an area"), ("Click", "whole screen"), ("Esc", "cancel")]
        self._hint(p, hint)
        p.end()

    def _frame(self, p: QPainter, r: QRectF):
        """A thin accent outline with bolder corner brackets."""
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 60), 1))
        p.drawRect(r.adjusted(-1, -1, 1, 1))
        p.setPen(QPen(ACCENT, 1.5))
        p.drawRect(r)
        k = min(18.0, r.width() / 3, r.height() / 3)
        p.setPen(QPen(ACCENT, 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        for cx, cy, sx, sy in ((r.left(), r.top(), 1, 1), (r.right(), r.top(), -1, 1),
                               (r.left(), r.bottom(), 1, -1), (r.right(), r.bottom(), -1, -1)):
            corner = QPainterPath(QPointF(cx + sx * k, cy))
            corner.lineTo(cx, cy)
            corner.lineTo(cx, cy + sy * k)
            p.drawPath(corner)

    def _glass(self, p: QPainter, box: QRectF, radius: float):
        """Tinted dark glass with a soft shadow and a hairline edge."""
        p.setPen(Qt.PenStyle.NoPen)
        for i, alpha in ((6, 18), (3, 30), (1, 40)):
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(box.adjusted(-i, -i + 3, i, i + 3), radius + i, radius + i)
        p.setBrush(GLASS)
        p.setPen(QPen(QColor(255, 255, 255, 34), 1))
        p.drawRoundedRect(box, radius, radius)

    def _choice(self, p: QPainter):
        bar = self._bar()
        self._glass(p, bar, bar.height() / 2)
        boxes = self._buttons()
        p.setPen(Qt.PenStyle.NoPen)
        for name, box in boxes.items():
            if name == "ok":
                p.setBrush(ACCENT.lighter(115) if self.hover == "ok" else ACCENT)
            else:
                p.setBrush(QColor(255, 255, 255, 46 if self.hover == name else 22))
            p.drawEllipse(box)
        p.setPen(QPen(QColor("white"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        k = self.BUTTON * 0.2  # every icon fills the same small square
        c = boxes["ok"].center()
        tick = QPainterPath(QPointF(c.x() - k, c.y() + 0.05 * k))
        tick.lineTo(c.x() - 0.3 * k, c.y() + 0.7 * k)
        tick.lineTo(c.x() + k, c.y() - 0.65 * k)
        p.drawPath(tick)
        c, x = boxes["no"].center(), k * 0.8
        p.drawLine(QPointF(c.x() - x, c.y() - x), QPointF(c.x() + x, c.y() + x))
        p.drawLine(QPointF(c.x() - x, c.y() + x), QPointF(c.x() + x, c.y() - x))
        c, s = boxes["copy"].center(), k * 0.74  # two sheets, one over the other
        p.setPen(QPen(QColor("white"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.drawRoundedRect(QRectF(c.x() - s * 0.55, c.y() - s * 1.25, s * 1.8, s * 1.9), 2, 2)
        p.setBrush(QColor(52, 46, 74))
        p.drawRoundedRect(QRectF(c.x() - s * 1.25, c.y() - s * 0.65, s * 1.8, s * 1.9), 2, 2)

    def _pill(self, p: QPainter, text: str, at: QPointF):
        p.setFont(_font(12, QFont.Weight.DemiBold))
        width = p.fontMetrics().horizontalAdvance(text) + 20
        box = QRectF(at.x(), at.y(), width, 26)
        self._glass(p, box, 8)
        p.setPen(QColor(255, 255, 255, 235))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def _hint(self, p: QPainter, parts: list[tuple[str, str]]):
        """Key caps and what they do, in one glass capsule at the top."""
        key_font, text_font = _font(12, QFont.Weight.DemiBold), _font(13, QFont.Weight.Normal)
        km, tm = QFontMetricsF(key_font), QFontMetricsF(text_font)
        items = [(km.horizontalAdvance(k) + 14, tm.horizontalAdvance(t)) for k, t in parts]
        gap, sep = 8, 22
        width = sum(kw + gap + tw for kw, tw in items) + sep * (len(items) - 1) + 32
        box = QRectF(self.width() / 2 - width / 2, 20, width, 38)
        self._glass(p, box, 19)
        x = box.left() + 16
        for (key, text), (kw, tw) in zip(parts, items):
            cap = QRectF(x, box.top() + 8, kw, 22)
            p.setPen(QPen(QColor(255, 255, 255, 40), 1))
            p.setBrush(QColor(255, 255, 255, 26))
            p.drawRoundedRect(cap, 6, 6)
            p.setFont(key_font)
            p.setPen(QColor("white"))
            p.drawText(cap, Qt.AlignmentFlag.AlignCenter, key)
            x += kw + gap
            p.setFont(text_font)
            p.setPen(QColor(255, 255, 255, 190))
            p.drawText(QRectF(x, box.top(), tw + 2, box.height()), Qt.AlignmentFlag.AlignVCenter, text)
            x += tw + sep

    def _keep(self, action: str = "edit"):
        self.done(self, self.pending, action)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.RightButton:
            self.done(None, None)
            return
        if self.waiting:
            button = self._button_at(e.position())
            if button == "ok":
                self._keep()
                return
            if button == "copy":
                self._keep("copy")
                return
            self.reset()  # ✗, or pressing anywhere else, starts a new area
            if button == "no":
                return
        if self.started:
            self.started(self)
        self.start = self.end = e.position()
        self.update()

    def mouseMoveEvent(self, e):
        if self.waiting:
            hover = self._button_at(e.position())
            if hover != self.hover:
                self.hover = hover
                self.setCursor(Qt.CursorShape.PointingHandCursor if hover else Qt.CursorShape.CrossCursor)
                self.update()
        elif self.start is not None:
            self.end = e.position()
            self.update()

    def mouseReleaseEvent(self, e):
        if self.start is None or self.waiting:
            return
        r = self._rect()
        self.pending = None if r.width() < 6 or r.height() < 6 else r
        self.waiting = True
        self.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            if self.waiting:
                self.reset()
            else:
                self.done(None, None)
        elif e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.waiting:
                self._keep()
            else:
                self.done(self, None)
        elif e.matches(QKeySequence.StandardKey.Copy) and self.waiting:
            self._keep("copy")


class Snipper:
    """Freezes all screens at once and returns the chosen picture to `deliver`
    (to edit it), or puts it on the clipboard and calls `copied`."""

    def __init__(self, deliver, copied=None):
        self.deliver, self.copied = deliver, copied
        self.overlays = []

    def start(self):
        shots = [(screen, screen.grabWindow(0)) for screen in QGuiApplication.screens()]
        for screen, shot in shots:
            overlay = SnipOverlay(screen, shot, self._done, self._started)
            overlay.show()
            self.overlays.append(overlay)
        under = QGuiApplication.screenAt(QGuiApplication.primaryScreen().geometry().center())
        for overlay in self.overlays:
            if overlay.screen_ is under or len(self.overlays) == 1:
                overlay.activateWindow()
                overlay.setFocus()

    def _started(self, overlay):
        """A new area on one screen clears a choice left waiting on another."""
        for o in self.overlays:
            if o is not overlay and (o.waiting or o.start is not None):
                o.reset()

    def _done(self, overlay, rect, action: str = "edit"):
        image = None
        if overlay is not None:
            shot = overlay.shot
            if rect is None:
                image = shot.toImage()
            else:
                ratio = shot.width() / max(1, overlay.width())
                box = QRect(round(rect.left() * ratio), round(rect.top() * ratio),
                            round(rect.width() * ratio), round(rect.height() * ratio))
                image = shot.copy(box).toImage()
        for o in self.overlays:
            o.close()
            o.deleteLater()
        self.overlays = []
        if image is not None and not image.isNull():
            if action == "copy":
                QGuiApplication.clipboard().setImage(image)
                if self.copied:
                    QTimer.singleShot(60, self.copied)
            else:
                QTimer.singleShot(60, lambda: self.deliver(image))


# ------------------------------------------------------------ global hotkey

user32 = ctypes.WinDLL("user32", use_last_error=True)
WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
HOTKEY_ID = 0x5350  # "SP"
VK_SNAPSHOT = 0x2C

KEY_NAMES = {0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter", 0x13: "Pause", 0x14: "Caps Lock", 0x1B: "Esc",
             0x20: "Space", 0x21: "Page Up", 0x22: "Page Down", 0x23: "End", 0x24: "Home", 0x25: "Left",
             0x26: "Up", 0x27: "Right", 0x28: "Down", VK_SNAPSHOT: "Print Screen", 0x2D: "Insert",
             0x2E: "Delete", 0x6A: "Num *", 0x6B: "Num +", 0x6D: "Num -", 0x6E: "Num .", 0x6F: "Num /",
             0x91: "Scroll Lock"}
# Keys that are fine on their own; anything else needs Ctrl, Alt, Shift or Win
# or it would stop working for typing.
ALONE_OK = {0x13, VK_SNAPSHOT, 0x2D, 0x91, *range(0x70, 0x88)}


def key_name(vk: int) -> str:
    if vk in KEY_NAMES:
        return KEY_NAMES[vk]
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk)
    if 0x60 <= vk <= 0x69:
        return f"Num {vk - 0x60}"
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x6F}"
    char = user32.MapVirtualKeyW(vk, 2) & 0xFFFF  # punctuation keys, as printed on this keyboard
    return chr(char).upper() if char else f"Key {vk}"


def modifier_text(modifiers: int) -> str:
    return "+".join(name for flag, name in ((MOD_CONTROL, "Ctrl"), (MOD_ALT, "Alt"), (MOD_SHIFT, "Shift"),
                                            (MOD_WIN, "Win")) if modifiers & flag)


def hotkey_text(modifiers: int, vk: int) -> str:
    return "+".join(part for part in (modifier_text(modifiers), key_name(vk)) if part)


def available(modifiers: int, vk: int) -> bool:
    """Whether Windows would let Spinvert have this combination right now."""
    if not user32.RegisterHotKey(None, HOTKEY_ID + 1, modifiers | MOD_NOREPEAT, vk):
        return False
    user32.UnregisterHotKey(None, HOTKEY_ID + 1)
    return True


class Hotkey(QAbstractNativeEventFilter):
    """A key combination (Ctrl+Alt+S by default) that calls `action` from
    anywhere in Windows, on the UI thread."""

    def __init__(self, action, modifiers: int = MOD_CONTROL | MOD_ALT, vk: int = ord("S")):
        super().__init__()
        self.action = action
        self.modifiers, self.vk = modifiers, vk
        self.registered = False
        self.register()

    def register(self) -> bool:
        if not self.registered:
            self.registered = bool(user32.RegisterHotKey(None, HOTKEY_ID, self.modifiers | MOD_NOREPEAT, self.vk))
        return self.registered

    def change(self, modifiers: int, vk: int) -> bool:
        """Switch to another combination. False (and the old one kept) if Windows
        refuses it, usually because another app already uses it."""
        old = self.modifiers, self.vk
        self.unregister()
        self.modifiers, self.vk = modifiers, vk
        if self.register():
            return True
        self.modifiers, self.vk = old
        self.register()
        return False

    @property
    def text(self) -> str:
        return hotkey_text(self.modifiers, self.vk)

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                QTimer.singleShot(0, self.action)
                return True, 0
        return False, 0

    def unregister(self):
        if self.registered:
            user32.UnregisterHotKey(None, HOTKEY_ID)
            self.registered = False
