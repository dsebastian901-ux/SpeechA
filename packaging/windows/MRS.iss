; Inno Setup 6; Windows 11 x64. User data is never installed under {app}.
#ifndef ReleaseVersion
  #error ReleaseVersion requerido.
#endif
#ifndef DistributionDir
  #error DistributionDir requerido.
#endif
#ifdef CandidateBuild
  #define ShortcutName "MRS Speech Analytics Validacion r72"
#else
  #define ShortcutName "MRS Speech Analytics"
#endif
[Setup]
#ifdef CandidateBuild
AppId={{41617303-D6F0-47C6-A2B8-719A81C55499}_CANDIDATE_R72
AppName=MRS Speech Analytics - Candidato de validacion r72
DefaultDirName={localappdata}\Programs\MRS Speech Analytics Validacion r72
OutputBaseFilename=MRS-Speech-Analytics-Candidato-r72-Setup
VersionInfoVersion=3.6.19.72
#else
AppId={{41617303-D6F0-47C6-A2B8-719A81C55499}
AppName=MRS Speech Analytics
DefaultDirName={localappdata}\Programs\MRS Speech Analytics
OutputBaseFilename=MRS-Speech-Analytics-r74-Setup
VersionInfoVersion=3.6.19.74
#endif
AppVersion={#ReleaseVersion}
DefaultGroupName={#ShortcutName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.22000
SetupIconFile=assets\MRS.ico
UninstallDisplayIcon={app}\MRS-Speech-Analytics.exe
OutputDir=output
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
[Files]
Source: "{#DistributionDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "_internal\app\resources\models\*,data\*,logs\*,reports\*,tests\*,tools\*,*.bat,*.ps1,*checkpoint*.json,cuentas.json,administradora.*"
Source: "{#DistributionDir}\_internal\app\resources\models\small\*"; DestDir: "{localappdata}\MRS_Speech_Analytics\data\models\small"; Flags: recursesubdirs createallsubdirs onlyifdoesntexist uninsneveruninstall; Check: NeedSmallModel
Source: "{#DistributionDir}\_internal\app\resources\models\medium\*"; DestDir: "{localappdata}\MRS_Speech_Analytics\data\models\medium"; Flags: recursesubdirs createallsubdirs onlyifdoesntexist uninsneveruninstall; Check: NeedMediumModel
[Icons]
Name: "{userdesktop}\{#ShortcutName}"; Filename: "{app}\MRS-Speech-Analytics.exe"; WorkingDir: "{app}"
Name: "{group}\{#ShortcutName}"; Filename: "{app}\MRS-Speech-Analytics.exe"; WorkingDir: "{app}"
Name: "{group}\Herramientas administrativas"; Filename: "{win}\explorer.exe"; Parameters: """{app}\Herramientas_administrativas"""
[Run]
Filename: "{app}\MRS-Speech-Analytics.exe"; Description: "Abrir MRS Speech Analytics"; Flags: nowait postinstall skipifsilent
[Code]
var
  CopySmall, CopyMedium: Boolean;
function InitializeSetup(): Boolean;
begin
  { Freeze directory decisions before creating files; never mix an existing model. }
  CopySmall := not DirExists(ExpandConstant('{localappdata}\MRS_Speech_Analytics\data\models\small'));
  CopyMedium := not DirExists(ExpandConstant('{localappdata}\MRS_Speech_Analytics\data\models\medium'));
  Result := True;
end;
function NeedSmallModel(): Boolean;
begin
  Result := CopySmall;
end;
function NeedMediumModel(): Boolean;
begin
  Result := CopyMedium;
end;
{ Accounts, models and operational files are preserved by this installer. }
