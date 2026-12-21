"""Windows: read what's playing from the System Media Transport Controls.

This is the same source the volume flyout / lock screen uses, and both the
Apple Music app and iTunes for Windows publish to it. Needs the `winrt-*`
packages (see requirements.txt)."""
import asyncio
import time
from datetime import datetime, timezone

APPLE_HINTS = ("applemusic", "apple music", "itunes")


async def _read(any_player):
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
    )

    manager = await Manager.request_async()
    for session in manager.get_sessions():
        app_id = (session.source_app_user_model_id or "").lower()
        if not any_player and not any(h in app_id for h in APPLE_HINTS):
            continue
        if session.get_playback_info().playback_status != Status.PLAYING:
            continue

        props = await session.try_get_media_properties_async()
        title = (props.title or "").strip()
        artist = (props.artist or "").strip()
        album = (props.album_title or "").strip()
        if not title:
            continue
        # iTunes publishes "Artist — Album" in the artist field
        if not album and " — " in artist:
            artist, album = (x.strip() for x in artist.split(" — ", 1))

        tl = session.get_timeline_properties()
        dur = max(0.0, (tl.end_time - tl.start_time).total_seconds())
        pos = tl.position.total_seconds()
        try:  # the position is a snapshot; add the time since it was taken
            pos += (datetime.now(timezone.utc) - tl.last_updated_time).total_seconds()
        except Exception:
            pass
        pos = max(0.0, min(pos, dur) if dur else pos)

        start = int(time.time() - pos)
        return {"source": "local", "title": title, "artist": artist, "album": album,
                "pos": pos, "dur": dur, "start": start,
                "end": int(start + dur) if dur > 0 else None}
    return None


def poll(any_player=False):
    """Returns a track dict (same shape as the macOS poller) or None. Never raises."""
    try:
        return asyncio.run(_read(any_player))
    except Exception:
        return None
