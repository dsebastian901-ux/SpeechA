@echo off
setlocal
rem Actualizacion r80 sobre la instalacion existente. No instala Python ni
rem dependencias, no descarga modelos y conserva modelos/checkpoints/venv/
rem baseline/resultados/revisiones. La ventana queda abierta ante error.
set "PY="
if exist "%~dp0..\venv\Scripts\python.exe" set "PY=%~dp0..\venv\Scripts\python.exe"
if not defined PY if exist "%~dp0venv\Scripts\python.exe" set "PY=%~dp0venv\Scripts\python.exe"
if not defined PY (
  where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo BLOQUEADO: no se encontro Python. Use el venv ya validado de MRS.
  pause
  exit /b 3
)
echo Interprete: %PY%
%PY% "%~dp0actualizar_r80.py" %*
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" (
  echo.
  echo La actualizacion NO se anuncio como exitosa. Codigo de salida: %CODE%
  echo Revise el mensaje anterior; el respaldo, si se creo, quedo en respaldos_r80.
  pause
  exit /b %CODE%
)
echo.
echo Actualizacion r80 verificada.
pause
exit /b 0
