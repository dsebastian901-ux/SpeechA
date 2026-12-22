@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Bootstrap minimo: NO captura rutas ni construye argumentos.
rem La captura, normalizacion y validacion de rutas vive en
rem lanzar_r78.py (selector grafico o consola, argumentos estructurados).
rem Reutiliza el entorno validado por REPARAR_PREFLIGHT_R78.cmd.
set "BOOT="
py -3 --version >nul 2>nul && set "BOOT=py -3"
if not defined BOOT python --version >nul 2>nul && set "BOOT=python"
if not defined BOOT (
  echo No se encontro ningun Python bootstrap ^(py -3 ni python en PATH^).
  echo Ejecuta primero REPARAR_PREFLIGHT_R78.cmd.
  pause
  exit /b 3
)
%BOOT% -B -X utf8 iniciar23_r78.py %*
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
  echo Lanzador terminado correctamente ^(codigo 0^).
) else (
  echo Lanzador terminado con error ^(codigo %RC%^). Revisa el motivo
  echo exacto y el DIAGNOSTICO_LANZADOR_R78.json indicados arriba.
  echo No se declara exito del piloto sin procesar los audios.
)
pause
exit /b %RC%
