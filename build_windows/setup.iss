#define MyAppName "NR PDF Workshop"
#ifndef MyAppVersion
#define MyAppVersion "2.1.1"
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
var
  UpgradeChoicePage: TInputOptionWizardPage;
  ExistingMemo: TNewMemo;
  ExistingNames: TStringList;
  ExistingVersions: TStringList;
  ExistingPaths: TStringList;
  ExistingUninstallers: TStringList;

function RemoveUserDataRequested(): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/REMOVEUSERDATA=1') = 0 then
      Result := True;
end;

function NextVersionPart(var S: String): Integer;
var
  P: Integer;
begin
  P := Pos('.', S);
  if P = 0 then
  begin
    Result := StrToIntDef(S, 0);
    S := '';
  end
  else
  begin
    Result := StrToIntDef(Copy(S, 1, P - 1), 0);
    Delete(S, 1, P);
  end;
end;

function CompareVersionText(A, B: String): Integer;
var
  A1, A2, A3, B1, B2, B3: Integer;
  T: String;
begin
  T := A;
  A1 := NextVersionPart(T); A2 := NextVersionPart(T); A3 := NextVersionPart(T);
  T := B;
  B1 := NextVersionPart(T); B2 := NextVersionPart(T); B3 := NextVersionPart(T);
  if (A1 > B1) or ((A1 = B1) and (A2 > B2)) or ((A1 = B1) and (A2 = B2) and (A3 > B3)) then
    Result := 1
  else if (A1 < B1) or ((A1 = B1) and (A2 < B2)) or ((A1 = B1) and (A2 = B2) and (A3 < B3)) then
    Result := -1
  else
    Result := 0;
end;

procedure ScanExistingInstallations;
var
  Root: Integer;
  Subkeys: TArrayOfString;
  I: Integer;
  Key, Name, DisplayVersion, InstallLocation, UninstallString: String;
  NewVersion: String;
begin
  ExistingNames.Clear;
  ExistingVersions.Clear;
  ExistingPaths.Clear;
  ExistingUninstallers.Clear;
  NewVersion := '{#MyAppVersion}';

  for Root := 0 to 1 do
  begin
    if Root = 0 then
      Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall'
    else
      Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall';

    SetArrayLength(Subkeys, 0);
    if (Root = 0) and RegGetSubkeyNames(HKCU, Key, Subkeys) then
    begin
      // scanned below
    end
    else if (Root = 1) and RegGetSubkeyNames(HKLM, Key, Subkeys) then
    begin
      // scanned below
    end;

    for I := 0 to GetArrayLength(Subkeys) - 1 do
    begin
      if Root = 0 then
        Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\' + Subkeys[I]
      else
        Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\' + Subkeys[I];

      Name := '';
      DisplayVersion := '';
      InstallLocation := '';
      UninstallString := '';
      if Root = 0 then
      begin
        RegQueryStringValue(HKCU, Key, 'DisplayName', Name);
        RegQueryStringValue(HKCU, Key, 'DisplayVersion', DisplayVersion);
        RegQueryStringValue(HKCU, Key, 'InstallLocation', InstallLocation);
        RegQueryStringValue(HKCU, Key, 'UninstallString', UninstallString);
      end
      else
      begin
        RegQueryStringValue(HKLM, Key, 'DisplayName', Name);
        RegQueryStringValue(HKLM, Key, 'DisplayVersion', DisplayVersion);
        RegQueryStringValue(HKLM, Key, 'InstallLocation', InstallLocation);
        RegQueryStringValue(HKLM, Key, 'UninstallString', UninstallString);
      end;

      if (Pos('{#MyAppName}', Name) = 1) and
         ((DisplayVersion = '') or (CompareVersionText(DisplayVersion, NewVersion) < 0)) then
      begin
        if ExistingPaths.IndexOf(InstallLocation) = -1 then
        begin
          ExistingNames.Add(Name);
          if DisplayVersion = '' then
            ExistingVersions.Add('Version not reported')
          else
            ExistingVersions.Add(DisplayVersion);
          ExistingPaths.Add(InstallLocation);
          ExistingUninstallers.Add(UninstallString);
        end;
      end;
    end;
  end;
end;

procedure UpdateUpgradeSummary;
var
  I: Integer;
  ChoiceText, SummaryText: String;
begin
  if UpgradeChoicePage.SelectedValueIndex = 0 then
    ChoiceText := 'A - Remove older installations after installing version {#MyAppVersion}; shortcuts will be recreated.'
  else
    ChoiceText := 'B - Ignore older installations and install version {#MyAppVersion}; existing shortcuts will be overridden.';

  SummaryText := 'HIGHLIGHTED INSTALLATION SUMMARY' + #13#10 +
                 'New version: {#MyAppVersion}' + #13#10 +
                 'Destination: ' + WizardDirValue() + #13#10 +
                 'Choice: ' + ChoiceText + #13#10 +
                 'Older versions found: ' + IntToStr(ExistingNames.Count) + #13#10;
  for I := 0 to ExistingNames.Count - 1 do
    SummaryText := SummaryText + '  - ' + ExistingNames[I] + ' | ' + ExistingVersions[I] + ' | ' + ExistingPaths[I] + #13#10;
  ExistingMemo.Lines.Text := SummaryText;
