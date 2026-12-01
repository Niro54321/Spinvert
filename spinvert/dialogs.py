"""The settings window."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPainter
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QSlider, QVBoxLayout, QWidget)

from spinvert import system
from spinvert.capture import (ALONE_OK, MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, VK_SNAPSHOT, available,
                              hotkey_text, modifier_text)
from spinvert.glassui import MARGIN, GlassFrame
from spinvert.settings import KEYS
from spinvert.theme import app_icon
from spinvert.util import find_ffmpeg

KEY_LABELS = {"shift": "Shift", "ctrl": "Ctrl", "alt": "Alt"}
QUALITY_LABELS = {"high": "High (bigger files)", "balanced": "Balanced", "small": "Small files"}
ENGINE_LABELS = [("ffmpeg", "FFmpeg"), ("pandoc", "Pandoc"), ("word", "Word"),
                 ("powerpoint", "PowerPoint"), ("excel", "Excel")]


class ShortcutButton(QPushButton):
    """Shows a key combination. Click it, then press the keys you want (Shift+Esc,
    Ctrl+Alt+S, F9...). Esc on its own cancels."""

    MODIFIERS = ((Qt.KeyboardModifier.ControlModifier, MOD_CONTROL), (Qt.KeyboardModifier.AltModifier, MOD_ALT),
                 (Qt.KeyboardModifier.ShiftModifier, MOD_SHIFT), (Qt.KeyboardModifier.MetaModifier, MOD_WIN))
    OWN = {Qt.Key.Key_Control: MOD_CONTROL, Qt.Key.Key_Alt: MOD_ALT, Qt.Key.Key_Shift: MOD_SHIFT,
           Qt.Key.Key_Meta: MOD_WIN}
    BARE = {*OWN, Qt.Key.Key_AltGr}

    HINT = "Click it, then press the keys you want."

    def __init__(self, hotkey):
        super().__init__()
        self.hotkey = hotkey
        self.note = QLabel(self.HINT)  # what to do, or why a combination can't be used
        self.note.setProperty("muted", True)
        self.note.setWordWrap(True)
        self.modifiers, self.vk = hotkey.modifiers, hotkey.vk
        self.recording = False
        self.setMinimumWidth(200)
        self.setToolTip("Click, then press the keys you want to use")
        self.clicked.connect(self._start)
        self._show()

    def _show(self, text: str | None = None):
        self.setText(text or hotkey_text(self.modifiers, self.vk))

    def _mods(self, event) -> int:
        return sum(flag for qt_flag, flag in self.MODIFIERS if event.modifiers() & qt_flag)

    def _start(self):
        if self.recording:
            return
        self.recording = True
        self.hotkey.unregister()  # or pressing the current shortcut would take a screenshot
        self._show("Press the keys…")
        self.note.setText("Esc cancels")
        self.grabKeyboard()

    def _stop(self):
        self.recording = False
        self.releaseKeyboard()
        self.hotkey.register()
        self._show()
        self.note.setText(self.HINT)

    def _take(self, modifiers: int, vk: int):
        if not modifiers and vk not in ALONE_OK:
            self._show("Press the keys…")
            self.note.setText(f"{hotkey_text(modifiers, vk)} alone would stop it typing. Add Ctrl, Alt, Shift or Win")
        elif not available(modifiers, vk):
            self._show("Press the keys…")
            self.note.setText(f"Another app on this PC already uses {hotkey_text(modifiers, vk)}. Try another")
        else:
            self.modifiers, self.vk = modifiers, vk
            self._stop()

    def keyPressEvent(self, e):
        if not self.recording:
            super().keyPressEvent(e)
            return
        e.accept()
        mods = self._mods(e)
        if e.key() in self.BARE:
            mods |= self.OWN.get(e.key(), 0)  # Qt leaves a modifier key out of its own press
            self._show(f"{modifier_text(mods)}+…" if mods else "Press the keys…")
        elif e.key() == Qt.Key.Key_Escape and not mods:
            self._stop()
        elif e.nativeVirtualKey():
            self._take(mods, e.nativeVirtualKey())

    def keyReleaseEvent(self, e):
        if not self.recording:
            super().keyReleaseEvent(e)
            return
        e.accept()
        if e.key() == Qt.Key.Key_Print:  # Windows sends Print Screen as a release only
            self._take(self._mods(e), VK_SNAPSHOT)

    def focusOutEvent(self, e):
        if self.recording:
            self._stop()
        super().focusOutEvent(e)


class SettingsDialog(QDialog):
    """Settings, as a liquid-glass card like the drop window."""

    def __init__(self, controller):
        super().__init__(None, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.controller = controller
        s = controller.settings
        self.setWindowTitle("Spinvert settings")
        self.setWindowIcon(app_icon())
        self.resize(600, 760)
        self.frame = GlassFrame(self, "Settings")

        self.convert_key = self._key_box(s.convert_key)
        self.tools_key = self._key_box(s.tools_key)
        self.explorer_only = QCheckBox("Only react to drags that start in File Explorer")
        self.explorer_only.setChecked(s.explorer_only)
        self.image_quality = QSlider(Qt.Orientation.Horizontal)
        self.image_quality.setRange(40, 100)
        self.image_quality.setValue(s.image_quality)
        quality_value = QLabel(str(s.image_quality))
        quality_value.setMinimumWidth(28)
        self.image_quality.valueChanged.connect(lambda v: quality_value.setText(str(v)))
        quality_row = QHBoxLayout()
        quality_row.addWidget(self.image_quality, 1)
        quality_row.addWidget(quality_value)
        self.video_quality = QComboBox()
        for key, label in QUALITY_LABELS.items():
            self.video_quality.addItem(label, key)
        self.video_quality.setCurrentIndex(list(QUALITY_LABELS).index(s.video_quality))
        self.ffmpeg = QLineEdit(s.ffmpeg_path)
        detected = find_ffmpeg()
        self.ffmpeg.setPlaceholderText(str(detected) if detected else "Not found: install FFmpeg")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        ffmpeg_row = QHBoxLayout()
        ffmpeg_row.addWidget(self.ffmpeg, 1)
        ffmpeg_row.addWidget(browse)
        self.shortcut = ShortcutButton(controller.hotkey)
        shortcut_row = QHBoxLayout()
        shortcut_row.addWidget(self.shortcut)
        shortcut_row.addStretch()
        from spinvert import share

        self.share_server = QLineEdit(s.share_server)
        self.share_server.setPlaceholderText(share.DEFAULT_SERVER or "https://… (your own share server)")
        links = QPushButton("Shared links…")
        links.setToolTip("Every screenshot you shared, with its delete link")
        links.clicked.connect(self._links)
        share_row = QHBoxLayout()
        share_row.addWidget(self.share_server, 1)
        share_row.addWidget(links)
        self.startup = QCheckBox("Start Spinvert when Windows starts")
        self.startup.setChecked(system.startup_enabled())
        self.sendto = QCheckBox("Add Spinvert to the right-click \"Send to\" menu")
        self.sendto.setChecked(system.sendto_enabled())
        self.check_updates = QCheckBox("Tell me when a new version is out")
        self.check_updates.setChecked(s.check_updates)
        engines = controller.engines
        engine_row = QHBoxLayout()
        engine_row.setSpacing(6)
        for key, name in ENGINE_LABELS:
            chip = QLabel(f"{'●' if engines.get(key) else '○'}  {name}")
            chip.setProperty("chip", True)
            chip.setProperty("on", bool(engines.get(key)))
            chip.setToolTip("Found on this PC" if engines.get(key) else "Not found on this PC")
            engine_row.addWidget(chip)
        engine_row.addStretch()
        engines_box = QWidget()
        engines_box.setLayout(engine_row)
        engine_row.setContentsMargins(0, 0, 0, 0)
        engines_box.setToolTip("Word, PowerPoint and Excel are used for Office to PDF. "
                               "Without Word, documents still convert to PDF with Spinvert's own writer.")

        sections = QVBoxLayout()
        sections.setSpacing(8)
        for title, rows in (
                ("Wheels", [("Convert wheel", self.convert_key), ("Tools wheel", self.tools_key),
                            ("", self.explorer_only)]),
                ("Screenshots", [("Shortcut", shortcut_row), ("", self.shortcut.note),
                                 ("Share server", share_row)]),
                ("Quality", [("JPG and WebP", quality_row), ("Video", self.video_quality)]),
                ("System", [("FFmpeg", ffmpeg_row), ("", self.startup), ("", self.sendto), ("", self.check_updates),
                            ("Engines", engines_box)])):
            heading = QLabel(title.upper())
            heading.setProperty("section", True)
            sections.addWidget(heading)
            form = QFormLayout()
            form.setContentsMargins(14, 12, 14, 12)
            form.setHorizontalSpacing(16)
            form.setVerticalSpacing(10)
            form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            for name, field in rows:
                form.addRow(name, field)
            for i in range(form.rowCount()):  # the names line up in every section
                item = form.itemAt(i, QFormLayout.ItemRole.LabelRole)
                if item is not None and item.widget() is not None:
                    item.widget().setMinimumWidth(104)
            box = QWidget()
            box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            box.setProperty("card", True)
            box.setLayout(form)
            sections.addWidget(box)

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save")
        save.setProperty("primary", True)
        save.setDefault(True)
        save.clicked.connect(self._save)
        top = QHBoxLayout()
        top.addStretch()
        top.addWidget(self.frame.close_button(self.reject))
        bottom = QHBoxLayout()
        bottom.addStretch()
        bottom.addWidget(cancel)
        bottom.addWidget(save)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(MARGIN + 18, MARGIN + 10, MARGIN + 18, MARGIN + 16)
        layout.setSpacing(10)
        layout.addLayout(top)
        layout.addSpacing(10)
        layout.addLayout(sections)
        layout.addStretch()
        layout.addLayout(bottom)
        self.frame.style_children()

    def place(self, anchor=None) -> None:
        """Centre on the drop window when it is open, else on the screen."""
        area = anchor.frameGeometry() if anchor is not None else \
            QGuiApplication.primaryScreen().availableGeometry()
        self.move(area.center().x() - self.width() // 2, area.center().y() - self.height() // 2)

    # window events

    def paintEvent(self, event):
        p = QPainter(self)
        self.frame.paint(p)
        p.end()

    def moveEvent(self, event):
        self.frame.moved()

    def resizeEvent(self, event):
        self.frame.resized()

    def mousePressEvent(self, event):
        self.frame.press(event)

    # settings

    @staticmethod
    def _key_box(current: str) -> QComboBox:
        box = QComboBox()
        for key in KEYS:
            box.addItem(KEY_LABELS[key], key)
        box.setCurrentIndex(KEYS.index(current))
        return box

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Find ffmpeg.exe", "", "ffmpeg.exe (ffmpeg.exe)")
        if path:
            self.ffmpeg.setText(path)

    def _links(self):
        import os

        from spinvert import share

        if not share.history():
            QMessageBox.information(self, "Spinvert", "You haven't shared any screenshots yet.")
            return
        share.write_page(share.history())
        os.startfile(share.history_page())

    def _save(self):
        from spinvert import share

        server = self.share_server.text().strip().rstrip("/")
        if server and not share.valid_server(server):
            QMessageBox.warning(self, "Spinvert", "The share server address must start with https://.")
            return
        convert_key = self.convert_key.currentData()
        tools_key = self.tools_key.currentData()
        if convert_key == tools_key:
            QMessageBox.warning(self, "Spinvert", "The two wheels need different keys.")
            return
        hotkey = self.controller.hotkey
        wanted = self.shortcut.modifiers, self.shortcut.vk
        if wanted != (hotkey.modifiers, hotkey.vk) and not hotkey.change(*wanted):
            QMessageBox.warning(self, "Spinvert", f"Windows wouldn't give Spinvert {hotkey_text(*wanted)}: "
                                "another app already uses it. Please pick another shortcut.")
            return
        s = self.controller.settings
        s.screenshot_modifiers, s.screenshot_key = hotkey.modifiers, hotkey.vk
        s.share_server = server
        s.convert_key, s.tools_key = convert_key, tools_key
        s.explorer_only = self.explorer_only.isChecked()
        s.image_quality = self.image_quality.value()
        s.video_quality = self.video_quality.currentData()
        s.ffmpeg_path = self.ffmpeg.text().strip()
        s.check_updates = self.check_updates.isChecked()
        s.save()
        try:
            if self.startup.isChecked() != system.startup_enabled():
                system.set_startup(self.startup.isChecked())
            if self.sendto.isChecked() != system.sendto_enabled():
                system.set_sendto(self.sendto.isChecked())
        except Exception as e:
            QMessageBox.warning(self, "Spinvert", f"Couldn't change the Windows setting: {e}")
        self.controller.refresh_engines()
        self.controller.refresh_shortcut()
        self.accept()
