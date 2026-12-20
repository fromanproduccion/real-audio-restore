; Instalador de Real Audio Restore para Windows (sin necesidad de instalar Python)
#define MyAppName "Real Audio Restore"
#define MyAppVersion "0.1.0"
#define MyAppPublisher "fromanproduccion"
#define MyAppExeName "Real Audio Restore.exe"

[Setup]
AppId={{8F2A91C4-6B3E-4D1A-9C5F-2E7B8A40D109}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\RealAudioRestore
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=RealAudioRestore-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"; GroupDescription: "Iconos adicionales:"

[Files]
Source: "..\dist\Real Audio Restore\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Desinstalar {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir Real Audio Restore ahora"; Flags: nowait postinstall skipifsilent
