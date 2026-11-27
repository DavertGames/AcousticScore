# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
# PyInstaller spec: Windows ``AcoustiScore.exe`` (one-folder) and macOS ``AcoustiScore.app``.
#
#   pip install ".[gui,build]"
#   python packaging/make_icons.py
#   pyinstaller --noconfirm --clean packaging/acoustiscore_gui.spec
#
# Build on the target operating system: PyInstaller does not cross-compile.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821  (SPECPATH is injected by PyInstaller)
sys.path.insert(0, str(ROOT / "src"))
from acoustiscore._version import __version__  # noqa: E402

APP_NAME = "AcoustiScore"
BUNDLE_ID = "com.davertblaze.acoustiscore"
CREDIT = "Made by David García (DavertBlaze) · Medellín, Colombia · 2026"
ICONS = ROOT / "packaging" / "icons"

datas = collect_data_files("acoustiscore")  # static/ (interface) and scoring/default_weights.yaml
binaries = []
for pkg in ("_sounddevice_data", "sounddevice"):  # PortAudio shipped inside the sounddevice wheels
    try:
        datas += collect_data_files(pkg)
        binaries += collect_dynamic_libs(pkg)
    except Exception:  # package absent: the app still runs with the simulated microphones
        pass

hiddenimports = collect_submodules("acoustiscore") + ["webview", "sounddevice", "reportlab"]
try:
    hiddenimports += collect_submodules("webview")
except Exception:
    pass

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "IPython", "pytest", "pandas", "notebook"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    console=False,  # windowed: no terminal window
    icon=str(ICONS / ("icon.ico" if sys.platform.startswith("win") else "icon.icns")),
    version=None,
)
coll = COLLECT(exe, a.binaries, a.datas, name=APP_NAME)  # noqa: F821

if sys.platform == "darwin":
    app = BUNDLE(  # noqa: F821
        coll,
        name=f"{APP_NAME}.app",
        icon=str(ICONS / "icon.icns"),
        bundle_identifier=BUNDLE_ID,
        version=__version__,
        info_plist={
            "CFBundleName": APP_NAME,
            "CFBundleDisplayName": APP_NAME,
            "CFBundleShortVersionString": __version__,
            "CFBundleVersion": __version__,
            "LSMinimumSystemVersion": "11.0",
            "NSHighResolutionCapable": True,
            "NSHumanReadableCopyright": CREDIT,
            # Without this key macOS silently gives the app NO microphone access.
            "NSMicrophoneUsageDescription": "AcoustiScore listens to your measurement microphone "
            "to show the live spectrum and to measure loudspeakers.",
        },
    )
