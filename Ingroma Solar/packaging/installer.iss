; Instalador Windows (Inno Setup) para Ingroma Solar (Etapa 12).
;
; Requiere Inno Setup 6 (gratuito): https://jrsoftware.org/isinfo.php
; Compilar DESPUES de generar dist/IngromaSolar con PyInstaller:
;   ISCC packaging\installer.iss
;
; El instalador resultante queda en packaging\dist_installer\.

#define MyAppName "Ingroma Solar"
#define MyAppVersion "0.1.0"
#define MyAppPublisher "Ingroma Solar"
#define MyAppExeName "IngromaSolar.exe"

[Setup]
AppId={{7C6B7E2A-6F52-4B54-9F0B-1E9E1B6D2F01}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
OutputDir=dist_installer
OutputBaseFilename=IngromaSolar-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el Escritorio"; GroupDescription: "Accesos directos adicionales:"; Flags: unchecked

[Files]
Source: "..\dist\IngromaSolar\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Desinstalar {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Ejecutar {#MyAppName}"; Flags: nowait postinstall skipifsilent
