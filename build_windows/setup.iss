#define MyAppName "NR PDF Workshop"
#ifndef MyAppVersion
#define MyAppVersion "1.1.0"
#endif
#define MyAppPublisher "NR"
#define MyAppExeName "NR PDF Workshop.exe"

[Setup]
AppId={{A5C42C98-2CF5-4E5D-B28D-2B67B5DFD081}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequiredOverridesAllowed=dialog
AllowNoIcons=no
SetupIconFile=app-icon.ico
LicenseFile=EULA.txt
OutputDir=..\dist\installer
OutputBaseFilename=NR-PDF-Workshop-Setup-{#MyAppVersion}
Compression=lzma
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:";
Name: "startmenu"; Description: "Create a Start menu shortcut"; GroupDescription: "Additional shortcuts:"
Name: "quicklaunch"; Description: "Create a Quick Launch shortcut"; Flags: unchecked
Name: "launch"; Description: "Launch {#MyAppName} after installation"

[Files]
Source: "..\dist\NR PDF Workshop\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\Uninstall NR PDF Workshop.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: startmenu
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{userappdata}\Microsoft\Internet Explorer\Quick Launch\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: quicklaunch
Name: "{autoprograms}\{#MyAppName}\Uninstall {#MyAppName}"; Filename: "{app}\Uninstall NR PDF Workshop.exe"; Tasks: startmenu

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent; Tasks: launch

[Code]
function RemoveUserDataRequested(): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/REMOVEUSERDATA=1') = 0 then
      Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and RemoveUserDataRequested() then
  begin
    DelTree(ExpandConstant('{localappdata}\NR PDF Workshop'), True, True, True);
  end;
end;

