"""Builds the app icon for the current OS. Run from the project root.
  macOS    -> icon.icns (needs iconutil)
  Windows  -> icon.ico
Also writes icon.png everywhere."""
import os
import struct
import subprocess
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QBuffer, QIODevice, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from icons import app_pixmap  # noqa: E402

app = QGuiApplication([])
big = app_pixmap(1024)


def scaled(px):
    return big.scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


def png_bytes(px):
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    scaled(px).save(buf, "PNG")
    return bytes(buf.data())


def write_ico(path, sizes=(16, 24, 32, 48, 64, 128, 256)):
    images = [png_bytes(s) for s in sizes]
    out = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    for s, data in zip(sizes, images):
        out += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    with open(path, "wb") as f:
        f.write(out + b"".join(images))


scaled(512).save("icon.png")
if sys.platform == "darwin":
    os.makedirs("icon.iconset", exist_ok=True)
    for base in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            px = base * scale
            name = f"icon_{base}x{base}{'@2x' if scale == 2 else ''}.png"
            scaled(px).save(f"icon.iconset/{name}")
    subprocess.run(["iconutil", "-c", "icns", "icon.iconset", "-o", "icon.icns"], check=True)
    print("icon.icns created")
elif sys.platform == "win32":
    write_ico("icon.ico")
    print("icon.ico created")
else:
    write_ico("icon.ico")
    print("icon.png and icon.ico created")
