; 灵枢 Windows 安装包（Inno Setup 6）
; 用法示例：
;   ISCC.exe /DMyAppVersion=0.5.0 packaging\windows\lingshu.iss
;
; 默认 PrivilegesRequired=lowest：按用户安装到 {autopf}\Lingshu，无需 UAC。
; PrivilegesRequiredOverridesAllowed=dialog：用户可选系统级安装。

#ifndef MyAppVersion
  #define MyAppVersion "0.5.0"
#endif

#define MyAppName "灵枢"
#define MyAppNameEn "Lingshu"
#define MyAppPublisher "灵枢"
#define MyAppExeName "Lingshu.exe"
#define MyAppURL "https://github.com/yangweijie963/lingshu"
[Setup]
AppId={{A7C3E9F1-2B4D-4E8A-9C1F-6D5E8A0B2C3D}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\{#MyAppNameEn}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; 按用户安装（无 UAC）；用户仍可通过对话框选择管理员/系统级安装
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\dist
OutputBaseFilename=Lingshu-Setup-{#MyAppVersion}-x64
SetupIconFile=..\..\src\lingshu\desktop_ui\lingshu.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; 卸载默认不动用户配置 ~/.lingshu
CloseApplications=yes
RestartApplications=no
VersionInfoVersion={#MyAppVersion}.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Setup
VersionInfoProductName={#MyAppName}

[Languages]
; 安装向导文案用英文（AppName 仍为「灵枢」）；避免 CI 缺少 ChineseSimplified.isl 时编译失败
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式（灵枢）"; GroupDescription: "附加图标："; Flags: checkedonce

[Files]
; PyInstaller onedir 输出
Source: "..\..\dist\Lingshu\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "启动 {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 仅清理安装目录残留；不删除 {%USERPROFILE%}\.lingshu
Type: filesandordirs; Name: "{app}\*"

[Code]
function InitializeUninstall(): Boolean;
begin
  Result := True;
  // 用户配置（配对码、会话等）保留在 %USERPROFILE%\.lingshu
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  DesktopLink: string;
  ExePath: string;
begin
  // 覆盖安装时刷新已有桌面快捷方式（Tasks:desktopicon 在 checkedonce 下默认不再勾选，不会更新 .lnk）
  if CurStep = ssPostInstall then
  begin
    DesktopLink := ExpandConstant('{autodesktop}\{#MyAppName}.lnk');
    ExePath := ExpandConstant('{app}\{#MyAppExeName}');
    if FileExists(DesktopLink) and FileExists(ExePath) then
    begin
      DeleteFile(DesktopLink);
      CreateShellLink(
        DesktopLink,
        '',
        ExePath,
        '',
        ExpandConstant('{app}'),
        ExePath,
        0,
        SW_SHOWNORMAL);
    end;
  end;
end;
