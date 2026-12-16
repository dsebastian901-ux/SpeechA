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
rem   ENTRENAR_R76.cmd "C:\ruta\MRS_Corpus_Historico_Privado.zip" "C:\ruta\MiniLM"
rem   ENTRENAR_R76.cmd "C:\ruta\privada" "C:\ruta\MiniLM"
rem   ENTRENAR_R76.cmd "C:\ruta\MRS_Corpus_Historico_Privado.zip" "C:\ruta\MiniLM" "C:\MRS_privado"
rem Tambien puede arrastrar sobre este archivo el ZIP del corpus y la
rem carpeta MiniLM, en ese orden. Sin argumentos busca el ZIP y MiniLM en
rem Descargas, Documentos y Escritorio, y prepara solo el directorio
rem privado (particiones y anotaciones) fuera del repositorio.
rem No descarga MiniLM. El corpus y los pesos quedan fuera del repositorio.
rem Dependencias: detecta Python/arquitectura, elige el conjunto compatible
rem Windows x64 para ese Python y lo instala solo en un venv independiente
rem mrs-r76-venv-pyXX junto a la carpeta privada; no toca el Python del
rem sistema ni el programa operativo, y no reconstruye un corpus ya valido.
rem Codigos: 3 = dependencias, 4 = archivo faltante, 5 = datos no validos.
rem La ventana se mantiene abierta al terminar, tambien si responde N.

rem Arranque: cualquier Python 3.10-3.13 x64 sirve para el lanzador, que
rem detecta version/arquitectura y prefiere 3.12 para el venv r76.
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
if not defined PYEXE if exist "%~dp0.venv\Scripts\python.exe" set "PYEXE=%~dp0.venv\Scripts\python.exe"
if not defined PYEXE (
  echo [dependencias, codigo 3] No se encontro Python 3 local.
  echo Instale Python 3.12 x64 desde python.org y vuelva a ejecutar.
  set "CODE=3"
  goto :pause_exit
)

set "EXTRA="
if "%~1"=="" goto :args_done
if /i "%~x1"==".zip" (
  set "EXTRA=%EXTRA% --corpus-zip "%~1""
) else (
  set "EXTRA=%EXTRA% --privado "%~1""
)
if not "%~2"=="" set "EXTRA=%EXTRA% --minilm "%~2""
if not "%~3"=="" set "EXTRA=%EXTRA% --destino-restauracion "%~3""
:args_done

"%PYEXE%" %PYARGS% "%LAUNCHER%" %EXTRA%
set "CODE=%ERRORLEVEL%"
if "%CODE%"=="0" goto :done
if not "%CODE%"=="3" goto :done

rem Solo el codigo 3 es de dependencias: ahi si se ofrece instalar.
echo.
echo Faltan dependencias Python. El corpus ya reconstruido se conserva y
echo no se reconstruira; no es un error de archivos.
echo Se creara un entorno virtual independiente r76 y se verificara la
echo disponibilidad del conjunto compatible con su Python x64 antes de
echo instalar. No se tocara el Python del sistema ni el programa operativo.
set /p "ANSWER=Instalar las dependencias en el venv independiente r76? [S/N] "
if /i not "%ANSWER%"=="S" (
  echo.
  echo No se instalaron dependencias. El proceso no continuo.
  echo Vuelva a ejecutar y acepte para crear el venv independiente r76.
  set "CODE=3"
  goto :pause_exit
)
"%PYEXE%" %PYARGS% "%LAUNCHER%" %EXTRA% --instalar-dependencias
set "CODE=%ERRORLEVEL%"

:done
echo.
if "%CODE%"=="0" echo Proceso r76 terminado. Revise informe_r76.json en la carpeta privada.
if "%CODE%"=="4" echo Proceso detenido: falta un archivo local. Revise el mensaje anterior; no es un problema de dependencias.
if "%CODE%"=="5" echo Proceso detenido: los datos no coinciden con lo esperado. Revise el mensaje anterior.
if not "%CODE%"=="0" if not "%CODE%"=="4" if not "%CODE%"=="5" echo Proceso detenido con codigo %CODE%. No se subio ningun dato privado.

:pause_exit
echo.
if not defined MRS_R76_SIN_PAUSA pause
exit /b %CODE%
