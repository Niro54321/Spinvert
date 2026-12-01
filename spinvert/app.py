"""The app: tray icon, drop window, single instance, and the glue between them."""

from __future__ import annotations

import ctypes
import getpass
import importlib
import json
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QAction, QCursor
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from spinvert import APP_NAME, __version__, glass, mainthread
from spinvert.capture import Hotkey, Snipper
from spinvert.catalog import detect_engines
from spinvert.dropwindow import DropWindow
from spinvert.jobs import JobManager
from spinvert.progress import ProgressWindow
from spinvert.settings import Settings
from spinvert.theme import app_icon, ui_font
from spinvert.watcher import DragWatcher
from spinvert.wheel import KEY_NAMES, Wheel

SERVER_NAME = f"spinvert-{getpass.getuser()}"


class Controller(QObject):
    def __init__(self, app: QApplication):
        super().__init__()
        self.app = app
        self.settings = Settings.load()
        self.engines = detect_engines(self.settings)
        self.jobs = JobManager(self)
        self.progress = ProgressWindow(self.jobs)
        self.jobs.finished.connect(self._job_finished)
        self.wheel = Wheel(self)
        self.wheel.chosen.connect(self.run_choice)
        self.snapshot = None
        self.watcher = DragWatcher(lambda: self.settings, self.wheel.isVisible, self)
        self.watcher.pressed.connect(self._take_snapshot)
        self.watcher.triggered.connect(
            lambda mode: self.wheel.open_drag(mode, QCursor.pos(), self.snapshot))
        self.watcher.switched.connect(self.wheel.set_mode)
        self.watcher.released.connect(self.wheel.on_button_released)
        self.watcher.escaped.connect(self.wheel.close_wheel)
        self.hotkey = Hotkey(self.take_screenshot, self.settings.screenshot_modifiers, self.settings.screenshot_key)
        app.installNativeEventFilter(self.hotkey)
        self.snipper = None
        self.drop_window = DropWindow(self)
        self.drop_window.place()
        self.batch_saved = 0
        self.batch_failed = 0
        self._told_running = False
        self._build_tray()
        self.watcher.start()
        self.refresh_shortcut()
        self._start_update_checks()
        if not self.hotkey.registered:
            self.tray.showMessage(APP_NAME, f"Another app already uses {self.hotkey.text}, so screenshots "
                                  "need another shortcut. Pick one in Settings.",
                                  QSystemTrayIcon.MessageIcon.Warning, 8000)

    def _take_snapshot(self, x: int, y: int):
        """The screen at the mouse press that may start a drag, before Explorer's
        drag image is drawn. Kept in memory only, for the wheel's glass."""
        try:
            self.snapshot = glass.snapshot_at(x, y)
        except Exception:
            self.snapshot = None

    # tray

    def _build_tray(self):
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(f"{APP_NAME} {__version__}: drag a file, press "
                             f"{KEY_NAMES[self.settings.convert_key]}")
        menu = QMenu()
        for text, slot in [("Open Spinvert", self.show_drop_window),
                           ("Take a screenshot", self.take_screenshot),
                           ("Settings…", self.show_settings),
                           ("Show progress", self.progress.show)]:
            action = QAction(text, menu)
            action.triggered.connect(slot)
            menu.addAction(action)
            if slot == self.take_screenshot:
                self.shot_action = action
        menu.addSeparator()
        self.update_action = QAction("Check for updates", menu)
        self.update_action.triggered.connect(self._update_clicked)
        menu.addAction(self.update_action)
        quit_action = QAction("Quit", menu)
        quit_action.triggered.connect(self.quit)
        menu.addAction(quit_action)
        self.menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.messageClicked.connect(self._message_clicked)
        self.tray.show()

    def _tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_drop_window()

    # updates

    def _start_update_checks(self):
        from spinvert.updates import DAY_MS, Updater

        self.update_release = None
        self.update_offered = False  # the last notice was "an update is out"
        self.updater = Updater(self)
        self.updater.found.connect(self._update_found)
        self.updater.latest.connect(lambda: self.tray.showMessage(
            APP_NAME, f"You have the latest version ({__version__}).", app_icon(), 4000))
        self.updater.failed.connect(self._update_failed)
        self.updater.downloaded.connect(self._install_update)
        self.update_timer = QTimer(self)
        self.update_timer.setInterval(DAY_MS)
        self.update_timer.timeout.connect(self._auto_check)
        self.update_timer.start()
        QTimer.singleShot(15000, self._auto_check)  # after start-up has settled

    def _auto_check(self):
        if self.settings.check_updates and self.update_release is None:
            self.updater.check()

    def _update_found(self, release: dict):
        first = self.update_release is None or self.update_release["version"] != release["version"]
        self.update_release = release
        self.update_action.setText(f"Update to Spinvert {release['version']}…")
        if first:
            self.update_offered = True
            self.tray.showMessage(f"Spinvert {release['version']} is out",
                                  "Click here to update. It takes a few seconds and keeps your settings.",
                                  app_icon(), 15000)

    def _update_clicked(self):
        if self.update_release is None:
            self.updater.check(by_hand=True)
        else:
            self._download_update()

    def _message_clicked(self):
        if self.update_offered and self.update_release is not None:
            self._download_update()

    def _download_update(self):
        self.update_offered = False
        self.update_action.setEnabled(False)
        self.tray.showMessage(APP_NAME, f"Downloading Spinvert {self.update_release['version']}…", app_icon(), 4000)
        self.updater.fetch(self.update_release)

    def _update_failed(self, text: str):
        self.update_action.setEnabled(True)
        self.tray.showMessage(APP_NAME, text, QSystemTrayIcon.MessageIcon.Warning, 6000)

    def _install_update(self, path):
        from spinvert.updates import run_installer

        run_installer(path)
        self.quit()  # the installer replaces the files, then starts Spinvert again

    def show_drop_window(self):
        if not self.drop_window.isVisible():
            self.drop_window.refresh_backdrop()  # while hidden, so the glass shows what's behind
        self.drop_window.show()
        self.drop_window.raise_()
        self.drop_window.activateWindow()

    # screenshots

    def refresh_shortcut(self):
        """Show the screenshot shortcut where it is mentioned."""
        keys = self.hotkey.text if self.hotkey.registered else "no shortcut"
        self.shot_action.setText(f"Take a screenshot\t{keys}")
        self.drop_window.shot.setToolTip(f"Capture an area or the whole screen ({keys} anywhere)")

    def take_screenshot(self):
        if self.snipper is not None and self.snipper.overlays:
            return  # already choosing an area
        self.wheel.close_wheel()
        hidden = self.drop_window.isVisible()
        if hidden:
            self.drop_window.hide()  # keep Spinvert's own window out of the picture
        QTimer.singleShot(250 if hidden else 0, self._snip)

    def _snip(self):
        self.snipper = Snipper(self._edit_screenshot, self._copied_screenshot)
        self.snipper.start()

    def _copied_screenshot(self):
        self.tray.showMessage(APP_NAME, "Screenshot copied. Paste it anywhere with Ctrl+V.", app_icon(), 3000)

    def _edit_screenshot(self, image):
        from spinvert.editors.annotate import edit_screenshot

        result = edit_screenshot(image, self.settings)
        if not result:
            return
        kind, path = result
        text = {"copied": "Screenshot copied. Paste it anywhere with Ctrl+V.",
                "shared": f"Link copied: {path}\nPaste it anywhere with Ctrl+V.",
                }.get(kind) or f"Screenshot saved: {Path(path).name}"
        self.tray.showMessage(APP_NAME, text, app_icon(), 3500)

    def show_settings(self):
        from spinvert.dialogs import SettingsDialog

        dialog = SettingsDialog(self)
        dialog.winId()  # a native window first, so the move below reaches Windows
        dialog.place(self.drop_window if self.drop_window.isVisible() else None)
        dialog.frame.refresh_backdrop()  # while hidden, so the glass shows what's behind
        dialog.exec()
        self.drop_window.update()

    def note_still_running(self):
        if not self._told_running:
            self._told_running = True
            self.tray.showMessage(APP_NAME, "Still running in the tray. Drag a file in Explorer "
                                  f"and press {KEY_NAMES[self.settings.convert_key]}.",
                                  app_icon(), 4000)

    def refresh_engines(self):
        self.engines = detect_engines(self.settings)

    # work

    def open_files(self, paths: list[Path]):
        paths = [p for p in paths if p.exists()]
        if paths:
            self.wheel.open_click(paths, "convert", QCursor.pos())

    def _ask(self, spec: str, paths):
        """Open an editor ("module:function"); its settings, or None if cancelled."""
        module, func = spec.split(":")
        try:
            return getattr(importlib.import_module(module), func)(paths, None)
        except Exception as e:
            self.tray.showMessage(APP_NAME, f"Couldn't open the editor: {e}"[:200],
                                  QSystemTrayIcon.MessageIcon.Warning, 6000)
            return None

    def _submit(self, op, inputs, params, label):
        job_id = self.jobs.submit(op, inputs, params)
        name = inputs[0].name if len(inputs) == 1 else f"{len(inputs)} files"
        self.progress.add_job(job_id, f"{name}  →  {label}")

    def run_choice(self, choice):
        everything = [p for _, inputs in choice.plan for p in inputs]
        if choice.ask:
            answer = self._ask(choice.ask, everything)
            if answer is None:
                return
            mode, params = answer
            if mode == "combine":
                self._submit(choice.alternative, everything, params or {}, choice.alternative.label)
                return
        # Each editor opens once; its settings apply to every file it covers.
        settings = {}
        for op, inputs in choice.plan:
            params = {}
            if op.prepare:
                if op.prepare not in settings:
                    group = [p for o, ins in choice.plan if o.prepare == op.prepare for p in ins]
                    settings[op.prepare] = self._ask(op.prepare, group)
                params = settings[op.prepare]
                if params is None:
                    continue
            self._submit(op, inputs, params, choice.label)

    def _job_finished(self, job_id, outputs, error):
        if error and error != "cancelled":
            self.batch_failed += 1
        elif outputs:
            self.batch_saved += 1
        if not self.jobs.busy():
            QTimer.singleShot(0, self._batch_done)

    def _batch_done(self):
        if self.jobs.busy():
            return
        saved, failed = self.batch_saved, self.batch_failed
        self.batch_saved = self.batch_failed = 0
        if self.progress.isVisible() and not failed:
            return  # the progress window already says it
        if saved or failed:
            text = f"{saved} saved" + (f", {failed} failed" if failed else "")
            self.tray.showMessage(APP_NAME, text, app_icon(), 3000)

    def quit(self):
        self.hotkey.unregister()
        self.watcher.stop()
        self.jobs.shutdown()
        self.tray.hide()
        self.app.quit()


