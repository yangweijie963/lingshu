' Double-click launcher for Lingshu desktop (no console).
' Content is ASCII-only: Chinese Windows Script Host parses .vbs as system ANSI (GBK).
' Requires .venv with: pip install -e ".[desktop]"
Option Explicit

Dim fso, sh, root, pythonw, cmd, rc, title
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

' U+7075 U+67A2 = Lingshu brand characters (ASCII-safe source via ChrW)
title = ChrW(&H7075) & ChrW(&H67A2)

root = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = root & "\.venv\Scripts\pythonw.exe"

If Not fso.FileExists(pythonw) Then
  MsgBox "Missing .venv\Scripts\pythonw.exe" & vbCrLf & vbCrLf & _
         "Install per docs\windows-desktop.md first.", 16, title
  WScript.Quit 1
End If

' 0 = hide window; True = wait until app exits (server stops with the window)
cmd = """" & pythonw & """ -m lingshu desktop -w """ & root & """"
rc = sh.Run(cmd, 0, True)
WScript.Quit rc
