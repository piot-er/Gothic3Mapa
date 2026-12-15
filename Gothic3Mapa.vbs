' Uruchamia mape Gothic 3 jako okno aplikacji (bez konsoli)
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = base
sh.Run "pythonw """ & base & "\server.py""", 0, False
WScript.Sleep 800
edge = sh.ExpandEnvironmentStrings("%ProgramFiles(x86)%") & "\Microsoft\Edge\Application\msedge.exe"
If Not fso.FileExists(edge) Then edge = sh.ExpandEnvironmentStrings("%ProgramFiles%") & "\Microsoft\Edge\Application\msedge.exe"
profile = base & "\.okno"
sh.Run """" & edge & """ --app=http://127.0.0.1:47333/ --user-data-dir=""" & profile & """ --window-size=1500,950 --no-first-run", 1, False
