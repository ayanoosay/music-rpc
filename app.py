"""Music RPC — tray / menu bar app with a glass window (macOS and Windows)."""
import socket
import sys
import time

from PySide6.QtCore import (
    QBuffer, QByteArray, QEvent, QIODevice, QObject, QPointF, QRectF, Qt, QTimer, QUrl, Signal,
)
from PySide6.QtGui import (
    QAction, QColor, QGuiApplication, QMovie, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient,
)
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
    QSlider, QSpinBox, QSystemTrayIcon, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout,
    QWidget,
)

from core import Engine
from glass import (
    activate_app, apply_glass, dock_supported, set_dark_titlebar, set_dock_visible, supports_glass,
)
from icons import _note, app_icon, app_pixmap, tray_icon
from settings import APP_DIR, Config
from system import (
    APP_NAME, APP_VERSION, IS_MAC, IS_WIN, accent_color, can_launch_at_login, is_dark, on_color,
    set_login_item,
)

CREATOR = "ayanoosay"
STATUS_TEXT = {
    "stopped": ("#8e8e93", "Paused"),
    "connecting": ("#ff9f0a", "Connecting…"),
    "idle": (None, "Connected"),     # None = use the accent colour
    "playing": ("#30d158", "Sharing"),
}


# ───────────────────────── theme ─────────────────────────
def rgba(c, a):
    return f"rgba({c.red()},{c.green()},{c.blue()},{a})"


def make_check_icon():
    """White check mark used inside ticked checkboxes (QSS needs a file for this)."""
    path = APP_DIR / "assets" / "check.png"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        pm = QPixmap(36, 36)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor("white"), 4.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPolyline([QPointF(9, 19), QPointF(15.5, 25), QPointF(27, 11)])
        p.end()
        pm.save(str(path))
    return path.as_posix()


