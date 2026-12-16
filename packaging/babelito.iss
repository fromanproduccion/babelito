; Instalador de Babelito para Windows (sin necesidad de Python)
#define MyAppName "Babelito"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "fromanproduccion"
#define MyAppURL "https://github.com/fromanproduccion/babelito"
#define MyAppExeName "Babelito.exe"

[Setup]
AppId={{8D6D8C2B-4E93-4F27-9A84-2C6F71C0B101}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
DefaultDirName={localappdata}\Babelito
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Babelito-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
LicenseFile=..\LICENSE

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
; Ejecutable y dependencias empaquetadas por PyInstaller (--onedir)
Source: "..\dist\Babelito\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Extensión Lua instalada directamente en la carpeta de extensiones de VLC
Source: "..\vlc_extension\babelito.lua"; DestDir: "{userappdata}\vlc\lua\extensions"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Desinstalar {#MyAppName}"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Iniciar Babelito ahora"; Flags: nowait postinstall skipifsilent
