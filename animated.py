"""Animated ("motion") Apple Music album artwork.

Apple's public API doesn't hand out motion artwork, but the album pages on
music.apple.com embed it. The pipeline is:

  1. read the motion video (HLS .m3u8) out of the album page
  2. let ffmpeg turn a few seconds of it into a small looping GIF
  3. upload the GIF so Discord can fetch it (Discord needs a public image URL)
  4. remember the result, per album, so it only happens once

Everything here is best-effort: any failure just means "no animated artwork"."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.parse import urljoin

import requests

MOTION_KEYS = ("motionDetailSquare", "motionSquareVideo1x1", "motionDetailTall", "motionTallVideo3x4")
NEGATIVE_TTL = 7 * 24 * 3600     # re-check albums without motion art after a week
MAX_GIF_BYTES = 8 * 1024 * 1024  # keep Discord happy
IMGUR = "https://api.imgur.com/3/image"
IMGBB = "https://api.imgbb.com/1/upload"
CATBOX = "https://catbox.moe/user/api.php"
LITTERBOX = "https://litterbox.catbox.moe/resources/internals/api.php"


# ───────────────────────── ffmpeg ─────────────────────────
def find_ffmpeg():
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.exists(exe):
            if not os.access(exe, os.X_OK):
                try:
                    os.chmod(exe, 0o755)
                except OSError:
                    pass
            return exe
    except Exception:
        pass
    found = shutil.which("ffmpeg")
    if found:
        return found
    for p in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"):
        if os.path.exists(p):
            return p
    return None


# ───────────────────────── Apple page parsing ─────────────────────────
def _walk(obj, key):
    """Yield every value stored under `key` anywhere in a nested JSON structure."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from _walk(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v, key)


def motion_video_url(html):
    """Return the .m3u8 URL of the album's motion artwork, or None."""
    m = re.search(r'<script[^>]*id="serialized-server-data"[^>]*>(.*?)</script>', html, re.S)
    if m:
        try:
            data = json.loads(m.group(1))
            for ev in _walk(data, "editorialVideo"):
                if not isinstance(ev, dict):
                    continue
                for key in MOTION_KEYS:
                    video = (ev.get(key) or {}).get("video")
                    if isinstance(video, str) and ".m3u8" in video:
                        return video
        except ValueError:
            pass
    # Fallback if the page structure changes: look for the key directly in the raw text.
    for key in MOTION_KEYS:
        m = re.search(rf'"{key}"\s*:\s*\{{.{{0,4000}}?"video"\s*:\s*"(https:[^"]+?\.m3u8[^"]*)"', html, re.S)
        if m:
            return m.group(1).replace("\\/", "/").replace("\\u002F", "/")
    return None


def pick_variant(http, master_url, want_width=480):
    """From an HLS master playlist choose the smallest stream that is at least `want_width` wide."""
    try:
        text = http.get(master_url, timeout=8).text
    except Exception:
        return master_url
    variants, lines = [], text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("#EXT-X-STREAM-INF"):
            res = re.search(r"RESOLUTION=(\d+)x(\d+)", line)
            if res and i + 1 < len(lines) and lines[i + 1].strip() and not lines[i + 1].startswith("#"):
                variants.append((int(res.group(1)), urljoin(master_url, lines[i + 1].strip())))
    if not variants:
        return master_url
    variants.sort()
    for width, url in variants:
        if width >= want_width:
            return url
    return variants[-1][1]


# ───────────────────────── GIF + upload ─────────────────────────
GIF_PROFILES = (  # (width, fps, seconds, colours): tried in order until the file is small enough
    (420, 12, 8, 128),
    (360, 10, 7, 96),
    (300, 10, 6, 64),
)


def video_to_gif(ffmpeg, source, out_path):
    """Returns True when out_path holds a GIF under MAX_GIF_BYTES."""
    for width, fps, secs, colors in GIF_PROFILES:
        vf = (f"fps={fps},scale={width}:-1:flags=lanczos,split[a][b];"
              f"[a]palettegen=max_colors={colors}:stats_mode=diff[p];"
              f"[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle")
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", source, "-t", str(secs),
               "-an", "-vf", vf, "-loop", "0", out_path]
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
        try:
            subprocess.run(cmd, check=True, capture_output=True, timeout=150, **kwargs)
        except Exception:
            return False
        if os.path.exists(out_path) and os.path.getsize(out_path) <= MAX_GIF_BYTES:
            return True
    return False


def upload_gif(http, path, keys=None, log=None):
    return upload_file(http, path, "image/gif", keys, log)


def upload_imgbb(http, path, mime, key, log=None):
    """Upload through ImgBB's API (free account + API key). Returns a direct i.ibb.co link or None."""
    if not key:
        return None
    try:
        with open(path, "rb") as f:
            r = http.post(IMGBB, params={"key": key},
                          files={"image": (os.path.basename(path), f, mime)}, timeout=60)
        try:
            body = r.json()
        except ValueError:
            body = {}
        url = (body.get("data") or {}).get("url")
        if r.status_code == 200 and isinstance(url, str) and url.startswith("https://"):
            return url
        if log:
            err = body.get("error")
            msg = err.get("message") if isinstance(err, dict) else None
            log(f"ImgBB upload failed (HTTP {r.status_code}{': ' + msg if isinstance(msg, str) else ''}); "
                "trying another host.")
    except Exception as e:
        if log:
            log(f"ImgBB upload failed ({type(e).__name__}); trying another host.")
    return None


