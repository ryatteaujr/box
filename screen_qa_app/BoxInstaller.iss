[Setup]
AppId={{D44234B6-59B6-4FB2-8C87-D57EEDE0C5A2}
AppName=Box
AppVersion=1.0.0
AppPublisher=Box
DefaultDirName={autopf}\Box
DefaultGroupName=Box
OutputDir=dist\installer
OutputBaseFilename=Box-Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\Box.exe
SetupIconFile=box_toolbox.ico
UsePreviousAppDir=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: checkedonce

[Files]
Source: "dist\Box\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Box"; Filename: "{app}\Box.exe"; IconFilename: "{app}\box_toolbox.ico"
Name: "{autodesktop}\Box"; Filename: "{app}\Box.exe"; Tasks: desktopicon; IconFilename: "{app}\box_toolbox.ico"

[Run]
Filename: "{app}\Box.exe"; Description: "Launch Box"; Flags: nowait postinstall skipifsilent
