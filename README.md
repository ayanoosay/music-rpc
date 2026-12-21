# Music RPC

<img width="250" height="340" alt="Screenshot 2026-12-21 at 01 20 46" src="https://github.com/user-attachments/assets/1738ad15-7e77-4260-acbd-c1b4f64a5165" />

Lightweight **macOS and Windows** Discord Rich Presence client for **Apple Music**. Runs in the Dock / menu bar (macOS) or system tray (Windows) with a translucent glass window, showing a **"Listening to"** status with album art (including motion artwork converted to GIF), a progress bar, and live synced lyrics. Also supports iPhone playback over local Wi-Fi via an iOS Shortcut.

**Download, open, play in Apple Music — no setup required.**

## Download

Get the latest build from [Releases](../../releases).

| Platform | File |
|---|---|
| macOS (Apple Silicon — M1–M4+) | `MusicRPC-macOS-AppleSilicon.zip` |
| macOS (Intel) | `MusicRPC-macOS-Intel.zip` |
| Windows 10 / 11 | `MusicRPC-Windows.zip` |

Not sure which Mac you have? Click the  menu → **About This Mac** and check for **Chip: Apple M…** or **Processor: Intel…**.

## Quick start

1. Open **Music RPC** and play a track in **Apple Music**.
2. Your Discord status updates to **"Listening to Apple Music"** automatically.

- **macOS permission:** Click **OK** when prompted to control Music. If skipped, enable it in **System Settings → Privacy & Security → Automation**.
- **Discord setting:** Ensure **Settings → Activity Privacy → Share my activity** is enabled and your status is not set to Invisible.

## First launch: bypassing OS warnings

Builds are not signed with a paid Apple or Microsoft certificate, so your OS will block the first launch.

### macOS

1. Unzip and move **Music RPC.app** into **Applications**.
2. Double-click it, dismiss the warning with **Done**, then open **System Settings → Privacy & Security** and click **Open Anyway** (confirm with password or Touch ID). On older macOS releases, right-click → **Open** → **Open**.
3. If macOS reports the app as **damaged**, clear quarantine attributes in Terminal:

```bash
xattr -cr "/Applications/Music RPC.app"
```

If it says isn't compatible with this Mac, switch between the Apple Silicon and Intel builds.
Windows
Unzip and run MusicRPC.exe. On SmartScreen, select More info → Run anyway.
Uses Windows media controls (works with the Apple Music app and iTunes; toggle Accept any media player in Settings if you also want non-Apple sources). Acrylic glass requires Windows 11 22H2 or newer; older builds fall back to a solid window.
Features
 * Shell integration: Dock / menu bar on macOS, system tray on Windows, with pause/resume, settings, and live logs
 * Adaptive appearance: Live system accent colour and light/dark syncing; Liquid Glass on macOS 26, vibrancy on older macOS, Acrylic on Windows 11 (adjustable via Window tint), plus a neutral graphite icon
 * Artwork pipeline: Automatic lookup scored across iTunes → Deezer → Last.fm → Spotify → MusicBrainz (Last.fm and Spotify keys are optional)
 * Motion artwork: Converts Apple Music motion covers to looping GIFs for Discord
 * Custom overrides: Per-album or per-track static/GIF artwork in the Artwork tab
 * Lyrics: Live synced lyrics via LRCLIB
 * Resilience: Automatic Discord reconnection and stale socket cleanup
 * Lifecycle options: Launch at login (packaged builds) and macOS Menu bar only mode (hides the Dock icon)
### How animated artwork works
Apple's public API does not expose motion artwork, so Music RPC:
 * Reads motion art from the album's music.apple.com page.
 * Uses the bundled ffmpeg to render a short looping GIF.
 * Uploads the GIF to catbox.moe for a public Discord image URL.
Results are cached per album in animated_cache.json so conversion only runs once. The static cover displays immediately and swaps in once ready. Custom artwork takes precedence, and the feature can be disabled in Settings. Because it depends on Apple's web layout, changes on Apple's side can cause it to fall back to static covers.
### Custom artwork
Override any Apple Music album or track cover:
 * Upload your image or GIF via uploadimgur.com.
 * Copy the direct file URL (e.g. https://i.imgur.com/xxxxxxx.gif ending in .gif, .png, or .jpg, not a gallery page).
 * Open Artwork → Add, enter the exact album or track title, paste the URL, and click Save & apply.
#### Custom artwork always overrides both lookup results and animated Apple Music covers.
Optional: custom Discord application
A default Discord application is bundled. Only configure your own if you want a custom "Listening to ___" label or fallback asset:
 * Create an app at discord.com/developers/applications (its name becomes the status label).
 * Under Rich Presence → Art Assets, upload a fallback image named apple_music.
 * Paste the Application ID into Settings inside Music RPC.
### iPhone playback (same Wi-Fi)
Open the Phone tab, copy the endpoint URL (contains a secret token — do not share it), and configure an iOS Shortcut with Get Contents of URL sending track, artist, album, and duration.
Development
Requires Python 3.10+.
# macOS
pip install -r requirements.txt -r requirements-glass.txt
python3 app.py

# Windows
pip install -r requirements.txt
python app.py

## Build from source
 * macOS: ./build.sh → dist/Music RPC.app
 * Windows: build.bat → dist\MusicRPC.exe
Storage & releases
 * Config & keys: ~/Library/Application Support/MusicRPC/config.json (macOS, owner-only permissions) or %APPDATA%\MusicRPC\config.json (Windows). No secrets are stored in the repository.
 * Releases: Pushing a v* tag (e.g. v1.1.0) triggers GitHub Actions to build and attach the Apple Silicon, Intel, and Windows packages.
   
## Credits
Built with ♥ by ayanoosay (window refresh, motion artwork, and the Windows port developed with Claude). Lyrics via LRCLIB; artwork via iTunes, Deezer, Last.fm, Spotify, and MusicBrainz.

## License
MIT