def build_style(accent, dark, check_path):
    text = QColor(255, 255, 255, 235) if dark else QColor(0, 0, 0, 225)
    sub = "rgba(235,235,245,0.58)" if dark else "rgba(60,60,67,0.62)"
    white_or_black = QColor("white") if dark else QColor("black")
    fill = rgba(white_or_black, 0.08 if dark else 0.045)
    fill2 = rgba(white_or_black, 0.14 if dark else 0.08)
    fill3 = rgba(white_or_black, 0.22 if dark else 0.13)
    border = rgba(white_or_black, 0.14 if dark else 0.10)
    on_acc = on_color(accent).name()
    acc, acc_hi = accent.name(), accent.lighter(112).name()
    acc_sel = rgba(accent, 0.85)

    return f"""
QWidget {{ font-size: 13px; color: {rgba(text, text.alphaF())}; }}
QMainWindow, QWidget#root, QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QLabel {{ background: transparent; }}

QFrame#card {{ background: {fill}; border: 1px solid {border}; border-radius: 18px; }}
QLabel#appTitle {{ font-size: 19px; font-weight: 700; }}
QLabel#pill {{ background: {fill2}; border: 1px solid {border}; border-radius: 13px; padding: 5px 12px; font-weight: 600; }}
QLabel#songTitle {{ font-size: 23px; font-weight: 800; }}
QLabel#songSub {{ font-size: 14px; color: {sub}; }}
QLabel#lyric {{ font-size: 14px; font-style: italic; padding: 6px 10px; }}
QLabel#hint {{ color: {sub}; font-size: 12px; }}
QLabel#time {{ color: {sub}; font-size: 11px; font-weight: 600; }}
QLabel#section {{ color: {sub}; font-size: 11px; font-weight: 700; padding: 4px 6px 0 6px; }}
QLabel#bigTitle {{ font-size: 24px; font-weight: 800; }}
QLabel#creator {{ font-size: 17px; font-weight: 700; color: {acc}; }}

QTabWidget::pane {{ border: none; }}
QTabWidget::tab-bar {{ alignment: center; }}
QTabBar {{ background: transparent; qproperty-drawBase: 0; }}
QTabBar::tab {{ padding: 7px 12px; margin: 0 2px 8px 2px; border-radius: 15px; background: transparent; border: 1px solid transparent; }}
QTabBar::tab:hover {{ background: {fill2}; }}
QTabBar::tab:selected {{ background: {acc}; color: {on_acc}; font-weight: 700; }}

QLineEdit, QSpinBox, QPlainTextEdit, QTableWidget {{
    background: {fill}; border: 1px solid {border}; border-radius: 12px; padding: 6px 9px;
    selection-background-color: {acc}; selection-color: {on_acc};
}}
QLineEdit:focus, QSpinBox:focus {{ border: 1px solid {acc}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}
QTableWidget {{ gridline-color: transparent; padding: 4px; }}
QTableWidget::item {{ padding: 4px; border-radius: 6px; }}
QTableWidget::item:selected {{ background: {acc_sel}; color: {on_acc}; }}
QHeaderView {{ background: transparent; }}
QTableCornerButton::section {{ background: transparent; border: none; }}
QHeaderView::section {{ background: transparent; border: none; padding: 6px; font-weight: 600; color: {sub}; }}

QCheckBox {{ spacing: 9px; background: transparent; }}
QCheckBox:disabled {{ color: {sub}; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 6px; border: 1.5px solid {rgba(white_or_black, 0.35)}; background: {fill}; }}
QCheckBox::indicator:hover {{ border-color: {acc}; }}
QCheckBox::indicator:checked {{ background: {acc}; border: 1.5px solid {acc}; image: url({check_path}); }}

QPushButton {{ background: {fill2}; border: 1px solid {border}; border-radius: 16px; padding: 9px 18px; font-weight: 600; }}
QPushButton:hover {{ background: {fill3}; }}
QPushButton:pressed {{ background: {fill}; }}
QPushButton#primary {{
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 {acc_hi}, stop:1 {acc});
    border: 1px solid {acc}; color: {on_acc};
}}
QPushButton#primary:hover {{ background: {acc_hi}; }}
QPushButton#primary:pressed {{ background: {acc}; }}

QProgressBar {{ background: {fill2}; border: none; border-radius: 3px; min-height: 6px; max-height: 6px; }}
QProgressBar::chunk {{ background: {acc}; border-radius: 3px; }}

QSlider::groove:horizontal {{ height: 6px; background: {fill2}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {acc}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: white; border: 1px solid {rgba(QColor('black'), 0.25)}; width: 16px; height: 16px; margin: -6px 0; border-radius: 9px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {rgba(white_or_black, 0.28)}; border-radius: 4px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""


# ───────────────────────── helpers ─────────────────────────
def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "YOUR-PC-IP" if IS_WIN else "YOUR-MAC-IP"


def make_card():
    f = QFrame()
    f.setObjectName("card")
    return f


def fmt_time(sec):
    sec = max(0, int(sec))
    return f"{sec // 60}:{sec % 60:02d}"


def avg_color(pm):
    """A vivid average colour of a pixmap, used for the glow behind the artwork."""
    c = pm.scaled(1, 1, Qt.AspectRatioMode.IgnoreAspectRatio,
                  Qt.TransformationMode.SmoothTransformation).toImage().pixelColor(0, 0)
    h, s, v, _ = c.getHsvF()
    if h < 0:
        h, s = 0.0, 0.0
    c.setHsvF(h, min(1.0, s * 1.2 + 0.05), max(v, 0.6))
    return c


class Bridge(QObject):
    log = Signal(str)
    state = Signal(dict)


class MusicApp(QApplication):
    """Re-opens the window when the Dock icon is clicked."""
    reopen = Signal()

    def __init__(self, argv):
        super().__init__(argv)
        self._born = time.time()

    def event(self, e):
        if e.type() == QEvent.Type.ApplicationActivate and time.time() - self._born > 2.5:
            self.reopen.emit()
        return super().event(e)


# ───────────────────────── custom widgets ─────────────────────────
class Backdrop(QWidget):
    """Window background: a tinted veil (so the glass isn't see-through) plus a soft glow."""

    def __init__(self):
        super().__init__()
        self.setObjectName("root")
        self.dark, self.accent, self.glow = True, QColor("#5865F2"), QColor("#5865F2")
        self.opacity, self.glass = 78, False

    def paintEvent(self, _e):
        a = self.opacity / 100 if self.glass else 1.0   # solid when there's no glass behind us
        p = QPainter(self)
        base = QColor(24, 24, 28) if self.dark else QColor(246, 246, 249)
        base.setAlphaF(a)
        p.fillRect(self.rect(), base)

        g = QRadialGradient(self.width() * 0.5, -self.height() * 0.05, self.width() * 1.05)
        c = QColor(self.glow)
        c.setAlphaF(min(1.0, (0.34 if self.dark else 0.26) * (0.5 + a * 0.5)))
        g.setColorAt(0.0, c)
        c2 = QColor(self.glow)
        c2.setAlphaF(0.0)
        g.setColorAt(1.0, c2)
        p.fillRect(self.rect(), g)


class ArtLabel(QWidget):
    """Rounded album cover with a soft shadow. Plays animated GIF/WebP covers."""
    colorChanged = Signal(QColor)
    PAD = 26

    def __init__(self, size, radius=24):
        super().__init__()
        self.s, self.r, self.dark = size, radius, True
        self.setFixedSize(size + 2 * self.PAD, size + 2 * self.PAD)
        self._pm = self._movie = self._buf = self._ba = None

    def clear(self):
        if self._movie:
            self._movie.stop()
            self._movie.deleteLater()
        self._pm = self._movie = self._buf = self._ba = None
        self.update()

    def set_data(self, data):
        self.clear()
        ba = QByteArray(data)
        buf = QBuffer(ba)
        buf.open(QIODevice.OpenModeFlag.ReadOnly)
        movie = QMovie(buf, QByteArray(), self)
        if movie.isValid() and movie.frameCount() > 1:
            self._ba, self._buf, self._movie = ba, buf, movie
            movie.frameChanged.connect(self.update)
            movie.jumpToFrame(0)
            first = movie.currentPixmap()
            movie.start()
        else:
            movie.deleteLater()
            pm = QPixmap()
            if not pm.loadFromData(data):
                return
            self._pm, first = pm, pm
        if not first.isNull():
            self.colorChanged.emit(avg_color(first))
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        body = QRectF(self.PAD, self.PAD, self.s, self.s)

        p.setPen(Qt.PenStyle.NoPen)
        for i in range(10):  # layered soft shadow
            grow = i * 1.9
            alpha = int((30 if self.dark else 22) * (1 - i / 10) ** 1.7)
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(body.adjusted(-grow, -grow + 8, grow, grow + 8),
                              self.r + grow, self.r + grow)

        path = QPainterPath()
        path.addRoundedRect(body, self.r, self.r)
        p.setClipPath(path)

        src = self._movie.currentPixmap() if self._movie else self._pm
        if src is not None and not src.isNull():
            dpr = self.devicePixelRatioF()
            px = int(self.s * dpr)
            scaled = src.scaled(px, px, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                Qt.TransformationMode.SmoothTransformation)
            scaled.setDevicePixelRatio(dpr)
            w, h = scaled.width() / dpr, scaled.height() / dpr
            p.drawPixmap(QPointF(body.x() + (self.s - w) / 2, body.y() + (self.s - h) / 2), scaled)
        else:
            p.fillPath(path, QColor(128, 128, 128, 46))
            p.save()
            p.translate(body.x() + self.s * 0.2, body.y() + self.s * 0.17)
            _note(p, self.s * 0.6, QColor(128, 128, 128, 120))
            p.restore()
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 36 if self.dark else 90), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)


