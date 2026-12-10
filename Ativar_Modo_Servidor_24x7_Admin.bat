@echo off
chcp 65001 >nul
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo AVISO: Este script precisa ser executado como Administrador.
    echo Solicitando elevacao UAC...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo Configurando plano de energia atual na tomada para Modo Servidor 24/7...
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
if %errorlevel% neq 0 goto :erro
powercfg /change standby-timeout-ac 0
if %errorlevel% neq 0 goto :erro
powercfg /change hibernate-timeout-ac 0
if %errorlevel% neq 0 goto :erro
powercfg /setacvalueindex SCHEME_CURRENT 19cbb8fa-5279-450e-9fac-8a3d5fedd0c1 12bbebe6-58d6-4636-95bb-3217ef867c1a 0
if %errorlevel% neq 0 goto :erro
powercfg /setactive SCHEME_CURRENT
if %errorlevel% neq 0 goto :erro

echo.
echo OK! Notebook configurado na tomada:
echo   - Fechar a tampa: Nada a fazer (0)
echo   - Suspender / Hibernar: Nunca (0)
echo   - Wi-Fi: Desempenho Maximo (0)
echo   (O monitor continua podendo desligar normalmente.)
echo.
pause
exit /b 0

:erro
echo.
echo ERRO: Nao foi possivel aplicar todas as configuracoes de energia (execute como Administrador).
pause
exit /b 1
