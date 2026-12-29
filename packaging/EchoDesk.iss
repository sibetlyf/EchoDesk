#define AppVersion "1.23.0"
[Setup]
AppId=EchoDesk-x64
AppName=回声 EchoDesk
AppVersion={#AppVersion}
AppPublisher=EchoDesk
DefaultDirName={localappdata}\Programs\EchoDesk-x64
DefaultGroupName=回声 EchoDesk
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern dynamic
DisableDirPage=no
UsePreviousAppDir=yes
DisableProgramGroupPage=yes
AllowNoIcons=yes
DisableWelcomePage=no
UninstallDisplayIcon={app}\EchoDesk.exe
OutputDir=..\release
OutputBaseFilename=EchoDesk-Setup-{#AppVersion}-x64
Compression=lzma2/fast
SolidCompression=yes
CloseApplications=yes
RestartApplications=no
AllowUNCPath=no
AllowRootDirectory=no
SetupLogging=no

[Languages]
Name: "zh"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "快捷方式"

[Files]
Source: "..\dist\EchoDesk\EchoDesk.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\EchoDesk\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\回声 EchoDesk"; Filename: "{app}\EchoDesk.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\回声 EchoDesk"; Filename: "{app}\EchoDesk.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\EchoDesk.exe"; Description: "启动回声 EchoDesk"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent

[Code]
const
  RegPath = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\EchoDesk-x64';

function InitializeSetup(): Boolean;
begin
  Result := not RegKeyExists(HKCU, RegPath);
  if not Result then
    MsgBox('检测到旧版安装器。请退出托盘，在 Windows 已安装的应用中卸载旧版，再运行此向导。会议、笔记和模型会保留。', mbInformation, MB_OK);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Dir, Previous, DataDir: String;
  Entry: TFindRec;
begin
  Result := '';
  Dir := AddBackslash(ExpandConstant('{app}'));
  DataDir := AddBackslash(ExpandConstant('{localappdata}\EchoDesk'));
  if Pos(Lowercase(DataDir), Lowercase(Dir)) = 1 then
    Result := '请选择会议资料目录以外的独立文件夹。'
  else if RegQueryStringValue(HKCU, RegPath + '_is1', 'InstallLocation', Previous) then begin
    if CompareText(AddBackslash(Previous), Dir) <> 0 then
      Result := '更换安装位置前，请先卸载原程序。会议、笔记和模型会保留。';
  end else if FindFirst(Dir + '*', Entry) then begin
    try
      repeat
        if (Entry.Name <> '.') and (Entry.Name <> '..') then begin
          Result := '目标目录已有文件。请选择空文件夹或新建独立目录。';
          Break;
        end;
      until not FindNext(Entry);
    finally
      FindClose(Entry);
    end;
  end;
end;
