#!/usr/bin/env bash
# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
# Build AcoustiScore.app and a .dmg (run from the repository root, on macOS 11+).
#   bash packaging/build_macos.sh
# Optional signing:  CODESIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)" bash packaging/build_macos.sh
set -euo pipefail
python3 -m venv .venv-build
source .venv-build/bin/activate
python -m pip install --upgrade pip
python -m pip install ".[gui,build]"
python packaging/make_icons.py
pyinstaller --noconfirm --clean packaging/acoustiscore_gui.spec
APP="dist/AcoustiScore.app"
if [[ -n "${CODESIGN_IDENTITY:-}" ]]; then
  codesign --force --deep --options runtime --timestamp \
    --entitlements packaging/entitlements.plist --sign "$CODESIGN_IDENTITY" "$APP"
  echo "Signed. To notarize: xcrun notarytool submit <zip> --apple-id ... --team-id ... --wait && xcrun stapler staple \"$APP\""
else
  echo "Unsigned build: on first launch use right-click > Open (Gatekeeper)."
fi
hdiutil create -volname "AcoustiScore" -srcfolder "$APP" -ov -format UDZO dist/AcoustiScore-macos.dmg
echo "App: $APP    Disk image: dist/AcoustiScore-macos.dmg"
