Option Explicit
Dim shell, fso, projectDir, pythonw, stopper
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
projectDir = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
pythonw = projectDir & "\.venv\Scripts\pythonw.exe"
stopper = projectDir & "\app\stop_app.pyw"
shell.Run Chr(34) & pythonw & Chr(34) & " " & Chr(34) & stopper & Chr(34), 0, False
