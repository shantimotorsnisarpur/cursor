@echo off
title AutoWheel to Turso Cloud Sync
cd /d "d:\Projects\autowheel-web"
echo ========================================================
echo   AutoWheel SQL Server -^> Turso Cloud Sync
echo   Company: SHANTI MOTORS
echo ========================================================
echo.
"C:\Users\psc\AppData\Local\Python\pythoncore-3.15-64\python.exe" "d:\Projects\autowheel-web\sync_from_sqlserver.py" --target turso
echo.
echo ========================================================
echo Sync finished.
echo ========================================================
pause
