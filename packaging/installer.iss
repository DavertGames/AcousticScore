; AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
; Inno Setup script. Build with:  iscc packaging\installer.iss   (after PyInstaller)
#define AppName "AcoustiScore"
#define AppVersion "0.2.0"
#define AppPublisher "David García (DavertBlaze)"

[Setup]
AppId={{B8C1D2E4-5A67-4F90-9A12-ACOUSTISCORE01}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppCopyright=Made by David García (DavertBlaze) · Medellín, Colombia · 2026
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=..\dist
OutputBaseFilename=AcoustiScore-Setup
SetupIconFile=icons\icon.ico
UninstallDisplayIcon={app}\AcoustiScore.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest

[Files]
Source: "..\dist\AcoustiScore\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\AcoustiScore.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\AcoustiScore.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Run]
Filename: "{app}\AcoustiScore.exe"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent
