#define MyAppName "NR PDF Workshop"
#ifndef MyAppVersion
#define MyAppVersion "2.2.0"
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
UsePreviousAppDir=yes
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
  SameNames: TStringList;
  SameVersions: TStringList;
  SamePaths: TStringList;

function RemoveUserDataRequested(): Boolean;
begin
  Result := False;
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
  Cmp: Integer;
begin
  ExistingNames.Clear;
  ExistingVersions.Clear;
  SameNames.Clear;
  SameVersions.Clear;
  ExistingPaths.Clear;
  ExistingUninstallers.Clear;
  SamePaths.Clear;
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

      if Pos('{#MyAppName}', Name) = 1 then
      begin
        if DisplayVersion = '' then
          Cmp := -1
        else
          Cmp := CompareVersionText(DisplayVersion, NewVersion);

        if Cmp = 0 then
        begin
          if SamePaths.IndexOf(InstallLocation) = -1 then
          begin
            SameNames.Add(Name);
            SameVersions.Add(DisplayVersion);
            SamePaths.Add(InstallLocation);
          end;
        end
        else if Cmp < 0 then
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
end;

procedure UpdateUpgradeSummary;
var
  I: Integer;
  ChoiceText, SummaryText: String;
begin
  if SameNames.Count > 0 then
    ChoiceText := 'Repair - reinstall version {#MyAppVersion} while keeping cached data and user files.'
  else if ExistingNames.Count = 0 then
    ChoiceText := 'Standard installation - no older or matching version detected.'
  else if UpgradeChoicePage.SelectedValueIndex = 0 then
    ChoiceText := 'A - Remove older installations before installing version {#MyAppVersion}.'
  else
    ChoiceText := 'B - Ignore older installations and install version {#MyAppVersion}; existing shortcuts will be overridden.';

  SummaryText := 'HIGHLIGHTED INSTALLATION SUMMARY' + #13#10 +
                 'New version: {#MyAppVersion}' + #13#10 +
                 'Destination: ' + WizardDirValue() + #13#10 +
                 'Choice: ' + ChoiceText + #13#10 +
                 'Older versions found: ' + IntToStr(ExistingNames.Count) + #13#10;
  for I := 0 to ExistingNames.Count - 1 do
    SummaryText := SummaryText + '  - ' + ExistingNames[I] + ' | ' + ExistingVersions[I] + ' | ' + ExistingPaths[I] + #13#10;
  if SameNames.Count > 0 then
  begin
    SummaryText := SummaryText + 'Same-version repair found: ' + IntToStr(SameNames.Count) + #13#10;
    for I := 0 to SameNames.Count - 1 do
      SummaryText := SummaryText + '  - ' + SameNames[I] + ' | ' + SameVersions[I] + ' | ' + SamePaths[I] + #13#10;
  end;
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
  for I := 0 to SameNames.Count - 1 do
    ExistingText := ExistingText + '  [SAME VERSION - REPAIR] ' + SameNames[I] + ' | ' + SameVersions[I] + ' | ' + SamePaths[I] + #13#10;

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

  if SameNames.Count > 0 then
  begin
    UpgradeChoicePage.Add('Repair - reinstall this version without removing cached data or user files.');
  end
  else if ExistingNames.Count = 0 then
  begin
    UpgradeChoicePage.Add('Standard installation - no older or matching version detected.');
  end
  else
  begin
    UpgradeChoicePage.Add('A - Remove older versions and install the new version.');
    UpgradeChoicePage.Add('B - Ignore older versions and install the new version.');
  end;
  UpgradeChoicePage.Values[0] := True;
end;

procedure InitializeWizard;
begin
  ExistingNames := TStringList.Create;
  ExistingVersions := TStringList.Create;
  ExistingPaths := TStringList.Create;
  ExistingUninstallers := TStringList.Create;
  SameNames := TStringList.Create;
  SameVersions := TStringList.Create;
  SamePaths := TStringList.Create;
  ScanExistingInstallations;
  CreateUpgradePages;
end;

procedure DeinitializeSetup;
begin
  if ExistingNames <> nil then ExistingNames.Free;
  if ExistingVersions <> nil then ExistingVersions.Free;
  if ExistingPaths <> nil then ExistingPaths.Free;
  if ExistingUninstallers <> nil then ExistingUninstallers.Free;
  if SameNames <> nil then SameNames.Free;
  if SameVersions <> nil then SameVersions.Free;
  if SamePaths <> nil then SamePaths.Free;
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

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  I, ResultCode: Integer;
  OldLocation, AppLocation, Unins: String;
begin
  Result := '';
  if (SameNames.Count = 0) and (ExistingNames.Count > 0) and
     (UpgradeChoicePage <> nil) and (UpgradeChoicePage.SelectedValueIndex = 0) then
  begin
    AppLocation := RemoveBackslashUnlessRoot(ExpandFileName(ExpandConstant('{app}')));
    for I := 0 to ExistingPaths.Count - 1 do
    begin
      OldLocation := ExistingPaths[I];
      if OldLocation = '' then
      begin
        Result := 'Cannot remove an older installation because its location is missing. Remove it manually and retry.';
        exit;
      end;
      OldLocation := RemoveBackslashUnlessRoot(ExpandFileName(OldLocation));
      if CompareText(OldLocation, AppLocation) <> 0 then
      begin
        if (Pos(Lowercase(AddBackslash(OldLocation)), Lowercase(AddBackslash(AppLocation))) = 1) or
           (Pos(Lowercase(AddBackslash(AppLocation)), Lowercase(AddBackslash(OldLocation))) = 1) then
        begin
          Result := 'The new and older installation folders overlap. Choose a separate folder and retry.';
          exit;
        end;
        Unins := OldLocation + '\unins000.exe';
        if not FileExists(Unins) then
        begin
          Result := 'Cannot find the uninstaller for the older installation at ' + OldLocation + '. Remove it manually and retry.';
          exit;
        end;
        if not Exec(Unins, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOCLOSEAPPLICATIONS /REMOVEUSERDATA=0', OldLocation, SW_HIDE, ewWaitUntilTerminated, ResultCode) then
        begin
          Result := 'Could not start the older uninstaller at ' + OldLocation + '. Remove it manually and retry.';
          exit;
        end;
        if ResultCode <> 0 then
        begin
          Result := 'The older uninstaller at ' + OldLocation + ' failed (exit code ' + IntToStr(ResultCode) + '). Remove it manually and retry.';
          exit;
        end;
      end;
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    RecreateApplicationShortcuts;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  // Intentionally no-op: profile, master-password, signing-history, cache,
  // and generated local data must survive every uninstall and repair.
end;

