"""App/tray icons drawn in code (no image assets needed)."""
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPixmap, QPolygonF


def _note(p, size, color):
    u = size / 128
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawEllipse(QRectF(30 * u, 78 * u, 36 * u, 28 * u))
    p.drawRect(QRectF(58 * u, 26 * u, 8 * u, 68 * u))
    p.drawPolygon(QPolygonF([QPointF(66 * u, 26 * u), QPointF(98 * u, 40 * u),
                             QPointF(98 * u, 58 * u), QPointF(66 * u, 46 * u)]))


def app_pixmap(size=1024):
    """Rounded square with a glassy graphite gradient."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    m = size * 0.098
    body = QRectF(m, m, size - 2 * m, size - 2 * m)
    path = QPainterPath()
    path.addRoundedRect(body, size * 0.18, size * 0.18)

    g = QLinearGradient(body.topLeft(), body.bottomRight())
    # Neutral graphite on purpose: no colour of its own, so it sits well with
    # gray / tinted icon styles instead of fighting them.
    g.setColorAt(0, QColor("#8C8C92"))
    g.setColorAt(0.5, QColor("#56565C"))
    g.setColorAt(1, QColor("#2B2B2F"))
    p.fillPath(path, g)

    # top gloss
    p.setClipPath(path)
    gloss = QLinearGradient(0, body.top(), 0, body.center().y())
    gloss.setColorAt(0, QColor(255, 255, 255, 110))
    gloss.setColorAt(1, QColor(255, 255, 255, 0))
    p.fillRect(QRectF(body.left(), body.top(), body.width(), body.height() / 2), gloss)
    p.setClipping(False)

    p.save()
    p.translate(size * 0.19, size * 0.17)
    _note(p, size * 0.62, QColor(255, 255, 255, 245))
    p.restore()
    p.end()
    return pm


def app_icon():
    return QIcon(app_pixmap(512))


def tray_icon():
    """Menu bar: a black template mask on macOS (the system makes it gray/white to
    match the menu bar). Other platforms get the normal app icon."""
    if sys.platform != "darwin":
        return app_icon()
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    _note(p, 64, QColor("black"))
    p.end()
    icon = QIcon(pm)
    icon.setIsMask(True)  # adapts to light/dark menu bar
    return icon