def upload_imgur(http, path, mime, client_id, log=None):
    """Anonymous upload through Imgur's official API. Returns a direct i.imgur.com link or None."""
    if not client_id:
        return None
    try:
        with open(path, "rb") as f:
            r = http.post(IMGUR, headers={"Authorization": f"Client-ID {client_id}"},
                          data={"type": "file"},
                          files={"image": (os.path.basename(path), f, mime)}, timeout=60)
        try:
            body = r.json()
        except ValueError:
            body = {}
        link = (body.get("data") or {}).get("link")
        if (r.status_code == 200 and isinstance(link, str) and link.startswith("https://")
                and link.lower().split("?")[0].endswith((".gif", ".jpg", ".jpeg", ".png", ".webp"))):
            return link
        if log:
            err = (body.get("data") or {}).get("error")
            log(f"Imgur upload failed (HTTP {r.status_code}{': ' + str(err) if isinstance(err, str) else ''}); "
                "trying another host.")
    except Exception as e:
        if log:
            log(f"Imgur upload failed ({type(e).__name__}); trying another host.")
    return None


def upload_file(http, path, mime, keys=None, log=None):
    """Returns (url, expires_timestamp). expires is 0 for permanent hosting.
    `keys` = {"imgur": client_id, "imgbb": api_key}; a host without a key is skipped.
    Order: Imgur, ImgBB, catbox.moe, then a temporary host."""
    keys = keys or {}
    name = os.path.basename(path)
    url = (upload_imgur(http, path, mime, keys.get("imgur"), log)
           or upload_imgbb(http, path, mime, keys.get("imgbb"), log))
    if url:
        return url, 0
    try:
        with open(path, "rb") as f:
            r = http.post(CATBOX, data={"reqtype": "fileupload"},
                          files={"fileToUpload": (name, f, mime)}, timeout=120)
        url = r.text.strip()
        if r.status_code == 200 and url.startswith("https://"):
            return url, 0
    except Exception:
        pass
    try:  # temporary host as a last fallback (kept 72 hours)
        with open(path, "rb") as f:
            r = http.post(LITTERBOX, data={"reqtype": "fileupload", "time": "72h"},
                          files={"fileToUpload": (name, f, mime)}, timeout=120)
        url = r.text.strip()
        if r.status_code == 200 and url.startswith("https://"):
            return url, time.time() + 70 * 3600
    except Exception:
        pass
    return None, 0


# ───────────────────────── orchestration ─────────────────────────
class AnimatedArt:
    def __init__(self, http, cache_path, log, keys=None):
        self.http, self.cache_path, self.log = http, cache_path, log
        self.keys = keys or (lambda: {})  # callable, so Settings changes apply live
        self._lock = threading.Lock()
        self._cache = {}
        try:
            with open(cache_path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self._cache = data
        except (OSError, ValueError):
            pass

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
            with open(self.cache_path, "w", encoding="utf-8") as f:
                json.dump(self._cache, f)
        except OSError:
            pass

    def _cached(self, key):
        """Returns (hit, url). hit=True means we already know the answer (url may be None)."""
        e = self._cache.get(key)
        if not e:
            return False, None
        now = time.time()
        if e.get("url"):
            if not e.get("expires") or e["expires"] > now:
                return True, e["url"]
            return False, None
        return (now < e.get("retry_after", 0)), None

    def get(self, album_id, storefront="us"):
        """GIF URL for an Apple Music album id, or None. Slow on first call (seconds)."""
        key = str(album_id)
        with self._lock:
            hit, url = self._cached(key)
            if hit:
                return url
            url = self._build(key, storefront)
            if url:
                self._cache[key] = {"url": url[0], "expires": url[1]}
                url = url[0]
            else:
                self._cache[key] = {"url": None, "retry_after": time.time() + NEGATIVE_TTL}
            self._save()
            return url

    def _build(self, album_id, storefront):
        try:
            r = self.http.get(f"https://music.apple.com/{storefront}/album/{album_id}", timeout=10,
                              headers={"Accept-Language": "en-US,en;q=0.9"})
            if r.status_code != 200:
                return None
            video = motion_video_url(r.text)
        except Exception:
            return None
        if not video:
            return None

        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            self.log("Animated artwork found but ffmpeg is missing (pip install imageio-ffmpeg).")
            return None
        self.log("Animated artwork found, converting…")
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, f"{album_id}.gif")
            if not video_to_gif(ffmpeg, pick_variant(self.http, video), out):
                self.log("Could not convert the animated artwork.")
                return None
            url, expires = upload_gif(self.http, out, self.keys(), self.log)
        if not url:
            self.log("Could not upload the animated artwork.")
            return None
        return url, expires
