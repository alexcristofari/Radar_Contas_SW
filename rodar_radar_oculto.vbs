Option Explicit
Dim shell, fso, baseDir, mode, psScript, cmd
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
mode = "wpp"
If WScript.Arguments.Count > 0 Then
    mode = WScript.Arguments(0)
End If
psScript = baseDir & "\rodar_radar_247.ps1"
cmd = "powershell.exe -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File """ & psScript & """ -Mode " & mode
shell.Run cmd, 0, True
