@echo off
setlocal
cd /d "%~dp0"
echo Diagnostico estructural r76/r77 - MRS Speech Analytics
echo No repite el entrenamiento ni descarga MiniLM.
echo Solo usa VALIDATION para diagnostico; RESERVED_TEST no se usa para ajustar.
echo.
set "PY="
if exist "%USERPROFILE%\Documents\mrs-r76-venv-py312\Scripts\python.exe" set "PY=%USERPROFILE%\Documents\mrs-r76-venv-py312\Scripts\python.exe"
if not defined PY py -3.12 --version >nul 2>nul && set "PY=py -3.12"
if not defined PY set "PY=python"
%PY% "%~dp0validacion\r76-continuidad-speech\diagnostico.py" %*
set "CODE=%ERRORLEVEL%"
echo.
if "%CODE%"=="0" (
  echo Diagnostico terminado. Comparta solo informe_diagnostico_r76.json de la carpeta privada.
) else (
  echo Diagnostico detenido con codigo %CODE%. La ventana queda abierta para leer el error.
)
if not "%MRS_R76_SIN_PAUSA%"=="1" pause
exit /b %CODE%