# ───────────────────────── main window ─────────────────────────
class MainWindow(QMainWindow):
    ART = 236

    def __init__(self, cfg, engine, bridge):
        super().__init__()
        self.cfg, self.engine = cfg, engine
        self.setWindowTitle(APP_NAME)
        if supports_glass():
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(540, 790)
        self.setMinimumSize(520, 700)
        self.net = QNetworkAccessManager(self)
        self.art_url = None
        self.span = (0, 0)
        self._glass_done = False
        self.accent, self.dark = accent_color(), is_dark()
        self.check_path = make_check_icon()
        self._status = "connecting"

        self.backdrop = Backdrop()
        self.backdrop.opacity = int(cfg.get("bg_opacity"))
        lay = QVBoxLayout(self.backdrop)
        lay.setContentsMargins(22, 38 if IS_MAC else 18, 22, 20)  # top margin clears the traffic lights

        head = QHBoxLayout()
        logo = QLabel()
        lp = app_pixmap(128).scaled(68, 68, Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
        lp.setDevicePixelRatio(2)
        logo.setPixmap(lp)
        title = QLabel(APP_NAME)
        title.setObjectName("appTitle")
        self.pill = QLabel()
        self.pill.setObjectName("pill")
        head.addWidget(logo)
        head.addSpacing(4)
        head.addWidget(title)
        head.addStretch()
        head.addWidget(self.pill)
        lay.addLayout(head)
        lay.addSpacing(8)

        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        tabs.addTab(self._build_now_playing(), "Now Playing")
        tabs.addTab(self._build_settings(), "Settings")
        tabs.addTab(self._build_artwork(), "Artwork")
        tabs.addTab(self._build_phone(), "Phone")
        tabs.addTab(self._build_log(), "Log")
        tabs.addTab(self._build_credits(), "Credits")
        lay.addWidget(tabs)
        self.setCentralWidget(self.backdrop)

        self.apply_theme(force=True)
        bridge.log.connect(self.append_log)
        bridge.state.connect(self.on_state)
        self.on_state({"status": "connecting"})

        self.theme_timer = QTimer(self)      # follow accent colour / dark mode changes live
        self.theme_timer.timeout.connect(self.apply_theme)
        self.theme_timer.start(2000)
        self.progress_timer = QTimer(self)
        self.progress_timer.timeout.connect(self.update_progress)
        self.progress_timer.start(500)

    # ---- theme ----
    def apply_theme(self, force=False):
        accent, dark = accent_color(), is_dark()
        if not force and accent.name() == self.accent.name() and dark == self.dark:
            return
        self.accent, self.dark = accent, dark
        self.setStyleSheet(build_style(accent, dark, self.check_path))
        self.backdrop.dark, self.backdrop.accent = dark, accent
        if self.art_url is None:
            self.backdrop.glow = accent
        self.art.dark = dark
        self.backdrop.update()
        self.art.update()
        set_dark_titlebar(self, dark)
        self.love.setText(f'Made with love <span style="color:{accent.name()}; font-weight:800">&lt;3</span>')
        self._paint_pill()

    def _paint_pill(self):
        color, text = STATUS_TEXT.get(self._status, STATUS_TEXT["idle"])
        self.pill.setText(f'<span style="color:{color or self.accent.name()}">●</span>&nbsp; {text}')

    def showEvent(self, e):
        super().showEvent(e)
        if not self._glass_done:
            self._glass_done = True
            ok, msg = apply_glass(self, self.dark)
            self.backdrop.glass = ok
            self.backdrop.update()
            self.append_log(msg)

    # ---- tabs ----
    def _page(self):
        w = QWidget()
        w.setObjectName("page")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)
        return w, lay

    def _scrolling(self, inner_layout_fn):
        """A page whose content scrolls and whose Save button stays pinned at the bottom."""
        w, lay = self._page()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)
        inner = QWidget()
        inner.setObjectName("page")
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 6, 0)
        il.setSpacing(10)
        inner_layout_fn(il)
        il.addStretch()
        scroll.setWidget(inner)
        lay.addWidget(scroll)
        lay.addWidget(self._save_button())
        return w

    def _section(self, text):
        lbl = QLabel(text.upper())
        lbl.setObjectName("section")
        return lbl

    def _form_card(self):
        card = make_card()
        form = QFormLayout(card)
        form.setContentsMargins(18, 14, 18, 14)
        form.setVerticalSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        return card, form

    def _build_now_playing(self):
        w, lay = self._page()
        self.art = ArtLabel(self.ART)
        self.art.colorChanged.connect(self._set_glow)
        self.title = QLabel("Nothing playing")
        self.title.setObjectName("songTitle")
        self.sub = QLabel("Play something in " + ("the Music app" if IS_MAC else "Apple Music or iTunes"))
        self.sub.setObjectName("songSub")
        for lbl in (self.title, self.sub):
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setWordWrap(True)

        self.prog = QProgressBar()
        self.prog.setRange(0, 1000)
        self.prog.setTextVisible(False)
        self.t_now, self.t_end = QLabel("0:00"), QLabel("0:00")
        for t in (self.t_now, self.t_end):
            t.setObjectName("time")
        times = QHBoxLayout()
        times.addWidget(self.t_now)
        times.addStretch()
        times.addWidget(self.t_end)
        self.prog_box = QWidget()
        pl = QVBoxLayout(self.prog_box)
        pl.setContentsMargins(8, 0, 8, 0)
        pl.setSpacing(4)
        pl.addWidget(self.prog)
        pl.addLayout(times)

        card = make_card()
        cl = QVBoxLayout(card)
        self.lyric = QLabel("")
        self.lyric.setObjectName("lyric")
        self.lyric.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lyric.setWordWrap(True)
        self.lyric.setMinimumHeight(48)
        cl.addWidget(self.lyric)

        self.toggle = QPushButton("Pause")
        self.toggle.setObjectName("primary")
        self.toggle.clicked.connect(self.toggle_engine)

        lay.addWidget(self.art, alignment=Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.title)
        lay.addWidget(self.sub)
        lay.addSpacing(4)
        lay.addWidget(self.prog_box)
        lay.addWidget(card)
        lay.addStretch()
        lay.addWidget(self.toggle)
        self.prog_box.setVisible(False)
        return w

    def _build_settings(self):
        self.f_discord = QLineEdit(self.cfg.get("discord_id"))
        self.f_fallback = QLineEdit(self.cfg.get("fallback_image"))
        self.f_lastfm = QLineEdit(self.cfg.get("lastfm_key"))
        self.f_lastfm.setEchoMode(QLineEdit.EchoMode.Password)
        self.f_sp_id = QLineEdit(self.cfg.get("spotify_client_id"))
        self.f_sp_secret = QLineEdit(self.cfg.get("spotify_client_secret"))
        self.f_sp_secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.f_imgbb = QLineEdit(self.cfg.get("imgbb_api_key"))
        self.f_imgbb.setPlaceholderText("optional, your own API key")
        self.f_imgbb.setToolTip("Covers and GIFs are uploaded to ImgBB so Discord can show them. Leave empty to use "
                                "the built-in key. Get your own free one at api.imgbb.com")
        self.f_imgur = QLineEdit(self.cfg.get("imgur_client_id"))
        self.f_imgur.setPlaceholderText("optional, your own Client ID")
        self.f_imgur.setToolTip("Optional alternative host. Get a free Client ID at api.imgur.com/oauth2/addclient "
                                "(choose \"Anonymous usage\").")
        self.f_lyrics = QCheckBox("Show synced lyrics in the status")
        self.f_lyrics.setChecked(bool(self.cfg.get("show_lyrics")))
        self.f_anim = QCheckBox("Use animated Apple Music artwork when it exists")
        self.f_anim.setChecked(bool(self.cfg.get("animated_artwork")))
        self.f_anim.setToolTip("Converts Apple's motion cover to a GIF and uploads it to an image host "
                               "so Discord can show it. Your own custom artwork always wins.")
        self.f_playerart = QCheckBox("Use the player's own cover when none is found online")
        self.f_playerart.setChecked(bool(self.cfg.get("player_art_fallback")))
        self.f_playerart.setToolTip("For new releases that aren't on iTunes/Deezer yet: takes the cover from "
                                    "Apple Music / your player and uploads it to an image host so Discord can show it.")
        self.f_login = QCheckBox("Launch at login")
        self.f_login.setChecked(bool(self.cfg.get("launch_at_login")))
        if not can_launch_at_login():
            self.f_login.setEnabled(False)
            self.f_login.setToolTip("Only available in the packaged app")
        self.f_menubar = QCheckBox("Menu bar only (hide Dock icon)")
        self.f_menubar.setChecked(bool(self.cfg.get("menu_bar_only")))
        if not dock_supported():
            self.f_menubar.setEnabled(False)
            self.f_menubar.setToolTip("Needs the pyobjc package (see README)")
        self.f_anyplayer = QCheckBox("Accept any media player (not only Apple Music / iTunes)")
        self.f_anyplayer.setChecked(bool(self.cfg.get("win_any_player")))

        self.f_opacity = QSlider(Qt.Orientation.Horizontal)
        self.f_opacity.setRange(40, 100)
        self.f_opacity.setValue(int(self.cfg.get("bg_opacity")))
        self.opacity_lbl = QLabel(f'{self.f_opacity.value()}%')
        self.opacity_lbl.setObjectName("time")
        self.f_opacity.valueChanged.connect(self._preview_opacity)

        def fill(il):
            il.addWidget(self._section("Discord"))
            card, form = self._form_card()
            form.addRow("App ID", self.f_discord)
            form.addRow("Fallback art key", self.f_fallback)
            il.addWidget(card)

            il.addWidget(self._section("Artwork & lyrics"))
            card, form = self._form_card()
            form.addRow("Last.fm key", self.f_lastfm)
            form.addRow("Spotify ID", self.f_sp_id)
            form.addRow("Spotify secret", self.f_sp_secret)
            form.addRow("ImgBB API key", self.f_imgbb)
            form.addRow("Imgur Client ID", self.f_imgur)
            form.addRow("", self.f_anim)
            form.addRow("", self.f_playerart)
            form.addRow("", self.f_lyrics)
            il.addWidget(card)
            hint = QLabel("Last.fm and Spotify are optional. Artwork also comes from iTunes, Deezer and MusicBrainz.")
            hint.setObjectName("hint")
            hint.setWordWrap(True)
            il.addWidget(hint)

            il.addWidget(self._section("App"))
            card, form = self._form_card()
            row = QHBoxLayout()
            row.addWidget(self.f_opacity)
            row.addWidget(self.opacity_lbl)
            form.addRow("Window tint", row)
            form.addRow("", self.f_login)
            if IS_MAC:
                form.addRow("", self.f_menubar)
            if IS_WIN:
                form.addRow("", self.f_anyplayer)
            il.addWidget(card)

        return self._scrolling(fill)

    def _build_artwork(self):
        w, lay = self._page()
        hint = QLabel("Override the cover for specific albums or songs. GIFs work. "
                      "The name must match the album or song title.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Album or song", "Image URL"])
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 190)
        for name, url in self.cfg.get("custom_artwork").items():
            self._add_row(name, url)
        row = QHBoxLayout()
        add = QPushButton("Add")
        add.clicked.connect(lambda: self._add_row("", ""))
        rem = QPushButton("Remove selected")
        rem.clicked.connect(self._remove_rows)
        row.addWidget(add)
        row.addWidget(rem)
        row.addStretch()
        lay.addWidget(hint)
        lay.addWidget(self.table)
        lay.addLayout(row)
        lay.addWidget(self._save_button())
        return w

    def _build_phone(self):
        w, lay = self._page()
        card, form = self._form_card()
        self.f_hook_on = QCheckBox("Accept now-playing from my phone")
        self.f_hook_on.setChecked(bool(self.cfg.get("webhook_enabled")))
        self.f_port = QSpinBox()
        self.f_port.setRange(1024, 65535)
        self.f_port.setValue(int(self.cfg.get("webhook_port")))
        self.f_token = QLineEdit(self.cfg.get("webhook_token"))
        form.addRow("", self.f_hook_on)
        form.addRow("Port", self.f_port)
        form.addRow("Secret token", self.f_token)

        info = QLabel("In an iOS Shortcut, use <b>Get Contents of URL</b> with this address and replace "
                      "the capitals with the Shortcut's variables. Your phone must be on the same Wi-Fi. "
                      "Keep the URL private because it contains your token.")
        info.setObjectName("hint")
        info.setWordWrap(True)
        self.url_box = QLineEdit()
        self.url_box.setReadOnly(True)
        copy = QPushButton("Copy URL")
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.url_box.text()))
        self.f_port.valueChanged.connect(self._refresh_url)
        self.f_token.textChanged.connect(self._refresh_url)
        self._refresh_url()

        lay.addWidget(card)
        lay.addWidget(info)
        lay.addWidget(self.url_box)
        lay.addWidget(copy)
        lay.addStretch()
        lay.addWidget(self._save_button())
        return w

    def _build_log(self):
        w, lay = self._page()
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(500)
        lay.addWidget(self.log_view)
        return w

    def _build_credits(self):
        w, lay = self._page()
        card = make_card()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(24, 30, 24, 30)
        cl.setSpacing(6)

        logo = QLabel()
        pm = app_pixmap(512).scaled(176, 176, Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
        pm.setDevicePixelRatio(2)
        logo.setPixmap(pm)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name = QLabel(APP_NAME)
        name.setObjectName("bigTitle")
        ver = QLabel(f"Version {APP_VERSION}")
        ver.setObjectName("hint")
        by = QLabel("Created by")
        by.setObjectName("hint")
        creator = QLabel(CREATOR)
        creator.setObjectName("creator")
        self.love = QLabel()
        self.love.setTextFormat(Qt.TextFormat.RichText)
        self.love.setStyleSheet("font-size: 15px; font-weight: 600;")
        thanks = QLabel("Window refresh, animated artwork and the Windows port were built together with Claude.")
        thanks.setObjectName("hint")
        thanks.setWordWrap(True)
        for lbl in (name, ver, by, creator, self.love, thanks):
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        cl.addWidget(logo)
        cl.addWidget(name)
        cl.addWidget(ver)
        cl.addSpacing(16)
        cl.addWidget(by)
        cl.addWidget(creator)
        cl.addSpacing(10)
        cl.addWidget(self.love)
        cl.addSpacing(14)
        cl.addWidget(thanks)
        lay.addStretch()
        lay.addWidget(card)
        lay.addStretch()
        return w

    def _save_button(self):
        b = QPushButton("Save && apply")
        b.setObjectName("primary")
        b.clicked.connect(self.save_all)
        return b

    # ---- artwork table ----
    def _add_row(self, name, url):
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(name))
        self.table.setItem(r, 1, QTableWidgetItem(url))
        if not name:
            self.table.editItem(self.table.item(r, 0))

    def _remove_rows(self):
        for r in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(r)

    def _refresh_url(self):
        self.url_box.setText(
            f"http://{local_ip()}:{self.f_port.value()}/update?token={self.f_token.text()}"
            "&song=SONG&artist=ARTIST&album=ALBUM&dur=DURATION")

    def _preview_opacity(self, v):
        self.opacity_lbl.setText(f"{v}%")
        self.backdrop.opacity = v
        self.backdrop.update()

    def _set_glow(self, color):
        self.backdrop.glow = color
        self.backdrop.update()

    # ---- actions ----
    def save_all(self):
        art = {}
        for r in range(self.table.rowCount()):
            n, u = self.table.item(r, 0), self.table.item(r, 1)
            if n and u and n.text().strip() and u.text().strip():
                art[n.text().strip()] = u.text().strip()

        discord_id = self.f_discord.text().strip()
        if not discord_id.isdigit():
            QMessageBox.warning(self, APP_NAME, "The Discord App ID must be a number.")
            return

        self.cfg.update(
            discord_id=discord_id, fallback_image=self.f_fallback.text().strip() or "apple_music",
            lastfm_key=self.f_lastfm.text().strip(), spotify_client_id=self.f_sp_id.text().strip(),
            spotify_client_secret=self.f_sp_secret.text().strip(),
            imgur_client_id=self.f_imgur.text().strip(), imgbb_api_key=self.f_imgbb.text().strip(),
            show_lyrics=self.f_lyrics.isChecked(), animated_artwork=self.f_anim.isChecked(),
            player_art_fallback=self.f_playerart.isChecked(),
            launch_at_login=self.f_login.isChecked(), menu_bar_only=self.f_menubar.isChecked(),
            win_any_player=self.f_anyplayer.isChecked(), bg_opacity=self.f_opacity.value(),
            webhook_enabled=self.f_hook_on.isChecked(), webhook_port=self.f_port.value(),
            webhook_token=self.f_token.text().strip(), custom_artwork=art)
        self.cfg.save()
        if self.f_login.isEnabled() and not set_login_item(self.f_login.isChecked()):
            self.append_log("Could not set launch at login.")
        if IS_MAC and self.f_menubar.isEnabled():
            set_dock_visible(not self.f_menubar.isChecked())
            if self.f_menubar.isChecked():
                activate_app()  # keep this window in front after the Dock icon disappears
        self.engine.art_cache.clear()
        self.engine.restart()
        self.append_log("Settings saved.")

    def toggle_engine(self):
        if self.engine.running:
            self.engine.stop()
        else:
            self.engine.start()

    # ---- signals ----
    def append_log(self, msg):
        self.log_view.appendPlainText(time.strftime("%H:%M:%S  ") + msg)

    def on_state(self, s):
        self._status = s["status"]
        self._paint_pill()
        self.toggle.setText("Resume" if s["status"] == "stopped" else "Pause")
        if s["status"] == "playing":
            self.title.setText(s["title"])
            self.sub.setText(f'{s["artist"]} — {s["album"]}' if s["album"] else s["artist"])
            self.lyric.setText(s.get("lyric", ""))
            self.span = (s.get("start", 0), s.get("end", 0))
            self.update_progress()
            self._load_art(s.get("img", ""))
        elif s["status"] in ("idle", "stopped"):
            self.title.setText("Nothing playing")
            self.sub.setText("Play something in " + ("the Music app" if IS_MAC else "Apple Music or iTunes"))
            self.lyric.setText("")
            self.span = (0, 0)
            self.update_progress()
            self.art.clear()
            self.art_url = None
            self.backdrop.glow = self.accent
            self.backdrop.update()

    def update_progress(self):
        start, end = self.span
        if not (start and end and end > start and self._status == "playing"):
            self.prog_box.setVisible(False)
            return
        total = end - start
        pos = min(max(time.time() - start, 0), total)
        self.prog_box.setVisible(True)
        self.prog.setValue(int(pos / total * 1000))
        self.t_now.setText(fmt_time(pos))
        self.t_end.setText(fmt_time(total))

    def _load_art(self, url):
        if not url.startswith("http") or url == self.art_url:
            return
        self.art_url = url
        req = QNetworkRequest(QUrl(url))
        req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                         QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        reply = self.net.get(req)

        def done():
            if url == self.art_url and reply.error() == reply.NetworkError.NoError:
                self.art.set_data(bytes(reply.readAll()))
            reply.deleteLater()

        reply.finished.connect(done)

    def closeEvent(self, e):
        e.ignore()  # keep running in the Dock / menu bar / system tray
        self.hide()