end;

procedure CreateUpgradePages;
var
  I: Integer;
  ExistingText: String;
begin
  ExistingText := '';
  for I := 0 to ExistingNames.Count - 1 do
    ExistingText := ExistingText + '  - ' + ExistingNames[I] + ' | ' + ExistingVersions[I] + ' | ' + ExistingPaths[I] + #13#10;
  if ExistingText = '' then
    ExistingText := '  No older versions were detected.';

  UpgradeChoicePage := CreateInputOptionPage(wpSelectTasks, 'Existing installations detected', 'Choose how this installer should handle older versions.', 'Highlighted older installations:', True, False);
  ExistingMemo := TNewMemo.Create(UpgradeChoicePage);
  ExistingMemo.Parent := UpgradeChoicePage.Surface;
  ExistingMemo.Left := ScaleX(12); ExistingMemo.Top := ScaleY(64);
  ExistingMemo.Width := UpgradeChoicePage.SurfaceWidth - ScaleX(24);
  ExistingMemo.Height := ScaleY(90);
  ExistingMemo.ScrollBars := ssVertical;
  ExistingMemo.ReadOnly := True;
  ExistingMemo.Font.Style := [fsBold];
  ExistingMemo.Font.Color := $000080FF;
  ExistingMemo.Lines.Text := ExistingText;

  UpgradeChoicePage.Add('A - Remove older versions and install the new version.');
  UpgradeChoicePage.Add('B - Ignore older versions and install the new version.');
  UpgradeChoicePage.Values[0] := True;
end;

procedure InitializeWizard;
begin
  ExistingNames := TStringList.Create;
  ExistingVersions := TStringList.Create;
  ExistingPaths := TStringList.Create;
  ExistingUninstallers := TStringList.Create;
  ScanExistingInstallations;
  CreateUpgradePages;
end;

procedure DeinitializeSetup;
begin
  if ExistingNames <> nil then ExistingNames.Free;
  if ExistingVersions <> nil then ExistingVersions.Free;
  if ExistingPaths <> nil then ExistingPaths.Free;
  if ExistingUninstallers <> nil then ExistingUninstallers.Free;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (UpgradeChoicePage <> nil) and (CurPageID = UpgradeChoicePage.ID) then
    UpdateUpgradeSummary;
end;

procedure RecreateApplicationShortcuts;
var
  AppExe, StartMenuDir, DesktopDir: String;
begin
  AppExe := ExpandConstant('{app}\{#MyAppExeName}');
  StartMenuDir := ExpandConstant('{autoprograms}\{#MyAppName}');
  DesktopDir := ExpandConstant('{autodesktop}');
  CreateDir(StartMenuDir);
  if IsTaskSelected('startmenu') then
  begin
    CreateShellLink(StartMenuDir + '\{#MyAppName}.lnk', '{#MyAppName}', AppExe, '', ExpandConstant('{app}'), AppExe, 0, 1);
    CreateShellLink(StartMenuDir + '\Uninstall {#MyAppName}.lnk', 'Uninstall {#MyAppName}', ExpandConstant('{app}\Uninstall NR PDF Workshop.exe'), '', ExpandConstant('{app}'), ExpandConstant('{app}\Uninstall NR PDF Workshop.exe'), 0, 1);
  end;
  if IsTaskSelected('desktopicon') then
    CreateShellLink(DesktopDir + '\{#MyAppName}.lnk', '{#MyAppName}', AppExe, '', ExpandConstant('{app}'), AppExe, 0, 1);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  I: Integer;
  OldLocation, AppLocation, Unins: String;
begin
  if CurStep = ssPostInstall then
  begin
    RecreateApplicationShortcuts;
    if (ExistingNames.Count > 0) and (UpgradeChoicePage <> nil) and (UpgradeChoicePage.SelectedValueIndex = 0) then
    begin
      AppLocation := ExpandConstant('{app}');
      for I := 0 to ExistingPaths.Count - 1 do
      begin
        OldLocation := ExistingPaths[I];
        if (OldLocation <> '') and (CompareText(OldLocation, AppLocation) <> 0) then
        begin
          Unins := OldLocation + '\unins000.exe';
          if FileExists(Unins) then
            Exec(Unins, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOCLOSEAPPLICATIONS /REMOVEUSERDATA=0', OldLocation, SW_HIDE, ewWaitUntilTerminated, I)
          else
          begin
            Unins := ExistingUninstallers[I];
            if Unins <> '' then
              Exec(Unins, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOCLOSEAPPLICATIONS /REMOVEUSERDATA=0', OldLocation, SW_HIDE, ewWaitUntilTerminated, I);
          end;
        end;
      end;
      RecreateApplicationShortcuts;
    end;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and RemoveUserDataRequested() then
    DelTree(ExpandConstant('{localappdata}\NR PDF Workshop'), True, True, True);
end;

