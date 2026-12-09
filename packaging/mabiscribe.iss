; Inno Setup script for the Windows installer, compiled by packaging/build.sh with /DVersion and /DMaxDir.
; It asks where to install before anything else, needs no administrator rights, and adds mabiscribe to the
; Start menu and to the user's PATH. Running it again updates or repairs the same installation.

[Setup]
AppId={{B1916296-3898-49D5-9298-9A380229BB99}
AppName=mabiscribe
AppVersion={#Version}
AppVerName=mabiscribe {#Version}
AppPublisher=mabiscribe
AppPublisherURL=https://github.com/zurgace/ai-mml-mabinogi-transcribed
DefaultDirName={autopf}\mabiscribe
DisableDirPage=no
DisableWelcomePage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
ChangesEnvironment=yes
SetupMutex=mabiscribe-setup
UninstallDisplayIcon={app}\mabiscribe-gui.exe
UninstallDisplayName=mabiscribe
OutputDir=..\dist
OutputBaseFilename=mabiscribe-setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[InstallDelete]
; An update replaces these folders whole, so nothing from an older version stays behind.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\licenses"

[Files]
Source: "..\dist\mabiscribe\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\mabiscribe"; Filename: "{app}\mabiscribe-gui.exe"

[Registry]
; The mabiscribe command, in terminals opened after installing.
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "Path"; ValueData: "{olddata};{app}"; Flags: preservestringtype; Check: NeedsAddPath(ExpandConstant('{app}'))

[Run]
Filename: "{app}\mabiscribe-gui.exe"; Description: "Start mabiscribe"; Flags: nowait postinstall skipifsilent
; The window's update button runs this silently with /STARTAFTER=1: the new window opens when it is done.
Filename: "{app}\mabiscribe-gui.exe"; Flags: nowait; Check: StartAfter

[Code]
function StartAfter: Boolean;
begin
  Result := ExpandConstant('{param:STARTAFTER|0}') = '1';
end;

function NeedsAddPath(Dir: String): Boolean;
var
  Paths: String;
begin
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', Paths) then
    Paths := '';
  Result := Pos(';' + Uppercase(Dir) + ';', ';' + Uppercase(Paths) + ';') = 0;
end;

{ Refuse a folder the installation would fail in, before installing anything. }
function NextButtonClick(CurPageID: Integer): Boolean;
var
  Dir, Test: String;
  Existed: Boolean;
begin
  Result := True;
  if CurPageID <> wpSelectDir then
    Exit;
  Dir := RemoveBackslashUnlessRoot(WizardDirValue);
  if Length(Dir) > {#MaxDir} then begin
    MsgBox('That folder''s path is too long to hold all of mabiscribe.' + #13#10#13#10 +
      'Choose a folder with a shorter path, such as the one first suggested.', mbError, MB_OK);
    Result := False;
    Exit;
  end;
  Existed := DirExists(Dir);
  Test := Dir + '\mabiscribe-write-test.tmp';
  if ForceDirectories(Dir) and SaveStringToFile(Test, '', False) then
    DeleteFile(Test)
  else begin
    MsgBox('mabiscribe can''t be installed in' + #13#10 + Dir + #13#10#13#10 +
      'This Windows account may not save files there. Choose a folder of your own, such as the one first suggested.',
      mbError, MB_OK);
    Result := False;
  end;
  if not Existed then
    RemoveDir(Dir);
end;

{ Take the folder back out of PATH. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Paths, Dir: String;
  At: Integer;
begin
  if (CurUninstallStep <> usPostUninstall) or not RegQueryStringValue(HKCU, 'Environment', 'Path', Paths) then
    Exit;
  Dir := ExpandConstant('{app}');
  Paths := ';' + Paths + ';';
  At := Pos(';' + Uppercase(Dir) + ';', Uppercase(Paths));
  if At = 0 then
    Exit;
  Delete(Paths, At, Length(Dir) + 1);
  RegWriteExpandStringValue(HKCU, 'Environment', 'Path', Copy(Paths, 2, Length(Paths) - 2));
end;
