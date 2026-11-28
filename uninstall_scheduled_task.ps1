# Uninstall Windows Scheduled Task for AutoWheel -> Turso Cloud Sync

$TaskName = "AutoWheel_Turso_Sync"
Write-Host "Removing Scheduled Task: $TaskName..."
cmd /c "schtasks /delete /tn `"$TaskName`" /f"
Write-Host "Task $TaskName removed."
