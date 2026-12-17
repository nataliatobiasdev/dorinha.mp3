#define MyAppName "Dorinha"
#define MyAppVersion "0.2.1"
[Setup]
AppId={{4D3F2D06-96C3-4D81-89EC-AB8A668740AA}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={localappdata}\Programs\Dorinha
DefaultGroupName=Dorinha
PrivilegesRequired=lowest
OutputDir=installer-output
OutputBaseFilename=Dorinha-Instalador
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=dorinha_ui\assets\app-icon.ico
UninstallDisplayIcon={app}\Dorinha.exe
[Files]
Source: "dist\Dorinha\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Dorinha"; Filename: "{app}\Dorinha.exe"
Name: "{autodesktop}\Dorinha"; Filename: "{app}\Dorinha.exe"; Tasks: desktopicon
[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; Flags: unchecked
[Run]
Filename: "{app}\Dorinha.exe"; Description: "Abrir Dorinha"; Flags: nowait postinstall skipifsilent

