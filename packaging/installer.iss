#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#ifndef AppVersionNumeric
  #define AppVersionNumeric "1.0.0.0"
#endif

#define AppName "FBT Relay"
#define AppExeName "FBT_Relay.exe"

[Setup]
AppId={{895C4370-68F7-4630-8914-609ACE54D38A}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=FBT Relay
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
SourceDir=..

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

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

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Comment: "FBT Relay"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Parameters: "install-integration --quiet --best-effort"; Description: "Registering SteamVR driver and autostart"; StatusMsg: "Registering SteamVR driver and autostart..."; Flags: runhidden waituntilterminated
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,FBT Relay}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\{#AppExeName}"; Parameters: "remove-integration --quiet --best-effort"; RunOnceId: "RemoveFbtRelayIntegration"; Flags: runhidden waituntilterminated
