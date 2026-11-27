# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
# Build AcoustiScore.exe (run from the repository root, in PowerShell, on Windows 10/11).
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
$ErrorActionPreference = "Stop"
python -m venv .venv-build
.\.venv-build\Scripts\python -m pip install --upgrade pip
.\.venv-build\Scripts\python -m pip install ".[gui,build]"
.\.venv-build\Scripts\python packaging\make_icons.py
.\.venv-build\Scripts\pyinstaller --noconfirm --clean packaging\acoustiscore_gui.spec
Compress-Archive -Path dist\AcoustiScore -DestinationPath dist\AcoustiScore-windows.zip -Force
Write-Host "Portable build: dist\AcoustiScore\AcoustiScore.exe  (zip: dist\AcoustiScore-windows.zip)"
# Optional installer (needs Inno Setup 6: https://jrsoftware.org/isinfo.php)
$iscc = Get-Command iscc -ErrorAction SilentlyContinue
if ($iscc) { & iscc packaging\installer.iss; Write-Host "Installer: dist\AcoustiScore-Setup.exe" }
else { Write-Host "Inno Setup not found: skipping the installer (the zip is enough to run the app)." }
