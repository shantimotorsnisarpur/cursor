Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "d:\Projects\autowheel-web"
WshShell.Run """C:\Users\psc\AppData\Local\Python\pythoncore-3.15-64\pythonw.exe"" ""d:\Projects\autowheel-web\sync_runner.py""", 0, False
