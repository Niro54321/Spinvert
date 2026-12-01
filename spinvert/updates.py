"""Tells the user when a newer Spinvert is out, and installs it on request.

Once a day it asks GitHub for the latest release of Niro54321/Spinvert. Nothing
about the user or their files is sent. Installing downloads the release's
installer (checked against the SHA-256 GitHub lists for it), runs it quietly
and lets it start Spinvert again.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
import threading
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from spinvert import __version__

LATEST = "https://api.github.com/repos/Niro54321/Spinvert/releases/latest"
HEADERS = {"User-Agent": f"Spinvert/{__version__}", "Accept": "application/vnd.github+json"}
DAY_MS = 24 * 60 * 60 * 1000


def version_tuple(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", text)[:3])


def newer(latest: str, current: str = __version__) -> bool:
    return version_tuple(latest) > version_tuple(current)


def fetch_latest(timeout: float = 15) -> dict | None:
    """{version, page, installer, sha256} for the latest release, or None."""
    request = urllib.request.Request(LATEST, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        release = json.loads(response.read())
    asset = next((a for a in release.get("assets", []) if a.get("name", "").lower().endswith(".exe")
                  and "setup" in a["name"].lower()), None)
    if not asset:
        return None
    digest = asset.get("digest") or ""
    return {"version": release.get("tag_name", "").lstrip("v"), "page": release.get("html_url", ""),
            "installer": asset["browser_download_url"], "name": asset["name"],
            "sha256": digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else ""}


def download(release: dict) -> Path:
    """The installer in a new temp folder, after its checksum matched."""
    if not release["installer"].startswith("https://github.com/"):
        raise ValueError("unexpected download address")
    folder = Path(tempfile.mkdtemp(prefix="spinvert-update-"))
    target = folder / Path(release["name"]).name
    sha = hashlib.sha256()
    request = urllib.request.Request(release["installer"], headers={"User-Agent": HEADERS["User-Agent"]})
    with urllib.request.urlopen(request, timeout=60) as response, open(target, "wb") as out:
        while chunk := response.read(1 << 20):
            sha.update(chunk)
            out.write(chunk)
    if release["sha256"] and sha.hexdigest() != release["sha256"]:
        target.unlink(missing_ok=True)
        raise ValueError("the download didn't match its checksum")
    return target


def run_installer(path: Path) -> None:
    """Quiet install over this copy; the installer closes Spinvert and starts it again."""
    subprocess.Popen([str(path), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/MERGETASKS=!ffmpeg",
                      "/RESTARTSPINVERT=1"], close_fds=True)


class Updater(QObject):
    """Checks in a background thread and reports on the Qt thread."""

    found = Signal(dict)        # a newer release
    latest = Signal()           # asked by hand, and this is the newest
    failed = Signal(str)        # asked by hand, and the check or download failed
    downloaded = Signal(object)  # Path of the installer, ready to run

    def check(self, by_hand: bool = False) -> None:
        def work():
            try:
                release = fetch_latest()
            except Exception:
                release = None
                if by_hand:
                    self.failed.emit("Couldn't reach GitHub to check for updates.")
                    return
            if release and newer(release["version"]):
                self.found.emit(release)
            elif by_hand and release is not None:
                self.latest.emit()
            elif by_hand:
                self.failed.emit("Couldn't find the latest release on GitHub.")
        threading.Thread(target=work, daemon=True).start()

    def fetch(self, release: dict) -> None:
        def work():
            try:
                self.downloaded.emit(download(release))
            except Exception as e:
                self.failed.emit(f"Couldn't download the update: {e}")
        threading.Thread(target=work, daemon=True).start()
