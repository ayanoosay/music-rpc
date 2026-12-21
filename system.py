"""Small OS helpers shared by the app: config folder, system accent colour,
dark-mode detection and "launch at login" for macOS and Windows."""
import os
import plistlib
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"

APP_NAME = "Music RPC"
APP_VERSION = "1.1.0"


def config_dir():
    if IS_MAC:
        return Path.home() / "Library" / "Application Support" / "MusicRPC"
    if IS_WIN:
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "MusicRPC"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "MusicRPC"


# ───────────────────────── look & feel ─────────────────────────
def accent_color():
    """The system accent colour (pink on a pink Mac). Falls back to Discord blurple."""
    if IS_MAC:
        try:
            from AppKit import NSColor, NSColorSpace
            c = NSColor.controlAccentColor().colorUsingColorSpace_(NSColorSpace.sRGBColorSpace())
            if c is not None:
                return QColor.fromRgbF(c.redComponent(), c.greenComponent(), c.blueComponent())
        except Exception:
            pass
    pal = QGuiApplication.palette()
    for role_name in ("Accent", "Highlight"):  # Accent needs Qt 6.6+
        role = getattr(QPalette.ColorRole, role_name, None)
        if role is not None:
            c = pal.color(role)
            if c.isValid() and c.alpha() > 0:
                return QColor(c.red(), c.green(), c.blue())
    return QColor("#5865F2")


def is_dark():
    try:
        scheme = QGuiApplication.styleHints().colorScheme()
        if scheme == Qt.ColorScheme.Dark:
            return True
        if scheme == Qt.ColorScheme.Light:
            return False
    except Exception:
        pass
    return QGuiApplication.palette().color(QPalette.ColorRole.Window).lightness() < 128


def on_color(bg):
    """Black or white text, whichever reads better on `bg`."""
    lum = 0.299 * bg.red() + 0.587 * bg.green() + 0.114 * bg.blue()
    return QColor("#111111") if lum > 170 else QColor("white")


# ───────────────────────── launch at login ─────────────────────────
MAC_LOGIN_AGENT = Path.home() / "Library" / "LaunchAgents" / "com.musicrpc.app.plist"
WIN_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def app_bundle():
    """Path of the packaged .app (macOS) or None."""
    if IS_MAC and getattr(sys, "frozen", False):
        p = Path(sys.executable).resolve()
        if len(p.parents) > 2 and p.parents[1].name == "Contents":
            return p.parents[2]
    return None


def can_launch_at_login():
    if IS_MAC:
        return app_bundle() is not None
    if IS_WIN:
        return bool(getattr(sys, "frozen", False))
    return False


def set_login_item(enabled):
    """Returns True on success."""
    if IS_MAC:
        if not enabled:
            MAC_LOGIN_AGENT.unlink(missing_ok=True)
            return True
        bundle = app_bundle()
        if not bundle:
            return False
        MAC_LOGIN_AGENT.parent.mkdir(parents=True, exist_ok=True)
        with open(MAC_LOGIN_AGENT, "wb") as f:
            plistlib.dump({"Label": "com.musicrpc.app", "RunAtLoad": True,
                           "ProgramArguments": ["/usr/bin/open", "-a", str(bundle), "--args", "--hidden"]}, f)
        return True
    if IS_WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                if enabled:
                    if not getattr(sys, "frozen", False):
                        return False
                    winreg.SetValueEx(k, "MusicRPC", 0, winreg.REG_SZ, f'"{sys.executable}" --hidden')
                else:
                    try:
                        winreg.DeleteValue(k, "MusicRPC")
                    except FileNotFoundError:
                        pass
            return True
        except Exception:
            return False
    return False
