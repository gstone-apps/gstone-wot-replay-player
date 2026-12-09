; gStone WoT Replay Player 2.0.1
; Per-user installer. No admin, no services, no file-type takeover.

#define MyAppName "gStone WoT Replay Player"
#define MyAppVersion "2.0.1"
#define MyAppPublisher "gStone"
#define MyAppId "gstone-wot-replay-player"
#define MyAppExeName "gStone WoT Replay Player.exe"

[Setup]
AppId={{74EDC4EF-1A8D-59BA-9733-EE06C99E9E1E}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL=https://ko-fi.com/fletchgstoneapps
AppSupportURL=https://ko-fi.com/fletchgstoneapps
DefaultDirName={localappdata}\Programs\gStone\WoT Replay Player
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableWelcomePage=no
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=gStone-WoT-Replay-Player-2.0.1-Setup
SetupIconFile=..\source\gstone.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
LicenseFile=..\LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ChangesAssociations=no
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: startmenuicon; Description: "Start menu shortcut"; GroupDescription: "Shortcuts:"
Name: desktopicon; Description: "Desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\gStone WoT Replay Player\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: startmenuicon
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Open gStone WoT Replay Player"; Flags: nowait postinstall skipifsilent

[Code]
procedure RemoveSettings;
begin
  { Settings only. Replays and the game folder are never deleted. }
  DelTree(ExpandConstant('{userappdata}\{#MyAppId}'), True, True, True);
  DelTree(ExpandConstant('{localappdata}\{#MyAppId}'), True, True, True);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    if not UninstallSilent then
    begin
      if MsgBox('Also remove your settings?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        RemoveSettings;
    end;
  end;
end;
