' WeChat Markdown Bubbles - silent launcher (no console window)
' Keep this file ASCII-only: Windows Script Host reads .vbs as ANSI unless it has a BOM.
Option Explicit

Dim fso, sh, dir, probeCode
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir

On Error Resume Next
sh.Environment("PROCESS").Remove("PYTHONHOME")
sh.Environment("PROCESS").Remove("PYTHONPATH")
On Error GoTo 0

' Probe real imports first: PATH may resolve pythonw.exe to another Python without dependencies.
probeCode = "-c ""import playwright, pystray, uiautomation, markdown_it, PIL"""

Function CanRun(probeCmd)
  Dim rc
  On Error Resume Next
  Err.Clear
  rc = sh.Run(probeCmd & " " & probeCode, 0, True)
  CanRun = (Err.Number = 0 And rc = 0)
  On Error GoTo 0
End Function

Dim launched
launched = False
On Error Resume Next

' 1. Bundled portable runtime next to this script (green zip package)
If fso.FileExists(dir & "\pythonw.exe") And fso.FileExists(dir & "\python.exe") Then
  If CanRun("""" & dir & "\python.exe""") Then
    Err.Clear
    sh.Run """" & dir & "\pythonw.exe"" """ & dir & "\wechat_md.py""", 0, False
    launched = (Err.Number = 0)
  End If
End If

' 2. Dev machine Python 3.11 via py launcher, then PATH python
If (Not launched) And CanRun("py.exe -3.11") Then
  Err.Clear
  sh.Run "pyw.exe -3.11 """ & dir & "\wechat_md.py""", 0, False
  launched = (Err.Number = 0)
End If

If (Not launched) And CanRun("python.exe") Then
  Err.Clear
  sh.Run "pythonw.exe """ & dir & "\wechat_md.py""", 0, False
  launched = (Err.Number = 0)
End If

On Error GoTo 0

If Not launched Then
  MsgBox "No usable Python found with required dependencies." & vbCrLf & _
         "Tried: bundled runtime, py -3.11, then python on PATH." & vbCrLf & _
         "Install dependencies for Python 3.11 first:" & vbCrLf & _
         "  py -3.11 -m pip install -r requirements.txt" & vbCrLf & _
         "Project folder: " & dir, vbExclamation, "WeChat MD Bubbles"
End If