# ───────────────────────── entry point ─────────────────────────
def main():
    app = MusicApp(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(app_icon())  # also sets the Dock / taskbar icon

    cfg = Config()
    bridge = Bridge()
    engine = Engine(cfg, on_log=bridge.log.emit, on_state=bridge.state.emit)
    win = MainWindow(cfg, engine, bridge)

    tray = QSystemTrayIcon(tray_icon(), app)
    menu = QMenu()
    status_action = QAction("Starting…")
    status_action.setEnabled(False)
    pause_action = QAction("Pause")
    show_action = QAction(f"Open {APP_NAME}")
    quit_action = QAction("Quit")
    menu.addAction(status_action)
    menu.addSeparator()
    menu.addAction(pause_action)
    menu.addAction(show_action)
    menu.addSeparator()
    menu.addAction(quit_action)
    tray.setContextMenu(menu)
    tray.show()

    def reveal():
        if win.isHidden() or win.isMinimized():
            win.showNormal()
        win.raise_()
        win.activateWindow()
        activate_app()

    def on_state(s):
        status_action.setText(STATUS_TEXT.get(s["status"], ("", ""))[1])
        pause_action.setText("Resume" if s["status"] == "stopped" else "Pause")
        if s["status"] == "playing":
            tray.setToolTip(f'{s["title"]} — {s["artist"]}')

    def quit_app():
        engine.shutdown()
        app.quit()

    bridge.state.connect(on_state)
    pause_action.triggered.connect(win.toggle_engine)
    show_action.triggered.connect(reveal)
    quit_action.triggered.connect(quit_app)
    tray.activated.connect(lambda r: reveal() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
    app.reopen.connect(lambda: win.isHidden() and reveal())
    app.aboutToQuit.connect(engine.shutdown)

    if IS_MAC and cfg.get("menu_bar_only"):
        set_dock_visible(False)

    engine.start()
    if "--hidden" not in sys.argv:
        reveal()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
