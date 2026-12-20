"""Native translucent window material behind a Qt window.

  macOS    Liquid Glass (NSGlassEffectView) on macOS 26+, classic vibrancy before that
  Windows  Acrylic backdrop on Windows 11 22H2+
  others   nothing (the app paints a solid background instead)

apply_glass() never raises. It returns (ok, message)."""
import sys

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"


def supports_glass():
    """True when a native translucent material may be available (checked before the window shows)."""
    if IS_MAC:
        return True
    if IS_WIN:
        return sys.getwindowsversion().build >= 22621
    return False


def apply_glass(widget, dark=True):
    if IS_MAC:
        return _apply_mac(widget)
    if IS_WIN:
        return _apply_win(widget, dark)
    return False, "glass: not supported on this OS"


# ───────────────────────── macOS ─────────────────────────
def _apply_mac(widget):
    try:
        import ctypes
        import objc
        from AppKit import NSColor, NSVisualEffectView

        ns_view = objc.objc_object(c_void_p=ctypes.c_void_p(int(widget.winId())))
        window = ns_view.window()
        container = ns_view.superview()
        if window is None or container is None:
            return False, "glass: window not ready"

        window.setOpaque_(False)
        window.setBackgroundColor_(NSColor.clearColor())
        window.setTitlebarAppearsTransparent_(True)
        window.setTitleVisibility_(1)  # NSWindowTitleHidden
        window.setStyleMask_(window.styleMask() | (1 << 15))  # full-size content view

        kind = "vibrancy"
        try:
            cls = objc.lookUpClass("NSGlassEffectView")
            effect = cls.alloc().init()
            if effect.respondsToSelector_(b"setCornerRadius:"):
                effect.setCornerRadius_(0.0)
            kind = "Liquid Glass"
        except Exception:
            effect = NSVisualEffectView.alloc().init()
            effect.setMaterial_(21)       # under-window background
            effect.setBlendingMode_(0)    # behind window
            effect.setState_(1)           # always active

        effect.setFrame_(container.bounds())
        effect.setAutoresizingMask_(18)   # width | height
        container.addSubview_positioned_relativeTo_(effect, -1, ns_view)  # below Qt's view
        return True, f"glass: {kind} enabled"
    except Exception as e:  # pragma: no cover
        return False, f"glass: unavailable ({type(e).__name__}: {e})"


# ───────────────────────── Windows ─────────────────────────
def _apply_win(widget, dark):
    try:
        import ctypes

        if sys.getwindowsversion().build < 22621:
            return False, "glass: needs Windows 11 22H2 or newer (using a solid background)"

        hwnd = int(widget.winId())
        dwm = ctypes.windll.dwmapi

        class MARGINS(ctypes.Structure):
            _fields_ = [("l", ctypes.c_int), ("r", ctypes.c_int), ("t", ctypes.c_int), ("b", ctypes.c_int)]

        def set_attr(attr, value):
            v = ctypes.c_int(value)
            return dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))

        set_attr(20, 1 if dark else 0)                       # DWMWA_USE_IMMERSIVE_DARK_MODE
        dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(-1, -1, -1, -1)))
        if set_attr(38, 3) != 0:                             # DWMWA_SYSTEMBACKDROP_TYPE = acrylic
            return False, "glass: backdrop rejected by Windows (using a solid background)"
        return True, "glass: Acrylic enabled"
    except Exception as e:  # pragma: no cover
        return False, f"glass: unavailable ({type(e).__name__}: {e})"


def set_dark_titlebar(widget, dark):
    """Keep the Windows title bar in sync with light/dark mode."""
    if not IS_WIN:
        return
    try:
        import ctypes
        v = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(int(widget.winId()), 20, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass


# ───────────────────────── Dock (macOS only) ─────────────────────────
def dock_supported():
    if not IS_MAC:
        return False
    try:
        import AppKit  # noqa: F401
        return True
    except Exception:
        return False


def set_dock_visible(visible):
    """Show or hide the Dock icon at runtime. Returns True on success."""
    if not dock_supported():
        return False
    try:
        from AppKit import NSApplication
        # 0 = regular (Dock icon), 1 = accessory (menu bar only)
        NSApplication.sharedApplication().setActivationPolicy_(0 if visible else 1)
        return True
    except Exception:
        return False


def activate_app():
    if not dock_supported():
        return
    try:
        from AppKit import NSApplication
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
    except Exception:
        pass
