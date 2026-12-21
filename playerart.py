"""Cover art straight from the player.

Brand-new releases often aren't on iTunes / Deezer / Last.fm / ... yet, so no cover
is found online. The player itself always has the cover, so we take it from there:

  macOS    ask the Music app for the artwork of the current track (AppleScript)
  Windows  read the thumbnail the player publishes to the media controls

The image is shrunk with ffmpeg (when available), uploaded to a public host (Imgur / ImgBB, with catbox.moe as a backup) because
Discord needs an image URL, and that URL is returned.

Best-effort: any failure just means "no cover from the player"."""
import asyncio
import os
import shutil
import subprocess
import sys
import tempfile

from animated import find_ffmpeg, upload_file

MAX_RAW_BYTES = 12 * 1024 * 1024    # ignore absurdly large covers
MAX_UPLOAD_BYTES = 6 * 1024 * 1024  # when ffmpeg is missing and we upload the original

# macOS: write the artwork of the CURRENT track to a file. The title check makes sure
# we don't grab the cover of a song that started a moment after we polled.
MAC_SCRIPT = '''
on run argv
    set wantTitle to item 1 of argv
    set outPath to item 2 of argv
    tell application "Music"
        if player state is not playing then return "stopped"
        set t to current track
        if (name of t) is not wantTitle then return "changed"
        if (count of artworks of t) is 0 then return "none"
        set d to raw data of artwork 1 of t
    end tell
    set f to open for access (POSIX file outPath) with write permission
    try
        set eof f to 0
        write d to f
        close access f
    on error
        try
            close access f
        end try
        return "error"
    end try
    return "ok"
end run
'''


def _sniff_ext(path):
    """File extension for common image types, based on the first bytes."""
    try:
        with open(path, "rb") as f:
            head = f.read(12)
    except OSError:
        return None
    if head.startswith(b"\xff\xd8"):
        return ".jpg"
    if head.startswith(b"\x89PNG"):
        return ".png"
    if head[:4] == b"GIF8":
        return ".gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    return None


# ───────────────────────── macOS ─────────────────────────
def _export_mac(title, out_path):
    try:
        r = subprocess.run(["osascript", "-", title, out_path], input=MAC_SCRIPT,
                           capture_output=True, text=True, timeout=20)
    except Exception:
        return False
    return (r.returncode == 0 and r.stdout.strip() == "ok"
            and os.path.exists(out_path) and 0 < os.path.getsize(out_path) <= MAX_RAW_BYTES)


# ───────────────────────── Windows ─────────────────────────
async def _thumbnail_bytes(title, any_player):
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
    )
    from winrt.windows.storage.streams import DataReader
    from winmedia import APPLE_HINTS

    manager = await Manager.request_async()
    for session in manager.get_sessions():
        app_id = (session.source_app_user_model_id or "").lower()
        if not any_player and not any(h in app_id for h in APPLE_HINTS):
            continue
        props = await session.try_get_media_properties_async()
        if (props.title or "").strip() != title or props.thumbnail is None:
            continue
        stream = await props.thumbnail.open_read_async()
        size = int(stream.size)
        if size <= 0 or size > MAX_RAW_BYTES:
            return None
        try:
            reader = DataReader(stream)
        except Exception:
            reader = DataReader(stream.get_input_stream_at(0))
        await reader.load_async(size)
        data = bytearray(size)
        reader.read_bytes(data)
        try:
            reader.close()
            stream.close()
        except Exception:
            pass
        return bytes(data)
    return None


def _export_win(title, any_player, out_path):
    try:
        data = asyncio.run(_thumbnail_bytes(title, any_player))
        if not data:
            return False
        with open(out_path, "wb") as f:
            f.write(data)
        return True
    except Exception:
        return False


# ───────────────────────── shrink + upload ─────────────────────────
def _shrink(raw_path, tmp_dir):
    """Returns the path of a small JPEG (or the original if ffmpeg is missing), or None."""
    ext = _sniff_ext(raw_path)
    src = raw_path
    if ext:
        src = os.path.join(tmp_dir, "raw" + ext)
        os.replace(raw_path, src)
    ffmpeg = find_ffmpeg()
    if ffmpeg:
        out = os.path.join(tmp_dir, "cover.jpg")
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", src, "-frames:v", "1",
               "-vf", "scale='min(600,iw)':-2", "-q:v", "3", out]
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
        try:
            subprocess.run(cmd, check=True, capture_output=True, timeout=30, **kwargs)
            if os.path.exists(out) and os.path.getsize(out) > 0:
                return out
        except Exception:
            pass
    # no ffmpeg (or it failed): upload the original if it's a normal, small image
    if ext and os.path.getsize(src) <= MAX_UPLOAD_BYTES:
        out = os.path.join(tmp_dir, "cover" + ext)
        shutil.copyfile(src, out)
        return out
    return None


def fetch(http, title, any_player, log, keys=None):
    """Cover of the song that is playing right now -> (public_url, expires_timestamp),
    or (None, 0). `expires` is 0 for permanent hosting."""
    with tempfile.TemporaryDirectory() as tmp:
        raw = os.path.join(tmp, "raw.bin")
        if sys.platform == "darwin":
            ok = _export_mac(title, raw)
        elif sys.platform == "win32":
            ok = _export_win(title, any_player, raw)
        else:
            ok = False
        if not ok:
            log("The player has no cover for this song (or it isn't available).")
            return None, 0

        out = _shrink(raw, tmp)
        if not out:
            log("Could not prepare the cover from the player.")
            return None, 0

        mime = "image/png" if out.endswith(".png") else "image/gif" if out.endswith(".gif") \
            else "image/webp" if out.endswith(".webp") else "image/jpeg"
        url, expires = upload_file(http, out, mime, keys, log)
        if not url:
            log("Could not upload the cover from the player.")
            return None, 0
        return url, expires
