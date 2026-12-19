@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
echo MRS r78 - VALIDACION AISLADA WINDOWS 11 - SIN INSTALADOR
echo No se descargan ni entrenan modelos. No se actualiza su instalacion.
echo Use python.exe x64 de un entorno existente con las dependencias de MRS.
echo NO indique MRS.exe. Enter utiliza el lanzador py -3 existente.
set /p "PYTHON_MRS=Ruta completa de python.exe (sin comillas): "
if defined PYTHON_MRS (
  "%PYTHON_MRS%" -I -X utf8 -B "%~dp0validar.py"
) else (
  py -3 -I -X utf8 -B "%~dp0validar.py"
)
set "MRS_EXIT=%ERRORLEVEL%"
echo.
echo Codigo de salida: %MRS_EXIT% - 0: ejecucion comprobada; otro: revise el error.
echo Los resultados privados se conservan en EJECUCIONES junto a este archivo.
pause
exit /b %MRS_EXIT%
