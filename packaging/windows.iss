[Setup]
AppId=io.github.lqgbw.codexbeacon
AppName=Codex Beacon
AppVersion=2.2.3
DefaultDirName={localappdata}\Programs\Codex Beacon
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\out
OutputBaseFilename=CodexBeacon-Windows-x64-Setup
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\Beacon.exe

[Files]
Source: "..\dist\Beacon\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{userprograms}\Codex Beacon"; Filename: "{app}\Beacon.exe"

[Run]
Filename: "{app}\Beacon.exe"; Description: "Start Codex Beacon"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{app}\Beacon.exe"; Parameters: "unregister"; Flags: runhidden waituntilterminated
