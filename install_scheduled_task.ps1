# Install Windows Scheduled Task for AutoWheel -> Turso Cloud Sync
# Runs hourly in the background without any console popup.

$TaskName = "AutoWheel_Turso_Sync"
$VbsPath = "d:\Projects\autowheel-web\run_sync.vbs"

Write-Host "Creating Scheduled Task: $TaskName (runs every 1 hour)..."
$cmd = "schtasks /create /tn `"$TaskName`" /tr `"wscript.exe $VbsPath`" /sc HOURLY /mo 1 /f"
cmd /c $cmd

Write-Host ""
schtasks /query /tn "$TaskName" /fo LIST
