#define MyAppName "Dorinha"
#ifndef MyAppVersion
  #error Use build.ps1 to set MyAppVersion
#endif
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
; Atualização pelo botão: o instalador fecha a Dorinha se ela ainda estiver aberta.
CloseApplications=force
RestartApplications=no
[InstallDelete]
; Atualização limpa: arquivos internos da versão anterior não se misturam aos novos.
; Demandas, modelos (%LOCALAPPDATA%\Dorinha) e chaves ficam fora desta pasta.
Type: filesandordirs; Name: "{app}\_internal"
[Files]
Source: "dist\Dorinha\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Dorinha"; Filename: "{app}\Dorinha.exe"; IconFilename: "{app}\Dorinha.exe"; AppUserModelID: "Dorinha.Transcricao"
Name: "{autodesktop}\Dorinha"; Filename: "{app}\Dorinha.exe"; IconFilename: "{app}\Dorinha.exe"; AppUserModelID: "Dorinha.Transcricao"; Tasks: desktopicon
[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; Flags: unchecked
[Run]
Filename: "{app}\Dorinha.exe"; Description: "Abrir Dorinha"; Flags: nowait postinstall skipifsilent
; Modo silencioso (atualização pelo botão): abre a Dorinha de novo ao terminar. /NORUN=1 evita (testes).
Filename: "{app}\Dorinha.exe"; Flags: nowait; Check: ShouldRelaunch
[Code]
function ShouldRelaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:NORUN|0}') <> '1');
end;

