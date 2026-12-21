"""Music RPC engine: reads Apple Music (or a phone webhook), finds artwork + lyrics,
and publishes a Discord "Listening to" presence. No UI code in here."""
import base64
import bisect
import glob
import logging
import os
import random
import re
import subprocess
import sys
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher

import requests
from flask import Flask, request
from pypresence import Presence
from pypresence.types import ActivityType
import pypresence.exceptions as pexc
from werkzeug.serving import make_server

import playerart
from animated import AnimatedArt
from settings import APP_DIR, DEFAULTS

logging.getLogger("werkzeug").setLevel(logging.ERROR)

POLL_INTERVAL = 3
MIN_UPDATE_INTERVAL = 5
HEARTBEAT_INTERVAL = 15
PHONE_NO_DURATION_TTL = 300
LASTFM_PLACEHOLDER = "2a96cbd8b46e442fc41c2b86b821562f"

HTTP = requests.Session()
HTTP.headers["User-Agent"] = "MusicRPC/1.0 (personal use)"


# ───────────────────────── text helpers ─────────────────────────
def http_json(url, timeout=4, **kwargs):
    try:
        r = HTTP.get(url, timeout=timeout, **kwargs)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None


def fix_quotes(s):
    return s.replace("’", "'").replace("`", "'").replace("‘", "'")


def strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def norm(s):
    s = strip_accents(fix_quotes(s or "")).lower()
    s = re.sub(r"\(.*?\)|\[.*?\]", " ", s)
    s = re.sub(r"\s-\s(single|ep|remaster.*|deluxe.*|\d{4}.*)$", " ", s)
    s = re.sub(r"[^a-z0-9$ ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def sim(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    return 1.0 if a == b else SequenceMatcher(None, a, b).ratio()


def primary_artist(artist):
    return re.split(r"\s*(?:,|&|;| feat\.?| ft\.?| featuring | x )\s*", artist or "", flags=re.I)[0]


def clean_title(track):
    return re.sub(r" - Single| - EP| \(feat\..*?\)| \(with .*?\)| \[.*?\]", "", track, flags=re.I).strip()


def score_candidate(artist, track, album, c_artist, c_track, c_album):
    a = max(sim(artist, c_artist), sim(primary_artist(artist), primary_artist(c_artist)))
    t = sim(clean_title(track), clean_title(c_track))
    if album:
        return 0.40 * a + 0.35 * t + 0.25 * sim(album, c_album)
    return (0.40 * a + 0.35 * t) / 0.75


def pad(s):
    s = (s or "")[:128]
    return s + "\u200b" * max(0, 2 - len(s))


def parse_duration(raw):
    d = str(raw).strip().lower()
    try:
        if ":" in d:
            total = 0.0
            for p in d.split(":"):
                total = total * 60 + float(p)
            return total
        h = re.search(r"(\d+)\s*h", d)
        m = re.search(r"(\d+)\s*min", d)
        s = re.search(r"(\d+)\s*sec", d)
        if h or m or s:
            return (int(h.group(1)) * 3600 if h else 0) + (int(m.group(1)) * 60 if m else 0) + (int(s.group(1)) if s else 0)
        return float(d)
    except Exception:
        return 0.0


# ───────────────────────── artwork ─────────────────────────
def custom_artwork(cfg, song, album):
    entries = [(norm(k), fix_quotes(k).lower().strip(), v)
               for k, v in (cfg.get("custom_artwork") or {}).items()]
    album_n, song_n = norm(album), norm(song)
    album_raw, song_raw = fix_quotes(album).lower().strip(), fix_quotes(song).lower().strip()

    for target_n, target_raw in ((album_n, album_raw), (song_n, song_raw)):
        for key_n, key_raw, link in entries:
            if target_raw and key_raw == target_raw:
                return link
            if target_n and key_n and key_n == target_n:
                return link
    for key_n, _raw, link in entries:
        if len(key_n) >= 4 and album_n and re.search(rf"\b{re.escape(key_n)}\b", album_n):
            return link
    return None


def art_itunes(cfg, artist, track, album):
    data = http_json("https://itunes.apple.com/search", params={
        "term": f"{primary_artist(artist)} {clean_title(track)}", "entity": "song", "limit": 15})
    best, best_score = None, 0.0
    for r in (data or {}).get("results", []):
        sc = score_candidate(artist, track, album, r.get("artistName", ""),
                             r.get("trackName", ""), r.get("collectionName", ""))
        if sc > best_score and r.get("artworkUrl100"):
            best, best_score = r["artworkUrl100"], sc
    return re.sub(r"/\d+x\d+bb", "/600x600bb", best) if best and best_score >= 0.7 else None


def art_deezer(cfg, artist, track, album):
    q = f'artist:"{primary_artist(artist)}" track:"{clean_title(track)}"'
    data = http_json("https://api.deezer.com/search", params={"q": q, "limit": 15})
    best, best_score = None, 0.0
    for r in (data or {}).get("data", []):
        alb = r.get("album", {})
        sc = score_candidate(artist, track, album, r.get("artist", {}).get("name", ""),
                             r.get("title", ""), alb.get("title", ""))
        img = alb.get("cover_xl") or alb.get("cover_big")
        if sc > best_score and img:
            best, best_score = img, sc
    return best if best and best_score >= 0.7 else None


def _lastfm_img(images):
    for img in reversed(images or []):
        url = img.get("#text", "")
        if url and LASTFM_PLACEHOLDER not in url:
            return url.replace("http://", "https://")
    return None


def art_lastfm_track(cfg, artist, track, album):
    key = cfg.get("lastfm_key")
    if not key:
        return None
    for t in dict.fromkeys([track, clean_title(track)]):
        data = http_json("https://ws.audioscrobbler.com/2.0/", timeout=3, params={
            "method": "track.getInfo", "api_key": key, "artist": artist,
            "track": t, "format": "json", "autocorrect": 1})
        alb = (data or {}).get("track", {}).get("album", {})
        if album and alb.get("title") and sim(album, alb["title"]) < 0.6:
            continue
        img = _lastfm_img(alb.get("image"))
        if img:
            return img
    return None


def art_lastfm_album(cfg, artist, track, album):
    key = cfg.get("lastfm_key")
    if not key or not album:
        return None
    data = http_json("https://ws.audioscrobbler.com/2.0/", timeout=3, params={
        "method": "album.getInfo", "api_key": key, "artist": primary_artist(artist),
        "album": album, "format": "json", "autocorrect": 1})
    alb = (data or {}).get("album", {})
    if alb.get("artist", "").lower() == "various artists":
        return None
    return _lastfm_img(alb.get("image"))


class SpotifyAuth:
    token, expires = None, 0

    @classmethod
    def get(cls, cfg):
        cid, secret = cfg.get("spotify_client_id"), cfg.get("spotify_client_secret")
        if not (cid and secret):
            return None
        if cls.token and time.time() < cls.expires:
            return cls.token
        try:
            b64 = base64.b64encode(f"{cid}:{secret}".encode()).decode()
            r = HTTP.post("https://accounts.spotify.com/api/token",
                          headers={"Authorization": f"Basic {b64}"},
                          data={"grant_type": "client_credentials"}, timeout=5).json()
            cls.token = r.get("access_token")
            cls.expires = time.time() + int(r.get("expires_in", 3600)) - 60
            return cls.token
        except Exception:
            return None


def art_spotify(cfg, artist, track, album):
    token = SpotifyAuth.get(cfg)
    if not token:
        return None
    data = http_json("https://api.spotify.com/v1/search", timeout=5,
                     headers={"Authorization": f"Bearer {token}"},
                     params={"q": f"track:{clean_title(track)} artist:{primary_artist(artist)}",
                             "type": "track", "limit": 10})
    best, best_score = None, 0.0
    for it in (data or {}).get("tracks", {}).get("items", []):
        alb = it.get("album", {})
        sc = score_candidate(artist, track, album,
                             it["artists"][0]["name"] if it.get("artists") else "",
                             it.get("name", ""), alb.get("name", ""))
        imgs = alb.get("images", [])
        if sc > best_score and imgs:
            best, best_score = imgs[0]["url"], sc
    return best if best and best_score >= 0.7 else None


def art_musicbrainz(cfg, artist, track, album):
    if not album:
        return None
    data = http_json("https://musicbrainz.org/ws/2/release/", timeout=5, params={
        "query": f'release:"{album}" AND artist:"{primary_artist(artist)}"',
        "fmt": "json", "limit": 5})
    for rel in (data or {}).get("releases", []):
        if sim(album, rel.get("title", "")) < 0.8:
            continue
        try:
            r = HTTP.head(f"https://coverartarchive.org/release/{rel['id']}/front-500",
                          allow_redirects=True, timeout=5)
            if r.status_code == 200:
                return r.url
        except Exception:
            pass
    return None


def find_apple_album(artist, track, album):
    """(album_id, storefront) of the best matching Apple Music release, or None."""
    data = http_json("https://itunes.apple.com/search", params={
        "term": f"{primary_artist(artist)} {clean_title(track)}", "entity": "song", "limit": 15})
    best, best_score = None, 0.0
    for r in (data or {}).get("results", []):
        sc = score_candidate(artist, track, album, r.get("artistName", ""),
                             r.get("trackName", ""), r.get("collectionName", ""))
        if sc > best_score and r.get("collectionId"):
            best, best_score = r, sc
    if not best or best_score < 0.7:
        return None
    m = re.search(r"music\.apple\.com/([a-z]{2})/", best.get("collectionViewUrl", ""))
    return best["collectionId"], (m.group(1) if m else "us")


ART_SOURCES = [art_itunes, art_deezer, art_lastfm_track, art_lastfm_album, art_spotify, art_musicbrainz]


# ───────────────────────── lyrics ─────────────────────────
def parse_lrc(synced):
    out = []
    for line in synced.split("\n"):
        tags = re.findall(r"\[(\d+):(\d+(?:\.\d+)?)\]", line)
        text = re.sub(r"\[.*?\]", "", line).strip()
        if text and tags:
            for m, s in tags:
                out.append((float(m) * 60 + float(s), text))
    out.sort(key=lambda x: x[0])
    return out


def fetch_lyrics(artist, track, album, dur):
    titles = list(dict.fromkeys([track, clean_title(track)]))
    for t in titles:
        params = {"artist_name": artist, "track_name": t}
        if album:
            params["album_name"] = album
        if dur:
            params["duration"] = int(round(dur))
        data = http_json("https://lrclib.net/api/get", timeout=6, params=params)
        if isinstance(data, dict) and data.get("syncedLyrics"):
            parsed = parse_lrc(data["syncedLyrics"])
            if parsed:
                return parsed
    for t in titles:
        for params in ({"artist_name": artist, "track_name": t}, {"q": f"{artist} {t}"}):
            data = http_json("https://lrclib.net/api/search", timeout=6, params=params)
            if not isinstance(data, list):
                continue
            cands = [r for r in data if r.get("syncedLyrics")]
            if dur:
                cands = [r for r in cands if abs((r.get("duration") or 0) - dur) <= 4] or cands
            for r in cands:
                parsed = parse_lrc(r["syncedLyrics"])
                if parsed:
                    return parsed
    return []


# ───────────────────────── Apple Music ─────────────────────────
APPLESCRIPT = '''
if application "Music" is running then
    tell application "Music"
        if player state is playing then
            set t to current track
            return (name of t) & tab & (artist of t) & tab & (player position as text) & tab & (duration of t as text) & tab & (album of t)
        end if
    end tell
end if
return ""
'''


# ───────────────────────── engine ─────────────────────────
class Engine:
    """Runs in background threads. Callbacks may be called from any thread."""

    def __init__(self, cfg, on_log=None, on_state=None):
        self.cfg = cfg
        self.on_log = on_log or print
        self.on_state = on_state or (lambda s: None)

        self._thread = None
        self._stop = threading.Event()
        self._stop.set()
        self._server = None

        self.rpc = None
        self.art_cache, self.lyrics_cache, self.album_ids = {}, {}, {}
        self.player_art = {}
        self.anim = AnimatedArt(HTTP, str(APP_DIR / "animated_cache.json"), lambda m: self.log(m),
                                keys=self.host_keys)
        self.warned_automation = False
        self.phone_lock = threading.Lock()
        self.phone = {"ident": None, "song": "", "artist": "", "album": "",
                      "dur": 0.0, "start": 0.0, "expires": 0.0}
        self._reset_song()
        self._last_status = None

    def host_keys(self):
        """Image-host credentials from Settings, falling back to the ones shipped as defaults."""
        return {k: (self.cfg.get(name) or "").strip() or DEFAULTS[name]
                for k, name in (("imgur", "imgur_client_id"), ("imgbb", "imgbb_api_key"))}

    # ---- lifecycle ----
    @property
    def running(self):
        return not self._stop.is_set()

    def start(self):
        if self.running:
            return
        prev = self._thread
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(prev, self._stop), daemon=True)
        self._thread.start()

    def stop(self):
        """Non-blocking; the worker thread clears presence on its way out."""
        self._stop.set()
        self._emit("stopped")

    def restart(self):
        self.stop()
        self.start()

    def shutdown(self, timeout=4):
        self._stop.set()
        t = self._thread
        if t:
            t.join(timeout)

    def log(self, msg):
        self.on_log(msg)

    def _emit(self, status, **info):
        if status != "playing" and status == self._last_status:
            return
        self._last_status = status
        self.on_state({"status": status, **info})

    def _reset_song(self):
        self.cur_key = None
        self.img = self.static_img = self.cfg.get("fallback_image")
        self.force_push = False
        self.lyric_times, self.lyric_texts = [], []
        self.last_lyric = None
        self.last_start = 0
        self.last_update = 0.0
        self.phone_lyric, self.phone_lyric_time = "", 0.0

    def _run(self, prev, stop):
        if prev:
            prev.join()
        self._start_server()
        self._emit("connecting")
        try:
            self._loop(stop)
        finally:
            self._stop_server()
            self._close_rpc(clear=True)
            self._reset_song()
            self._emit("stopped")

    def _loop(self, stop):
        self.log("Started.")
        while not stop.is_set():
            if self.rpc is None:
                self._emit("connecting")
                if not self._connect():
                    stop.wait(10)
                    continue
                stop.wait(1.5)  # let Discord finish its handshake before the first update
            try:
                self._tick()
                stop.wait(POLL_INTERVAL)
            except Exception as e:
                self.log(f"Error ({type(e).__name__}): {e} — reconnecting")
                self._close_rpc(clear=False)
                stop.wait(5)

    # ---- Discord connection ----
    def _connect(self):
        try:
            self.rpc = Presence(self.cfg.get("discord_id"))
            self.rpc.connect()
            self.log("Connected to Discord.")
            self.cur_key = None
            return True
        except ConnectionRefusedError:
            self.rpc = None
            removed = 0
            tmp = os.environ.get("TMPDIR", "/tmp")
            for p in ([] if sys.platform == "win32" else glob.glob(os.path.join(tmp, "discord-ipc-*"))):
                try:
                    os.remove(p)
                    removed += 1
                except OSError:
                    pass
            self.log("Discord refused the connection" +
                     (f" (removed {removed} stale socket file(s))" if removed else "") +
                     ". Is Discord open? Retrying…")
        except Exception as e:
            self.rpc = None
            self.log(f"Discord not reachable ({type(e).__name__}). Is it open? Retrying…")
        return False

    def _close_rpc(self, clear):
        if self.rpc:
            try:
                if clear:
                    self.rpc.clear()
            except Exception:
                pass
            try:
                self.rpc.close()
            except Exception:
                pass
        self.rpc = None

    # ---- webhook for phone ----
    def _start_server(self):
        if not self.cfg.get("webhook_enabled"):
            return
        app = Flask(__name__)

        @app.route("/update")
        def update():
            token = self.cfg.get("webhook_token")
            if token and request.args.get("token") != token:
                return "Forbidden", 403
            song, artist = request.args.get("song", ""), request.args.get("artist", "")
            album = request.args.get("album", "")
            dur = parse_duration(request.args.get("dur", "0"))
            if not (song and artist):
                return "Missing data", 400
            now = time.time()
            ident = (song, artist, album)
            with self.phone_lock:
                if ident != self.phone["ident"] or now > self.phone["expires"]:
                    self.phone["start"] = now
                    self.phone["ident"] = ident
                self.phone.update(song=song, artist=artist, album=album, dur=dur)
                self.phone["expires"] = (self.phone["start"] + dur + 10 if dur > 0
                                         else now + PHONE_NO_DURATION_TTL)
            return "Success", 200

        port = int(self.cfg.get("webhook_port"))
        try:
            self._server = make_server("0.0.0.0", port, app, threaded=True)
        except OSError as e:
            self.log(f"Phone webhook could not start on port {port}: {e}")
            return
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        self.log(f"Phone webhook listening on port {port}.")

    def _stop_server(self):
        if self._server:
            try:
                self._server.shutdown()
            except Exception:
                pass
            self._server = None

    # ---- sources ----
    def _poll_local(self):
        if sys.platform == "win32":
            import winmedia
            return winmedia.poll(bool(self.cfg.get("win_any_player")))
        if sys.platform != "darwin":
            return None  # Linux: phone webhook only
        try:
            r = subprocess.run(["osascript", "-e", APPLESCRIPT],
                               capture_output=True, text=True, timeout=5)
        except Exception:
            return None
        if r.returncode != 0:
            if ("-1743" in r.stderr or "not authorized" in r.stderr.lower()) and not self.warned_automation:
                self.log("macOS blocked access to the Music app. Open System Settings → Privacy & "
                         "Security → Automation and allow Music RPC to control Music.")
                self.warned_automation = True
            return None
        parts = r.stdout.strip("\n").split("\t")
        if len(parts) != 5:
            return None
        title, artist, pos_s, dur_s, album = parts

        def f(x):
            try:
                return float(x.replace(",", "."))
            except ValueError:
                return 0.0

        pos, dur = f(pos_s), f(dur_s)
        start = int(time.time() - pos)
        return {"source": "local", "title": title, "artist": artist, "album": album,
                "pos": pos, "dur": dur, "start": start,
                "end": int(start + dur) if dur > 0 else None}

    def _poll_phone(self):
        with self.phone_lock:
            if not self.phone["song"] or time.time() > self.phone["expires"]:
                return None
            p = dict(self.phone)
        start = int(p["start"])
        return {"source": "phone", "title": p["song"], "artist": p["artist"], "album": p["album"],
                "pos": time.time() - p["start"], "dur": p["dur"], "start": start,
                "end": int(start + p["dur"]) if p["dur"] > 0 else None}

    # ---- artwork / lyrics ----
    def _get_art(self, artist, track, album):
        custom = custom_artwork(self.cfg, track, album)
        if custom:
            return custom
        key = (artist, track, album)
        if key in self.art_cache:
            return self.art_cache[key]
        for source in ART_SOURCES:
            try:
                url = source(self.cfg, artist, track, album)
            except Exception:
                url = None
            if url and url.startswith("http") and len(url) <= 256:
                self.art_cache[key] = url
                self.log(f"Artwork via {source.__name__.replace('art_', '')}")
                return url
        return self.cfg.get("fallback_image")

    def _get_lyrics(self, artist, track, album, dur):
        if not self.cfg.get("show_lyrics"):
            return []
        key = (artist, track, album)
        if key not in self.lyrics_cache:
            try:
                self.lyrics_cache[key] = fetch_lyrics(artist, track, album, dur)
            except Exception:
                return []
        return self.lyrics_cache[key]

    def _lyric_at(self, pos):
        if not self.lyric_times:
            return None
        i = bisect.bisect_right(self.lyric_times, pos) - 1
        return self.lyric_texts[i] if i >= 0 else None

    def _prepare(self, t):
        with ThreadPoolExecutor(max_workers=2) as ex:
            fa = ex.submit(self._get_art, t["artist"], t["title"], t["album"])
            fl = ex.submit(self._get_lyrics, t["artist"], t["title"], t["album"], t["dur"])
            self.img, lyrics = fa.result(), fl.result()
        self.static_img = self.img
        self.lyric_times = [x[0] for x in lyrics]
        self.lyric_texts = [x[1] for x in lyrics]

    def _start_animation(self, key, t):
        """Look for Apple Music motion artwork in the background; the static cover shows meanwhile."""
        if not self.cfg.get("animated_artwork") or custom_artwork(self.cfg, t["title"], t["album"]):
            return
        threading.Thread(target=self._animate, args=(key, t, self._stop), daemon=True).start()

    def _animate(self, key, t, stop):
        try:
            ident = (t["artist"], t["title"], t["album"])
            if ident not in self.album_ids:
                self.album_ids[ident] = find_apple_album(*ident)
            found = self.album_ids[ident]
            url = self.anim.get(*found) if found else None
        except Exception as e:
            self.log(f"Animated artwork lookup failed ({type(e).__name__}).")
            return
        if url and not stop.is_set() and self.cur_key == key:
            self.img = url
            self.force_push = True
            self.log("Using animated artwork.")

    def _start_player_art(self, key, t):
        """No cover found online (e.g. a brand-new release)? Use the one from the player itself.
        Runs in the background; the placeholder shows meanwhile."""
        if (t["source"] != "local" or not self.cfg.get("player_art_fallback")
                or self.static_img != self.cfg.get("fallback_image")):
            return
        threading.Thread(target=self._player_art_worker, args=(key, t, self._stop), daemon=True).start()

    def _player_art_worker(self, key, t, stop):
        ident = (primary_artist(t["artist"]).lower(), (t["album"] or t["title"]).lower())
        try:
            now = time.time()
            e = self.player_art.get(ident)
            if e and e["url"] and (not e["expires"] or e["expires"] > now):
                url = e["url"]
            elif e and not e["url"] and now < e["retry_after"]:
                return  # failed a moment ago, don't hammer the upload host
            else:
                url, expires = playerart.fetch(HTTP, t["title"], bool(self.cfg.get("win_any_player")), self.log,
                                                 self.host_keys())
                if url:
                    self.player_art[ident] = {"url": url, "expires": expires}
                else:
                    self.player_art[ident] = {"url": None, "retry_after": now + 120}
        except Exception as ex:
            self.log(f"Cover from the player failed ({type(ex).__name__}).")
            return
        if url and not stop.is_set() and self.cur_key == key:
            self.static_img = url
            if self.img == self.cfg.get("fallback_image"):  # don't override animated artwork
                self.img = url
                self.force_push = True
            self.log("No cover found online, using the one from your player.")

    # ---- presence ----
    def _push(self, t, lyric):
        state = lyric or (f"by {t['artist']} on {t['album']}" if t["album"] else f"by {t['artist']}")
        kwargs = {"activity_type": ActivityType.LISTENING, "details": pad(t["title"]),
                  "state": pad(state), "large_image": self.img,
                  "large_text": pad(t["album"] or t["title"])}
        if t["start"]:
            kwargs["start"] = t["start"]
        if t["end"]:
            kwargs["end"] = t["end"]
        try:
            self.rpc.update(**kwargs)
        except pexc.DiscordError as e:
            self.log(f"Discord rejected the update ({e}); retrying with a simpler image")
            self.img = self.static_img if self.img != self.static_img else self.cfg.get("fallback_image")
            kwargs["large_image"] = self.img
            self.rpc.update(**kwargs)

    def _clear_presence(self):
        try:
            self.rpc.clear()
        except Exception:
            pass
        self.cur_key, self.last_lyric = None, None
        self.lyric_times, self.lyric_texts = [], []

    def _tick(self):
        t = self._poll_local() or self._poll_phone()
        if t is None:
            if self.cur_key is not None:
                self._clear_presence()
                self.log("Music paused or stopped.")
            self._emit("idle")
            return

        now = time.time()
        key = (t["source"], t["title"], t["artist"], t["album"])
        changed, seeked = key != self.cur_key, False

        if changed:
            if self.cur_key and self.cur_key[0] != t["source"]:
                self._clear_presence()
                time.sleep(1)
            self.log(f"Now playing ({t['source']}): {t['title']} — {t['artist']}")
            self._prepare(t)
            self.cur_key, self.last_lyric, self.phone_lyric_time = key, None, 0
            self._start_animation(key, t)
            self._start_player_art(key, t)
        elif t["source"] == "local" and self.last_start and abs(t["start"] - self.last_start) > 2:
            seeked = True

        if t["source"] == "local":
            lyric = self._lyric_at(t["pos"])
        else:
            if self.lyric_texts and now - self.phone_lyric_time >= 5:
                self.phone_lyric, self.phone_lyric_time = random.choice(self.lyric_texts), now
            elif not self.lyric_texts:
                self.phone_lyric = ""
            lyric = self.phone_lyric

        throttled = (now - self.last_update) < MIN_UPDATE_INTERVAL
        stale = (now - self.last_update) >= HEARTBEAT_INTERVAL
        if changed or seeked or stale or self.force_push or (lyric != self.last_lyric and not throttled):
            self.force_push = False
            self._push(t, lyric)
            if changed:
                self.log("Status sent to Discord.")
            self.last_lyric, self.last_update = lyric, now
            if t["source"] == "local":
                self.last_start = t["start"]
            self._emit("playing", title=t["title"], artist=t["artist"], album=t["album"],
                       img=self.img, source=t["source"], lyric=lyric or "",
                       start=t["start"] or 0, end=t["end"] or 0)
