# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
"""Static checks of the packaging files (the binaries themselves are built on CI)."""

import ast
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "packaging"


def test_spec_is_valid_python_and_points_to_existing_files():
    text = (PKG / "acoustiscore_gui.spec").read_text(encoding="utf-8")
    ast.parse(text)
    required = ("NSMicrophoneUsageDescription", "BUNDLE(", "console=False", "COLLECT(", "bundle_identifier")
    for needed in required:
        assert needed in text, needed
    assert "Made by David García (DavertBlaze) · Medellín, Colombia · 2026" in text
    for name in ("launcher.py", "make_icons.py", "entitlements.plist", "installer.iss",
                 "build_windows.ps1", "build_macos.sh"):
        assert (PKG / name).is_file(), name
    ast.parse((PKG / "launcher.py").read_text(encoding="utf-8"))


def test_icons_are_generated_and_valid():
    from PIL import Image

    for name, fmt in (("icon.png", "PNG"), ("icon.ico", "ICO"), ("icon.icns", "ICNS")):
        img = Image.open(PKG / "icons" / name)
        assert img.format == fmt and img.size[0] >= 256


def test_pyproject_exposes_the_gui_and_ships_its_assets():
    cfg = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert cfg["project"]["gui-scripts"]["acoustiscore-gui"] == "acoustiscore.gui.desktop:main"
    assert cfg["project"]["scripts"]["acoustiscore"] == "acoustiscore.cli:main"
    assert "static/*" in cfg["tool"]["setuptools"]["package-data"]["acoustiscore.gui"]
    extras = cfg["project"]["optional-dependencies"]
    assert any(d.startswith("pywebview") for d in extras["gui"])
    assert any(d.startswith("pyinstaller") for d in extras["build"])


def test_inno_setup_and_workflow_versions_follow_the_package():
    from acoustiscore._version import __version__

    iss = (PKG / "installer.iss").read_text(encoding="utf-8")
    assert re.search(r'#define AppVersion "([^"]+)"', iss).group(1) == __version__
    wf = (ROOT / ".github" / "workflows" / "build-desktop.yml").read_text(encoding="utf-8")
    assert "windows-latest" in wf and "macos-latest" in wf and "pyinstaller" in wf


def test_entitlements_allow_audio_input():
    text = (PKG / "entitlements.plist").read_text(encoding="utf-8")
    assert "com.apple.security.device.audio-input" in text
