; Instalador de Ponyta Media Player (Inno Setup 6).
; Compilar despues de .\build.ps1:
;   iscc /DAppVersion=1.1 installer.iss
; GitHub Actions lo hace solo al publicar una etiqueta vX.Y.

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
DefaultDirName={autopf}\Ponyta Media Player
DefaultGroupName=Ponyta Media Player
UninstallDisplayIcon={app}\Ponyta Media Player.exe
SetupIconFile=ppp.ico
LicenseFile=LICENSE
OutputDir=Output
OutputBaseFilename=Ponyta_Media_Player_v{#AppVersion}_Installer
Compression=lzma2/max
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequiredOverridesAllowed=dialog
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\Ponyta Media Player\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Ponyta Media Player"; Filename: "{app}\Ponyta Media Player.exe"
Name: "{group}\{cm:UninstallProgram,Ponyta Media Player}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Ponyta Media Player"; Filename: "{app}\Ponyta Media Player.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Ponyta Media Player.exe"; Description: "{cm:LaunchProgram,Ponyta Media Player}"; Flags: nowait postinstall skipifsilent
