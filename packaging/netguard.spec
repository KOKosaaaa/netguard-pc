# PyInstaller spec for NetGuard Desktop.
#
# Build:
#   .venv\Scripts\pyinstaller packaging\netguard.spec --clean --noconfirm
#
# Output:
#   dist\NetGuardDesktop\NetGuardDesktop.exe (+ runtime files)
#
# We use --onedir not --onefile because:
#   - sing-box.exe needs to live as a separate file on disk (we exec it)
#   - onefile extracts everything to %TEMP% on each launch which is slow and
#     interferes with admin elevation for the TUN inbound
#   - Antivirus flags onefile builds far more often than onedir

# ruff: noqa
import sys
from pathlib import Path

PROJECT = Path(SPEC).resolve().parent.parent  # type: ignore[name-defined]
SRC = PROJECT / "src"

block_cipher = None

a = Analysis(
    [str(PROJECT / "packaging" / "launcher.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=[
        (str(PROJECT / "bin" / "sing-box.exe"), "bin"),
        (str(PROJECT / "assets" / "icons" / "icon.png"), "assets/icons"),
        (str(PROJECT / "assets" / "icons" / "icon-96.png"), "assets/icons"),
        (str(PROJECT / "assets" / "fonts" / "Inter-Variable.ttf"), "assets/fonts"),
    ],
    hiddenimports=[
        "qasync",
        "win32crypt",
        "win32api",
        "winreg",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "numpy",
        "PIL",
        "PySide6.QtNetworkAuth",
        "PySide6.Qt3D",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.QtPositioning",
        "PySide6.QtQuick3D",
        "PySide6.QtRemoteObjects",
        "PySide6.QtSensors",
        "PySide6.QtSerialPort",
        "PySide6.QtSql",
        "PySide6.QtTest",
        "PySide6.QtWebChannel",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineQuick",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebSockets",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="NetGuardDesktop",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX trips antivirus heuristics far too often.
    console=False,  # no console window for the GUI
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(PROJECT / "assets" / "icons" / "icon.ico"),
    # Embed a UAC admin manifest so launching the .exe immediately prompts
    # for elevation. sing-box requires admin to create the WinTun adapter
    # for the TUN inbound; without admin the connect would silently fail and
    # all traffic would bypass the proxy (which is exactly what users
    # previously reported).
    uac_admin=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="NetGuardDesktop",
)
# Build dev copy with: pyinstaller netguard.spec --clean --noconfirm --distpath dist-dev
# Stable production build lives in dist-stable/ - never overwrite it while a user
# is actively connected through the running .exe.
