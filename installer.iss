; Instalador de Ponyta Media Player (Inno Setup 6).
; Compilar despues de .\build.ps1:
;   iscc /DAppVersion=1.1 installer.iss
; GitHub Actions lo hace solo al publicar una etiqueta vX.Y.
;
; - Si encuentra la v1.0 original (instalada en "QuimeraStudio") la desinstala antes,
;   asi la nueva version la reemplaza sin dejar dos copias. Las listas y ajustes del
;   usuario estan en %LOCALAPPDATA% y no se tocan.
; - La actualizacion automatica lo ejecuta con /SILENT: cierra Ponyta, instala encima
;   y lo vuelve a abrir.

#ifndef AppVersion
  #define AppVersion "dev"
#endif

[Setup]
AppId={{6F1C2B7E-4E0A-4C55-9C1E-2A7B5D3E9F10}
AppName=Ponyta Media Player
AppVersion={#AppVersion}
AppVerName=Ponyta Media Player {#AppVersion}
AppPublisher=Kimera Studio
AppPublisherURL=https://github.com/sIthSixx/Ponyta-Media-Player
AppSupportURL=https://github.com/sIthSixx/Ponyta-Media-Player/issues
AppUpdatesURL=https://github.com/sIthSixx/Ponyta-Media-Player/releases
AppCopyright=Copyright (C) 2026 Cesar Neftali Urena
DefaultDirName={autopf}\Ponyta Media Player
DefaultGroupName=Ponyta Media Player
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\Ponyta Media Player.exe
UninstallDisplayName=Ponyta Media Player
SetupIconFile=ppp.ico
LicenseFile=LICENSE
OutputDir=Output
OutputBaseFilename=Ponyta_Media_Player_v{#AppVersion}_Installer
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Para todos los usuarios, como la v1.0: asi puede quitarla y actualizarse en el mismo sitio
PrivilegesRequired=admin
CloseApplications=yes
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\Ponyta Media Player\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Restos de una version anterior en la misma carpeta (librerias que ya no se usan)
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{group}\Ponyta Media Player"; Filename: "{app}\Ponyta Media Player.exe"; AppUserModelID: "KimeraStudio.PonytaMediaPlayer"
Name: "{autodesktop}\Ponyta Media Player"; Filename: "{app}\Ponyta Media Player.exe"; AppUserModelID: "KimeraStudio.PonytaMediaPlayer"; Tasks: desktopicon

[Run]
Filename: "{app}\Ponyta Media Player.exe"; Description: "{cm:LaunchProgram,Ponyta Media Player}"; Flags: nowait postinstall skipifsilent
; Tras una actualizacion automatica (instalacion silenciosa) se vuelve a abrir solo
Filename: "{app}\Ponyta Media Player.exe"; Flags: nowait postinstall skipifnotsilent

[Code]
const
  LegacyUninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{8B3F982A-4C21-4E12-9F11-PONYTAMEDIAPLAYER}_is1';

function FindLegacyUninstaller(var Cmd: String): Boolean;
begin
  Result := RegQueryStringValue(HKLM32, LegacyUninstallKey, 'UninstallString', Cmd)
         or (IsWin64 and RegQueryStringValue(HKLM64, LegacyUninstallKey, 'UninstallString', Cmd))
         or RegQueryStringValue(HKCU, LegacyUninstallKey, 'UninstallString', Cmd);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Cmd: String;
  ResultCode: Integer;
begin
  Result := '';
  if FindLegacyUninstaller(Cmd) then
  begin
    Cmd := RemoveQuotes(Cmd);
    Log('Version 1.0 anterior encontrada: ' + Cmd);
    if FileExists(Cmd) then
    begin
      if Exec(Cmd, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
        Log('Version anterior desinstalada (codigo ' + IntToStr(ResultCode) + ')')
      else
        Log('No se pudo desinstalar la version anterior: ' + SysErrorMessage(ResultCode));
    end;
  end;
end;
