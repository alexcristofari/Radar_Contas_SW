@echo off
cd /d "%~dp0"
set "PY=C:\Users\alexc\AppData\Local\Python\pythoncore-3.14-64\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" "%~dp0sw_market_floor.py" --pa-assisted --push-url http://192.168.15.49:8080
pause
