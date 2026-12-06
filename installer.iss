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

#define AppExe "Ponyta Media Player.exe"
#define CapKey "Software\KimeraStudio\PonytaMediaPlayer\Capabilities"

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
ChangesAssociations=yes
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

[Registry]
; Tipos de archivo: Ponyta aparece en "Abrir con" y en Configuracion > Aplicaciones
; predeterminadas. Windows no deja a un programa ponerse por defecto solo: lo elige el usuario.
Root: HKA; Subkey: "Software\Classes\PonytaMediaPlayer.Video"; ValueType: string; ValueName: ""; ValueData: "Video - Ponyta Media Player"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\PonytaMediaPlayer.Video\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"",0"
Root: HKA; Subkey: "Software\Classes\PonytaMediaPlayer.Video\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""
Root: HKA; Subkey: "Software\Classes\PonytaMediaPlayer.Audio"; ValueType: string; ValueName: ""; ValueData: "Audio - Ponyta Media Player"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\PonytaMediaPlayer.Audio\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"",0"
Root: HKA; Subkey: "Software\Classes\PonytaMediaPlayer.Audio\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""
Root: HKA; Subkey: "Software\Classes\PonytaMediaPlayer.Image"; ValueType: string; ValueName: ""; ValueData: "Imagen - Ponyta Media Player"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\PonytaMediaPlayer.Image\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"",0"
Root: HKA; Subkey: "Software\Classes\PonytaMediaPlayer.Image\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "Ponyta Media Player"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"",0"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""
Root: HKA; Subkey: "Software\KimeraStudio"; Flags: uninsdeletekeyifempty
Root: HKA; Subkey: "Software\KimeraStudio\PonytaMediaPlayer"; Flags: uninsdeletekey
Root: HKA; Subkey: "{#CapKey}"; ValueType: string; ValueName: "ApplicationName"; ValueData: "Ponyta Media Player"
Root: HKA; Subkey: "{#CapKey}"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Reproductor de video, musica e imagenes de Kimera Studio"
Root: HKA; Subkey: "{#CapKey}"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: """{app}\{#AppExe}"",0"
Root: HKA; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "Ponyta Media Player"; ValueData: "{#CapKey}"; Flags: uninsdeletevalue
; Extensiones (generadas a partir de VIDEO_EXTS, AUDIO_EXTS e IMAGE_EXTS de la app)
Root: HKA; Subkey: "Software\Classes\.3gp\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Video"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".3gp"; ValueData: "PonytaMediaPlayer.Video"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".3gp"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.avi\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Video"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".avi"; ValueData: "PonytaMediaPlayer.Video"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".avi"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.flv\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Video"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".flv"; ValueData: "PonytaMediaPlayer.Video"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".flv"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.m2ts\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Video"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".m2ts"; ValueData: "PonytaMediaPlayer.Video"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".m2ts"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.m4v\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Video"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".m4v"; ValueData: "PonytaMediaPlayer.Video"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".m4v"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.mkv\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Video"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".mkv"; ValueData: "PonytaMediaPlayer.Video"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".mkv"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.mov\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Video"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".mov"; ValueData: "PonytaMediaPlayer.Video"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".mov"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.mp4\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Video"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".mp4"; ValueData: "PonytaMediaPlayer.Video"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".mp4"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.mpeg\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Video"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".mpeg"; ValueData: "PonytaMediaPlayer.Video"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".mpeg"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.mpg\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Video"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".mpg"; ValueData: "PonytaMediaPlayer.Video"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".mpg"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.mts\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Video"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".mts"; ValueData: "PonytaMediaPlayer.Video"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".mts"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.ogv\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Video"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".ogv"; ValueData: "PonytaMediaPlayer.Video"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".ogv"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.webm\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Video"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".webm"; ValueData: "PonytaMediaPlayer.Video"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".webm"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.wmv\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Video"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".wmv"; ValueData: "PonytaMediaPlayer.Video"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".wmv"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.aac\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".aac"; ValueData: "PonytaMediaPlayer.Audio"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".aac"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.aif\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".aif"; ValueData: "PonytaMediaPlayer.Audio"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".aif"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.aiff\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".aiff"; ValueData: "PonytaMediaPlayer.Audio"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".aiff"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.flac\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".flac"; ValueData: "PonytaMediaPlayer.Audio"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".flac"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.m4a\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".m4a"; ValueData: "PonytaMediaPlayer.Audio"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".m4a"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.mp3\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".mp3"; ValueData: "PonytaMediaPlayer.Audio"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".mp3"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.oga\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".oga"; ValueData: "PonytaMediaPlayer.Audio"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".oga"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.ogg\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".ogg"; ValueData: "PonytaMediaPlayer.Audio"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".ogg"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.opus\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".opus"; ValueData: "PonytaMediaPlayer.Audio"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".opus"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.wav\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".wav"; ValueData: "PonytaMediaPlayer.Audio"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".wav"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.wma\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Audio"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".wma"; ValueData: "PonytaMediaPlayer.Audio"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".wma"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.bmp\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Image"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".bmp"; ValueData: "PonytaMediaPlayer.Image"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".bmp"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.gif\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Image"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".gif"; ValueData: "PonytaMediaPlayer.Image"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".gif"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.jpeg\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Image"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".jpeg"; ValueData: "PonytaMediaPlayer.Image"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".jpeg"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.jpg\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Image"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".jpg"; ValueData: "PonytaMediaPlayer.Image"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".jpg"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.png\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Image"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".png"; ValueData: "PonytaMediaPlayer.Image"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".png"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.tif\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Image"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".tif"; ValueData: "PonytaMediaPlayer.Image"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".tif"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.tiff\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Image"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".tiff"; ValueData: "PonytaMediaPlayer.Image"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".tiff"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.webp\OpenWithProgids"; ValueType: string; ValueName: "PonytaMediaPlayer.Image"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "{#CapKey}\FileAssociations"; ValueType: string; ValueName: ".webp"; ValueData: "PonytaMediaPlayer.Image"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".webp"; ValueData: ""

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
