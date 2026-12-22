@echo off
setlocal
cd /d "%~dp0"
py -3 -I -X utf8 -B identificacion_paquete.py
pause
