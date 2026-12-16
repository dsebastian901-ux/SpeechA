@echo off
setlocal DisableDelayedExpansion
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
set "LAUNCHER=%~dp0validacion\r76-continuidad-speech\lanzador.py"
set "PYEXE="
set "PYARGS="

rem Uso:
rem   ENTRENAR_R76.cmd
rem   ENTRENAR_R76.cmd "C:\ruta\privada" "C:\ruta\MiniLM"
rem   Arrastrar sobre este archivo, en ese orden, la carpeta privada y MiniLM.
rem No descarga MiniLM. El corpus y los pesos quedan fuera del repositorio.

if defined MRS_PYTHON if exist "%MRS_PYTHON%" set "PYEXE=%MRS_PYTHON%"
if not defined PYEXE if defined VIRTUAL_ENV if exist "%VIRTUAL_ENV%\Scripts\python.exe" set "PYEXE=%VIRTUAL_ENV%\Scripts\python.exe"
if not defined PYEXE if exist "%~dp0.venv\Scripts\python.exe" set "PYEXE=%~dp0.venv\Scripts\python.exe"
if not defined PYEXE if exist "%~dp0venv\Scripts\python.exe" set "PYEXE=%~dp0venv\Scripts\python.exe"
if not defined PYEXE (
  where python >nul 2>&1
  if not errorlevel 1 set "PYEXE=python"
)
if not defined PYEXE (
  where py >nul 2>&1
  if not errorlevel 1 (
    set "PYEXE=py"
    set "PYARGS=-3"
  )
)
if not defined PYEXE (
  echo No se encontro Python 3 local. Instale Python 3.11 o 3.12 x64 o active el entorno MRS.
  pause
  exit /b 2
)

set "EXTRA="
if not "%~1"=="" set "EXTRA=%EXTRA% --privado "%~1""
if not "%~2"=="" set "EXTRA=%EXTRA% --minilm "%~2""

"%PYEXE%" %PYARGS% "%LAUNCHER%" %EXTRA%
if not errorlevel 2 goto :done
echo.
echo Faltan dependencias o un activo local. Revise el mensaje anterior.
set /p "ANSWER=Intentar instalar solo las dependencias Python fijadas? [S/N] "
if /i not "%ANSWER%"=="S" goto :fail
"%PYEXE%" %PYARGS% "%LAUNCHER%" %EXTRA% --instalar-dependencias
goto :done

:fail
pause
exit /b 2

:done
set "CODE=%ERRORLEVEL%"
echo.
if "%CODE%"=="0" echo Proceso r76 terminado. Revise informe_r76.json en la carpeta privada.
if not "%CODE%"=="0" echo Proceso detenido con codigo %CODE%. No se subio ningun dato privado.
pause
exit /b %CODE%
