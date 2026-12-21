# Music RPC

<img width="250" height="340" alt="Screenshot 2026-12-21 at 01 20 46" src="https://github.com/user-attachments/assets/1738ad15-7e77-4260-acbd-c1b4f64a5165" />

A small **macOS and Windows** app (Dock / menu bar or system tray, with a glass window) that shows what you're listening to in Apple Music as a **"Listening to"** status on Discord, with album art (animated when Apple has motion artwork), a progress bar and live synced lyrics. It can also show songs playing on your phone through an iOS Shortcut.

## Install

### macOS

**Download:** grab `MusicRPC-macOS.zip` from [Releases](../../releases), unzip it and drag **Music RPC.app** to Applications.

The app isn't signed with an Apple developer certificate, so macOS will block the first launch. Right-click the app → **Open** → **Open**. If macOS says it's damaged, run:

```bash
xattr -cr "/Applications/Music RPC.app"
```

**Or run from source** (Python 3.10+):

```bash
pip install -r requirements.txt -r requirements-glass.txt
python3 app.py
```

**Or build the app yourself:** `./build.sh` creates `dist/Music RPC.app`.

### Windows

**Download:** grab `MusicRPC-Windows.zip` from [Releases](../../releases) and run `MusicRPC.exe`. SmartScreen may warn because the app isn't signed: **More info → Run anyway**.

**Or run from source** (Python 3.10+): `pip install -r requirements.txt` then `python app.py`.
**Or build it yourself:** run `build.bat` to create `dist\MusicRPC.exe`.

On Windows the app reads what's playing from the Windows media controls, so it works with the **Apple Music app** and **iTunes**. Turn on *Accept any media player* in Settings to use it with other players too. The glass look uses Acrylic on Windows 11 22H2 or newer; older versions get a solid window.

## First-time setup

1. Go to <https://discord.com/developers/applications> and create an application. Its **name** is what shows as "Listening to ___".
2. Under **Rich Presence → Art Assets**, upload an image with the key `apple_music`. It's used when no cover is found.
3. Open Music RPC → **Settings** and paste the application's **ID**.
4. Play something in Apple Music. On macOS, you're asked whether Music RPC may control Music, so click **OK**. If you missed it, enable it in System Settings → Privacy & Security → Automation.

Make sure Discord → Settings → **Activity Privacy** → "Share my activity" is on and you're not set to Invisible.

## Features

- Dock / menu bar (macOS) or system tray (Windows) app with pause/resume, a settings window and a live log
- Follows your system **accent colour** and light/dark mode live
- Translucent window: Liquid Glass on macOS 26, vibrancy on older macOS, Acrylic on Windows 11. The **Window tint** slider in Settings controls how see-through it is
- Neutral graphite app icon that suits gray or tinted icon styles
- **Animated artwork:** if the album has Apple Music motion artwork, it's converted to a GIF and shown on Discord (see below)
- Artwork lookup: iTunes → Deezer → Last.fm → Spotify → MusicBrainz, scored so it picks the right album
- Custom artwork (GIFs too) for specific albums or songs, editable in the **Artwork** tab
- Synced lyrics from [LRCLIB](https://lrclib.net)
- Reconnects to Discord automatically and clears stale sockets
- Optional launch at login (packaged app only)
- Optional "Menu bar only" mode that hides the Dock icon (macOS, Settings tab)
- A Credits tab

Last.fm and Spotify keys are optional because the other sources need no key.

## Animated artwork

Apple doesn't offer motion artwork through its public API, so Music RPC reads it from the album's page on music.apple.com, lets the bundled ffmpeg turn a few seconds of it into a small looping GIF, and uploads that GIF to [catbox.moe](https://catbox.moe) because Discord needs a public image link. Results are remembered per album (`animated_cache.json`), so it happens once. The normal cover shows right away and swaps to the GIF when it's ready. Your own custom artwork always wins, and you can switch the feature off in Settings. Since it relies on Apple's website layout, it may stop working if Apple changes it; the app then simply keeps the normal cover.

## Phone support

Open the **Phone** tab, copy the URL, and use it in an iOS Shortcut with **Get Contents of URL**. Fill in song, artist, album and duration. Your phone must be on the same Wi-Fi. The URL includes a secret token, so don't share it.

## Where things are stored

Settings, including any API keys, are saved to `~/Library/Application Support/MusicRPC/config.json` (macOS) or `%APPDATA%\MusicRPC\config.json` (Windows). On macOS the file has owner-only permissions. Nothing sensitive is in this repo.

## Releasing

Push a tag like `v1.1.0` and GitHub Actions builds the macOS and Windows apps and attaches them to a release.

## License

MIT

---

Made with love <3 by **ayanoosay**.
