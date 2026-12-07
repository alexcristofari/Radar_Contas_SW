@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1

echo ==================================================
echo   ATIVACAO UNICA DO AUTO-DEPLOY (GITOPS 24/7)
echo ==================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$base = (Get-Location).Path; " ^
  "$vbs = Join-Path $base 'rodar_radar_oculto.vbs'; " ^
  "$action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('\"' + $vbs + '\" autodeploy') -WorkingDirectory $base; " ^
  "$t1 = New-ScheduledTaskTrigger -AtLogOn; " ^
  "$t2 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5); " ^
  "$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew; " ^
  "$userId = \"$env:USERDOMAIN\$env:USERNAME\"; " ^
  "$principal = New-ScheduledTaskPrincipal -UserId $userId -LogonType Interactive -RunLevel Limited; " ^
  "Register-ScheduledTask -TaskName 'RadarSW_AutoDeploy' -Action $action -Trigger @($t1, $t2) -Settings $settings -Principal $principal -Description 'GitOps pull automatico + reload seletivo do Radar SW a cada 5 minutos' -Force | Out-Null; " ^
  "Write-Host '[OK] Tarefa RadarSW_AutoDeploy registrada (a cada 5 min + logon).'"

if errorlevel 1 (
    echo [ERRO] Nao foi possivel registrar RadarSW_AutoDeploy.
    pause
    exit /b 1
)

echo.
echo Aplicando limpeza one-shot, regenerando HTML/Excel e reiniciando servicos...
set "PY_EXE=C:\Program Files\Python313\python.exe"
if not exist "%PY_EXE%" set "PY_EXE=python"
"%PY_EXE%" sw_autodeploy.py --force-export --restart-all --trigger setup

echo.
powershell -NoProfile -Command "Get-ScheduledTask -TaskName 'RadarSW_*' -ErrorAction SilentlyContinue | ForEach-Object { $i = Get-ScheduledTaskInfo $_; [PSCustomObject]@{ Tarefa=$_.TaskName; Estado=$_.State; UltimaExec=$i.LastRunTime; Resultado=$i.LastTaskResult; ProximaExec=$i.NextRunTime } } | Format-Table -AutoSize"
echo.
powershell -NoProfile -Command "try { $r = Invoke-RestMethod 'http://127.0.0.1:8080/status' -TimeoutSec 5; $r | ConvertTo-Json -Depth 4 } catch { Write-Host '[AVISO] Nao consegui ler http://127.0.0.1:8080/status ainda.' }"
echo.
echo Pronto! A partir de agora o notebook atualiza sozinho apos cada git push.
pause