def _forward_to_running(args: list[str]) -> bool:
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if not sock.waitForConnected(400):
        return False
    sock.write(json.dumps(args).encode("utf-8"))
    sock.flush()
    sock.waitForBytesWritten(1000)
    sock.disconnectFromServer()
    return True


def _listen(controller: Controller) -> QLocalServer:
    server = QLocalServer(controller)
    QLocalServer.removeServer(SERVER_NAME)
    server.listen(SERVER_NAME)

    def on_connection():
        conn = server.nextPendingConnection()
        chunks = []
        conn.readyRead.connect(lambda: chunks.append(bytes(conn.readAll())))

        def done():
            chunks.append(bytes(conn.readAll()))
            conn.deleteLater()
            try:
                args = json.loads(b"".join(chunks).decode("utf-8") or "[]")
            except ValueError:
                return
            _handle_args(controller, args)
        conn.disconnected.connect(done)

    server.newConnection.connect(on_connection)
    return server


def _handle_args(controller: Controller, args: list[str]):
    files = [Path(a) for a in args if not a.startswith("--")]
    if files:
        controller.open_files(files)
    elif "--background" not in args:
        controller.show_drop_window()


def main() -> int:
    if sys.platform != "win32":
        print("Spinvert runs on Windows.")
        return 1
    args = sys.argv[1:]
    # Our own app ID, so the taskbar shows Spinvert's icon instead of grouping
    # the window under pythonw.exe with Python's logo.
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Niro54321.Spinvert")
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(app_icon())
    app.setFont(ui_font())
    if _forward_to_running(args):
        return 0
    mainthread.install()
    controller = Controller(app)
    server = _listen(controller)  # noqa: F841 (kept alive for the app's lifetime)
    if not controller.engines["ffmpeg"]:
        controller.tray.showMessage(APP_NAME, "FFmpeg not found, so audio and video are off. "
                                    "Install it with: winget install Gyan.FFmpeg",
                                    QSystemTrayIcon.MessageIcon.Warning, 8000)
    elif not controller.settings.welcomed:
        controller.settings.welcomed = True
        controller.settings.save()
        controller.tray.showMessage(APP_NAME, "Ready. Drag a file in File Explorer, then press "
                                    f"{KEY_NAMES[controller.settings.convert_key]}.", app_icon(), 5000)
    _handle_args(controller, args)
    return app.exec()
