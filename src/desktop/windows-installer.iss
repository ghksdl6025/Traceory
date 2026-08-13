#define AppName "Traceory"
#ifndef AppVersion
#define AppVersion "0.7.1"
#endif
#define AppExeName "Traceory.exe"

[Setup]
AppId={{A82D36E5-9D6D-44B8-89C0-12EC8B7D1D6A}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={%LOCALAPPDATA}\Programs\Traceory
DefaultGroupName={#AppName}
OutputDir=..\..\dist\installer
OutputBaseFilename=Traceory-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
SetupIconFile=..\resources\traceory.ico
UninstallDisplayIcon={app}\{#AppExeName}
LicenseFile=..\..\LICENSE

[Files]
Source: "..\..\dist\Traceory\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppName}"; Flags: nowait postinstall
