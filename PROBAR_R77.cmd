@echo off
setlocal
cd /d "%~dp0"
echo Prueba operativa r77 - MRS Speech Analytics
echo Seleccione audios (carpeta o ZIP), Excel operativo y modelo Whisper.
echo No repite el entrenamiento, no descarga modelos y no modifica el programa operativo.
echo.
set "PY="
if exist "%USERPROFILE%\Documents\mrs-r76-venv-py312\Scripts\python.exe" set "PY=%USERPROFILE%\Documents\mrs-r76-venv-py312\Scripts\python.exe"
if not defined PY py -3.12 --version >nul 2>nul && set "PY=py -3.12"
if not defined PY set "PY=python"
%PY% "%~dp0validacion\r76-continuidad-speech\prueba_r77.py" %*
set "CODE=%ERRORLEVEL%"
echo.
if "%CODE%"=="0" (
  echo Prueba terminada. Comparta solo informe_prueba_r77.json de la carpeta privada.
  echo El Excel de revision humana ciega queda en la carpeta privada.
) else (
  echo Prueba detenida con codigo %CODE%. La ventana queda abierta para leer el error.
)
if not "%MRS_R76_SIN_PAUSA%"=="1" pause
exit /b %CODE%
