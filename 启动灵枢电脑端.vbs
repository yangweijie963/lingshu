' 双击启动灵枢电脑端（无控制台黑窗）。
' 依赖：仓库根目录下已有 .venv，并已 pip install -e ".[desktop]"
Option Explicit

Dim fso, sh, root, pythonw, cmd, rc
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

root = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = root & "\.venv\Scripts\pythonw.exe"

If Not fso.FileExists(pythonw) Then
  MsgBox "未找到 .venv\Scripts\pythonw.exe。" & vbCrLf & vbCrLf & _
         "请先按 docs\windows-desktop.md 在本目录完成安装。", 16, "灵枢"
  WScript.Quit 1
End If

' 0 = 隐藏窗口；True = 等进程结束（关闭应用窗口后服务一并退出）
cmd = """" & pythonw & """ -m lingshu desktop -w """ & root & """"
rc = sh.Run(cmd, 0, True)
WScript.Quit rc
