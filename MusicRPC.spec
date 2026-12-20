# PyInstaller spec for macOS (.app bundle) and Windows (single .exe).
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

IS_WIN = sys.platform == 'win32'
IS_MAC = sys.platform == 'darwin'

datas = []
hiddenimports = []
try:
    datas += collect_data_files('imageio_ffmpeg')   # bundled ffmpeg for animated artwork
except Exception:
    pass
if IS_MAC:
    hiddenimports += ['objc', 'AppKit', 'Foundation']
if IS_WIN:
    hiddenimports += collect_submodules('winrt')    # Windows media-session access

a = Analysis(['app.py'], pathex=[], binaries=[], datas=datas, hiddenimports=hiddenimports)
pyz = PYZ(a.pure)

if IS_WIN:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='MusicRPC', console=False,
              icon='icon.ico' if os.path.exists('icon.ico') else None)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='MusicRPC', console=False)
    coll = COLLECT(exe, a.binaries, a.datas, name='MusicRPC')
    app = BUNDLE(
        coll,
        name='Music RPC.app',
        icon='icon.icns' if os.path.exists('icon.icns') else None,
        bundle_identifier='com.musicrpc.app',
        info_plist={
            'CFBundleName': 'Music RPC',
            'CFBundleDisplayName': 'Music RPC',
            'CFBundleShortVersionString': '1.1.0',
            'NSHighResolutionCapable': True,
            # Text shown in the macOS "control Music?" permission prompt
            'NSAppleEventsUsageDescription':
                'Music RPC reads the current track from the Music app to show it on Discord.',
        },
    )
