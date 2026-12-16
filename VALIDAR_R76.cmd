@echo off
setlocal DisableDelayedExpansion
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
set "VALIDATOR=%~dp0validacion\r76-continuidad-speech\validar.py"
set "PYEXE="
set "PYARGS="

rem Uso: doble clic. No pide rutas.
rem Detecta solo el directorio privado ya entrenado y reutiliza el entorno
rem Python r76 ya instalado (mrs-r76-venv-py312 si existe).
rem NO repite el entrenamiento, NO descarga MiniLM y NO genera instalador.
rem Genera informe_validacion_r76.json anonimizado en la carpeta privada.
rem Codigos: 3 = dependencias, 4 = archivo faltante, 5 = datos no validos.
rem La ventana se mantiene abierta al terminar o si ocurre un error.

if defined MRS_PYTHON if exist "%MRS_PYTHON%" set "PYEXE=%MRS_PYTHON%"
if not defined PYEXE (
  where py >nul 2>&1
  if not errorlevel 1 (
    set "PYEXE=py"
    set "PYARGS=-3"
  )
)
if not defined PYEXE (
  where python >nul 2>&1
  if not errorlevel 1 set "PYEXE=python"
)
if not defined PYEXE if defined VIRTUAL_ENV if exist "%VIRTUAL_ENV%\Scripts\python.exe" set "PYEXE=%VIRTUAL_ENV%\Scripts\python.exe"
if not defined PYEXE (
  echo [dependencias, codigo 3] No se encontro Python 3 local.
  echo Instale Python 3.12 x64 desde python.org y vuelva a ejecutar.
  set "CODE=3"
  goto :pause_exit
)

"%PYEXE%" %PYARGS% "%VALIDATOR%" %*
set "CODE=%ERRORLEVEL%"

echo.
if "%CODE%"=="0" echo Validacion r76 terminada. Comparta solo informe_validacion_r76.json de la carpeta privada.
if "%CODE%"=="3" echo Proceso detenido: faltan dependencias Python. Ejecute ENTRENAR_R76.cmd aceptando el venv r76; no es un error de archivos.
if "%CODE%"=="4" echo Proceso detenido: falta un archivo local entrenado. Revise el mensaje anterior; no se repitio el entrenamiento.
if "%CODE%"=="5" echo Proceso detenido: los datos o modelos no coinciden con lo esperado. Revise el mensaje anterior.
if not "%CODE%"=="0" if not "%CODE%"=="3" if not "%CODE%"=="4" if not "%CODE%"=="5" echo Proceso detenido con codigo %CODE%. No se subio ningun dato privado.

:pause_exit
echo.
if not defined MRS_R76_SIN_PAUSA pause
exit /b %CODE%
