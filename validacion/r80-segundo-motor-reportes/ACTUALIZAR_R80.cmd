@echo off
setlocal
rem Actualizacion r80 sobre la instalacion existente. No instala Python ni
rem dependencias, no descarga modelos y conserva modelos/checkpoints/venv/
rem baseline/resultados/revisiones. La ventana queda abierta al terminar.
rem Este lanzador solo arranca actualizar_r80.py con un Python inicial;
rem ese programa autolocaliza la instalacion existente, localiza el venv
rem ya validado junto a ella y se re-ejecuta con ese interprete.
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
  echo No se actualizo nada. Motivo: no se encontro ningun Python para
  echo arrancar el actualizador. Siguiente accion: verifique que el venv
  echo ya validado de MRS exista junto a la instalacion y vuelva a ejecutar.
  pause
  exit /b 3
)
echo Interprete inicial, solo para localizar la instalacion y su venv: %PY%
%PY% "%~dp0actualizar_r80.py" %*
set "CODE=%ERRORLEVEL%"
echo.
if "%CODE%"=="0" echo Actualizacion r80 verificada.
if "%CODE%"=="2" echo Cancelado o ruta invalida. No se escribio nada.
if "%CODE%"=="3" echo Bloqueado en la verificacion previa. No se escribio nada; revise el motivo anterior.
if "%CODE%"=="4" echo Terminado con estado degradado declarado; revise el mensaje anterior antes de procesar.
if "%CODE%"=="5" echo La actualizacion fallo al aplicar; el respaldo para revertir quedo en respaldos_r80.
if not "%CODE%"=="0" if not "%CODE%"=="2" if not "%CODE%"=="3" if not "%CODE%"=="4" if not "%CODE%"=="5" echo Termino con codigo %CODE%; revise el mensaje anterior.
pause
exit /b %CODE%
