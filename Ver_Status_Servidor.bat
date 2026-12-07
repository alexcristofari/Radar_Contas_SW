@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ==================================================
echo   STATUS DO SERVIDOR 24/7 - RADAR DE CONTAS SW
echo ==================================================
echo.
powershell -NoProfile -Command "$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -notmatch 'Loopback|vEthernet' -and $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1 -ExpandProperty IPAddress); Write-Host ('Painel na rede: http://' + $ip + ':8080/radar_sw.html'); Write-Host ('Download Excel: http://' + $ip + ':8080/excel'); Write-Host ('Status JSON:    http://' + $ip + ':8080/status')"
echo.
powershell -NoProfile -Command "Get-ScheduledTask -TaskName 'RadarSW_*' -ErrorAction SilentlyContinue | ForEach-Object { $i = Get-ScheduledTaskInfo $_; [PSCustomObject]@{ Tarefa=$_.TaskName; Estado=$_.State; UltimaExec=$i.LastRunTime; Resultado=$i.LastTaskResult; ProximaExec=$i.NextRunTime } } | Format-Table -AutoSize"
echo --- Ultimas 15 linhas: WhatsApp ---
powershell -NoProfile -Command "if (Test-Path 'dados\logs\radar_wpp.log') { Get-Content 'dados\logs\radar_wpp.log' -Tail 15 } else { Write-Host '(Sem log ainda)' }"
echo.
echo --- Ultimas 15 linhas: Facebook ---
powershell -NoProfile -Command "if (Test-Path 'dados\logs\radar_fb.log') { Get-Content 'dados\logs\radar_fb.log' -Tail 15 } else { Write-Host '(Sem log ainda)' }"
echo.
echo --- Ultimas 10 linhas: Watchdog ---
powershell -NoProfile -Command "if (Test-Path 'dados\logs\radar_watchdog.log') { Get-Content 'dados\logs\radar_watchdog.log' -Tail 10 } else { Write-Host '(Sem log ainda)' }"
echo.
echo --- Ultimas 10 linhas: AutoDeploy ---
powershell -NoProfile -Command "if (Test-Path 'dados\logs\radar_autodeploy.log') { Get-Content 'dados\logs\radar_autodeploy.log' -Tail 10 } else { Write-Host '(Sem log ainda)' }"
echo.
pause
