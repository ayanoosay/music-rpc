# Music RPC

<img width="250" height="340" alt="Screenshot 2026-12-21 at 01 20 46" src="https://github.com/user-attachments/assets/1738ad15-7e77-4260-acbd-c1b4f64a5165" />

A small **macOS and Windows** app (Dock / menu bar or system tray, with a glass window) that shows what you're listening to in Apple Music as a **"Listening to"** status on Discord, with album art (animated when Apple has motion artwork), a progress bar and live synced lyrics. It can also show songs playing on your phone through an iOS Shortcut.

**Download, open, play music. No setup required.**

## Download

Grab the latest build from [Releases](../../releases).

| Your computer | File |
|---|---|
| Mac with Apple Silicon (M1, M2, M3, M4) | `MusicRPC-macOS-AppleSilicon.zip` |
| Mac with an Intel processor | `MusicRPC-macOS-Intel.zip` |
| Windows 10 / 11 | `MusicRPC-Windows.zip` |

Not sure which Mac you have? Click the  menu → **About This Mac**. It says either "Chip: Apple M…" or "Processor: Intel…".

## Getting started

1. Open **Music RPC** and play something in Apple Music.
2. That's it. Your Discord status shows **"Listening to Apple Music"** automatically.

On macOS you'll be asked whether Music RPC may control Music, so click **OK**. If you missed it, enable it in **System Settings → Privacy & Security → Automation**.

Make sure Discord → Settings → **Activity Privacy** → "Share my activity" is on and you're not set to Invisible.

## First launch: allow the app

The app isn't signed with a paid Apple or Microsoft certificate, so your system will warn you the first time. It's safe to open, and all the source code is in this repo.

### macOS

1. Unzip and drag **Music RPC.app** into **Applications**.
2. Double-click it. macOS says it can't be opened. Click **Done**.
3. Open **System Settings → Privacy & Security**, scroll to the Security section and click **Open Anyway** next to Music RPC. Confirm with your password or Touch ID.
   (On older macOS you can instead right-click the app → **Open** → **Open**.)
4. If macOS says the app is **"damaged"**, run this in Terminal:

```bash
xattr -cr "/Applications/Music RPC.app"
```

If macOS says the app **"isn't compatible with this Mac"**, you downloaded the wrong version. Use the Intel build on Intel Macs and the Apple Silicon build on M-series Macs.

### Windows

Unzip and run `MusicRPC.exe`. If SmartScreen shows "Windows protected your PC", click **More info → Run anyway**.

On Windows the app reads what's playing from the Windows media controls, so it works with the **Apple Music app** and **iTunes**. Turn on *Accept any media player* in Settings to use it with other players too. The glass look uses Acrylic on Windows 11 22H2 or newer; older versions get a solid window.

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

## Custom artwork

You can replace the cover for any album or song with your own image or GIF:

1. Upload your image or GIF to Imgur through <https://uploadimgur.com/>.
2. Copy the **direct link** to the file. It should look like `https://i.imgur.com/xxxxxxx.gif` and end in `.gif`, `.png` or `.jpg`, not an `imgur.com/gallery/...` page link.
3. In Music RPC, open the **Artwork** tab and click **Add**.
4. In **Album or song**, type the title exactly as it appears in your player. In **Image URL**, paste the link.
5. Click **Save & apply**.

Your custom artwork always takes priority over the automatic cover and the animated Apple Music artwork.

## Optional: use your own Discord application

Music RPC ships with a default Discord application, so you don't need this. Do it only if you want a custom name in the status ("Listening to ___") or your own fallback image:

1. Create an application at <https://discord.com/developers/applications>. Its **name** is what shows in the status.
2. Under **Rich Presence → Art Assets**, upload an image with the key `apple_music`. It's used when no cover is found.
3. Open Music RPC → **Settings** and paste the application's **ID**.

## Phone support

Open the **Phone** tab, copy the URL, and use it in an iOS Shortcut with **Get Contents of URL**. Fill in song, artist, album and duration. Your phone must be on the same Wi-Fi. The URL includes a secret token, so don't share it.

## Run from source

Needs Python 3.10+.

**macOS:**

```bash
pip install -r requirements.txt -r requirements-glass.txt
python3 app.py
```

**Windows:**

```bash
pip install -r requirements.txt
python app.py
```

## Build it yourself

- **macOS:** run `./build.sh` to create `dist/Music RPC.app`.
- **Windows:** run `build.bat` to create `dist\MusicRPC.exe`.

## Where things are stored

Settings, including any API keys, are saved to `~/Library/Application Support/MusicRPC/config.json` (macOS) or `%APPDATA%\MusicRPC\config.json` (Windows). On macOS the file has owner-only permissions. Nothing sensitive is in this repo.

## Releasing

Push a tag like `v1.1.0` and GitHub Actions builds the macOS (Apple Silicon and Intel) and Windows apps and attaches them to a release.

## Credits

Made with love <3 by **ayanoosay**.

Window refresh, animated artwork and the Windows port were built together with Claude. Synced lyrics from [LRCLIB](https://lrclib.net). Artwork from iTunes, Deezer, Last.fm, Spotify and MusicBrainz.

## License

MIT
