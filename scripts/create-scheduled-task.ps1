# Gold Digger Bot - Create Windows Scheduled Task
# Run this script in PowerShell as Administrator
# This will make the bot start automatically when Windows starts

Write-Host "Creating scheduled task for Gold Digger Bot..." -ForegroundColor Cyan

$TaskName = "GoldDiggerBot"
$BotPath = "C:\GoldDigger\bot"
$PythonPath = "$BotPath\venv\Scripts\python.exe"
$ScriptPath = "$BotPath\run.py"

# Remove existing task if it exists
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue

# Create the action
$Action = New-ScheduledTaskAction -Execute $PythonPath -Argument $ScriptPath -WorkingDirectory $BotPath

# Create the trigger (at system startup)
$Trigger = New-ScheduledTaskTrigger -AtStartup

# Create the principal (run as Administrator)
$Principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest

# Create settings
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

# Register the task
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Description "Gold Digger Trading Bot - Auto-start on system boot"

Write-Host ""
Write-Host "Scheduled task created successfully!" -ForegroundColor Green
Write-Host ""
Write-Host "The bot will now start automatically when Windows boots." -ForegroundColor Yellow
Write-Host ""
Write-Host "To manage the task:" -ForegroundColor Cyan
Write-Host "  Start:   Start-ScheduledTask -TaskName '$TaskName'" -ForegroundColor Gray
Write-Host "  Stop:    Stop-ScheduledTask -TaskName '$TaskName'" -ForegroundColor Gray
Write-Host "  Status:  Get-ScheduledTask -TaskName '$TaskName'" -ForegroundColor Gray
Write-Host "  Remove:  Unregister-ScheduledTask -TaskName '$TaskName'" -ForegroundColor Gray
Write-Host ""
