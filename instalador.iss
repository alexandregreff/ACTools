; Gera dist\ACTools-Instalador-1.0.0.exe a partir de dist\ACTools (veja gerar.bat)
#define Versao "1.0.0"

[Setup]
AppId={{7C2B5E0B-3F0D-4B52-9C1E-AC7001500001}
AppName=ACTools
AppVersion={#Versao}
AppVerName=ACTools {#Versao}
AppPublisher=Alexandre Greff
AppPublisherURL=https://github.com/alexandregreff/ACTools
VersionInfoVersion={#Versao}
DefaultDirName={autopf}\ACTools
DisableProgramGroupPage=yes
DisableDirPage=yes
; instala só para o usuário atual: não pede senha de administrador
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=dist
OutputBaseFilename=ACTools-Instalador-{#Versao}
SetupIconFile=web\icon.ico
UninstallDisplayIcon={app}\ACTools.exe
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; ao atualizar, não deixa bibliotecas da versão anterior
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\ACTools\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\ACTools"; Filename: "{app}\ACTools.exe"; AppUserModelID: "ACTools"
Name: "{autodesktop}\ACTools"; Filename: "{app}\ACTools.exe"; AppUserModelID: "ACTools"; Tasks: desktopicon

[Run]
Filename: "{app}\ACTools.exe"; Description: "{cm:LaunchProgram,ACTools}"; Flags: nowait postinstall skipifsilent

; os dados ficam em %LOCALAPPDATA%\ACTools e não são apagados ao desinstalar

[Code]
const
  WebView = 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

function TemWebView2: Boolean;
var
  V: String;
begin
  Result := (RegQueryStringValue(HKLM32, 'SOFTWARE\' + WebView, 'pv', V) or
    RegQueryStringValue(HKCU, 'Software\' + WebView, 'pv', V)) and (V <> '') and (V <> '0.0.0.0');
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Erro: Integer;
begin
  if (CurStep = ssPostInstall) and not TemWebView2 then
    if SuppressibleMsgBox('O ACTools precisa do Microsoft Edge WebView2, que não está neste computador.' + #13#10 +
      'Abrir a página da Microsoft para baixar?', mbConfirmation, MB_YESNO, IDNO) = IDYES then
      ShellExec('open', 'https://developer.microsoft.com/microsoft-edge/webview2/', '', '', SW_SHOW, ewNoWait, Erro);
end;
