@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
echo MRS r78 - REGISTRO EXPLICITO DE BASELINE NUEVA
 echo No crea un manifiesto historico y no modifica sus modelos.
echo Paso 1: propuesta. Paso 2: aprobacion humana separada tras revision.
set /p "PYTHON_MRS=Ruta de python.exe x64 compatible, sin comillas (Enter: py -3): "
if defined PYTHON_MRS (
  "%PYTHON_MRS%" -I -X utf8 -B "%~dp0baseline.py"
) else (
  py -3 -I -X utf8 -B "%~dp0baseline.py"
)
set "MRS_EXIT=%ERRORLEVEL%"
echo Codigo de salida: %MRS_EXIT%
pause
exit /b %MRS_EXIT%
