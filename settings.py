"""Persistent settings. Stored in the OS config folder:
macOS ~/Library/Application Support/MusicRPC, Windows %APPDATA%\\MusicRPC."""
import json
import os
import secrets
from pathlib import Path

from defaults import DEFAULT_CUSTOM_ARTWORK
from system import config_dir

APP_DIR = config_dir()
CONFIG_PATH = APP_DIR / "config.json"

DEFAULTS = {
    # Public application ID of the Discord app that shows up as "Listening to <name>"
    "discord_id": "1491537006898188408",
    "fallback_image": "apple_music",   # art asset key uploaded to that Discord app
    "lastfm_key": "",                  # optional
    "spotify_client_id": "",           # optional
    "spotify_client_secret": "",       # optional
    "show_lyrics": True,
    "webhook_enabled": True,
    "webhook_port": 5001,
    "webhook_token": "",
    "launch_at_login": False,
    "menu_bar_only": False,        # macOS: hide the Dock icon, keep the menu bar icon
    "animated_artwork": True,      # look for Apple Music motion artwork and show it as a GIF
    # Imgur "Client ID" for anonymous uploads of GIFs / covers (https://api.imgur.com/oauth2/addclient).
    # Paste yours between the quotes to ship it as the default; users can override it in Settings.
    "imgur_client_id": "",
    # ImgBB API key (free account, https://api.imgbb.com/). Same idea: ship a default or let users set their own.
    "imgbb_api_key": "be18cb92e41ac4d86d2ff4af11695200",
    "player_art_fallback": True,   # no cover found online (new release)? use the one from the player
    "win_any_player": False,       # Windows: accept any media player, not just Apple Music/iTunes
    "bg_opacity": 78,              # window tint strength in percent (40-100)
    "custom_artwork": {},
}


class Config:
    def __init__(self, path=CONFIG_PATH):
        self.path = Path(path)
        self.data = dict(DEFAULTS)
        self.load()

    def load(self):
        first_run = False
        try:
            saved = json.loads(self.path.read_text())
            if not isinstance(saved, dict):
                raise ValueError
            self.data.update(saved)
        except (OSError, ValueError):
            first_run = True
            self.data["custom_artwork"] = dict(DEFAULT_CUSTOM_ARTWORK)
        if not self.data.get("webhook_token"):
            self.data["webhook_token"] = secrets.token_urlsafe(8)
            first_run = True
        if first_run:
            self.save()

    def get(self, key):
        return self.data.get(key, DEFAULTS.get(key))

    def update(self, **kwargs):
        self.data.update(kwargs)

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False))
        try:
            os.chmod(tmp, 0o600)  # holds API secrets (no-op on Windows)
        except OSError:
            pass
        tmp.replace(self.path)
