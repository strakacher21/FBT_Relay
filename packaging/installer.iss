#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#ifndef AppVersionNumeric
  #define AppVersionNumeric "1.0.0.0"
#endif

#define AppName "FBT Relay"
#define AppExeName "FBT_Relay.exe"
#define AppPublisher "FBT Relay"

[Setup]
AppId={{895C4370-68F7-4630-8914-609ACE54D38A}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
VersionInfoVersion={#AppVersionNumeric}
VersionInfoCompany=FBT Relay
VersionInfoDescription=FBT Relay Setup
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\FBT Relay
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0.17763
OutputDir=dist
OutputBaseFilename=FBT_Relay-Setup-{#AppVersion}
SetupIconFile=fbt_relay\assets\fbt_relay.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
AllowNoIcons=yes
ShowLanguageDialog=yes
Uninstallable=no
CreateUninstallRegKey=no
SourceDir=..

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Uninstall\{{895C4370-68F7-4630-8914-609ACE54D38A}_is1"; ValueType: string; ValueName: "DisplayName"; ValueData: "{#AppName}"
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Uninstall\{{895C4370-68F7-4630-8914-609ACE54D38A}_is1"; ValueType: string; ValueName: "DisplayVersion"; ValueData: "{#AppVersion}"
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Uninstall\{{895C4370-68F7-4630-8914-609ACE54D38A}_is1"; ValueType: string; ValueName: "Publisher"; ValueData: "{#AppPublisher}"
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Uninstall\{{895C4370-68F7-4630-8914-609ACE54D38A}_is1"; ValueType: string; ValueName: "DisplayIcon"; ValueData: "{app}\{#AppExeName}"
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Uninstall\{{895C4370-68F7-4630-8914-609ACE54D38A}_is1"; ValueType: string; ValueName: "InstallLocation"; ValueData: "{app}"
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Uninstall\{{895C4370-68F7-4630-8914-609ACE54D38A}_is1"; ValueType: string; ValueName: "UninstallString"; ValueData: """{app}\{#AppExeName}"" uninstall"
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Uninstall\{{895C4370-68F7-4630-8914-609ACE54D38A}_is1"; ValueType: string; ValueName: "QuietUninstallString"; ValueData: """{app}\{#AppExeName}"" uninstall --quiet"
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Uninstall\{{895C4370-68F7-4630-8914-609ACE54D38A}_is1"; ValueType: dword; ValueName: "NoModify"; ValueData: "1"
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Uninstall\{{895C4370-68F7-4630-8914-609ACE54D38A}_is1"; ValueType: dword; ValueName: "NoRepair"; ValueData: "1"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "driver\slimevr_takeover\bin\win64\driver_slimevr.dll"; DestDir: "{app}\driver\slimevr_takeover\bin\win64"; Flags: ignoreversion
Source: "driver\slimevr_takeover\resources\rendermodels\slimevr_tracker\*"; DestDir: "{app}\driver\slimevr_takeover\resources\rendermodels\slimevr_tracker"; Flags: ignoreversion
Source: "third_party\slimevr\*"; DestDir: "{app}\third_party\slimevr"; Flags: ignoreversion
Source: "fbt_relay\assets\fonts\OFL.txt"; DestDir: "{app}\third_party\manrope"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "driver\slimevr_takeover\LICENSE-MIT"; DestDir: "{app}\driver\slimevr_takeover"; Flags: ignoreversion
Source: "driver\slimevr_takeover\LICENSE-APACHE"; DestDir: "{app}\driver\slimevr_takeover"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.ru.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "fbt_relay_screenshot.png"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
Type: files; Name: "{app}\unins*.exe"
Type: files; Name: "{app}\unins*.dat"
Type: files; Name: "{app}\unins*.msg"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Comment: "FBT Relay"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Parameters: "install-integration --quiet --best-effort"; Description: "Registering SteamVR driver and autostart"; StatusMsg: "Registering SteamVR driver and autostart..."; Flags: runhidden waituntilterminated
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,FBT Relay}"; Flags: nowait postinstall skipifsilent
