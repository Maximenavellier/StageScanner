# Installe une tâche planifiée Windows exécutée tous les jours à 18h00
$ErrorActionPreference = "Stop"

$TaskName = "StageDataAnalystScanner_18h"
$ScriptPath = Join-Path $PSScriptRoot "run_daily.ps1"

$Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$ScriptPath`""
$Trigger = New-ScheduledTaskTrigger -Daily -At "18:00"
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Description "Scan quotidien (18h00) des stages Data Analyst 3 mois (Mai-Juillet 2027) + sync Google Sheets + alerte Gmail." -Force

Write-Host "Tâche planifiée '$TaskName' installée (tous les jours à 18h00)."
Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName, State
