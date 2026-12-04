@echo off
chcp 65001 >nul
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo Solicitando permissao de Administrador para liberar a porta 8080 apenas na rede local...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)
echo Liberando porta TCP 8080 somente para a rede Wi-Fi local (LocalSubnet)...
netsh advfirewall firewall delete rule name="Radar Contas SW Web (8080)" >nul 2>&1
netsh advfirewall firewall add rule name="Radar Contas SW Web (8080)" dir=in action=allow protocol=TCP localport=8080 remoteip=LocalSubnet profile=any
if %errorlevel% equ 0 (
    echo.
    echo OK! Porta 8080 liberada na rede local.
    powershell -NoProfile -Command "$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -notmatch 'Loopback|vEthernet' -and $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1 -ExpandProperty IPAddress); Write-Host ('Agora voce pode abrir no PC principal ou celular: http://' + $ip + ':8080/radar_sw.html')"
) else (
    echo ERRO ao configurar o Firewall.
)
echo.
pause
