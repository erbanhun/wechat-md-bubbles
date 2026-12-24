' WeChat Markdown Bubbles - silent launcher (no console window)
' Keep this file ASCII-only: Windows Script Host reads .vbs as ANSI unless it has a BOM.
Option Explicit
Dim fso, sh, dir
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir
On Error Resume Next
sh.Run "pythonw.exe """ & dir & "\wechat_md.py""", 0, False
If Err.Number <> 0 Then
  Err.Clear
  sh.Run "py.exe -3w """ & dir & "\wechat_md.py""", 0, False
End If
If Err.Number <> 0 Then
  MsgBox "Cannot start: pythonw.exe / py.exe not found." & vbCrLf & _
         "Install Python 3.11 (add it to PATH), then run:" & vbCrLf & _
         "python -m pip install -r requirements.txt", vbExclamation, "WeChat MD Bubbles"
End If
