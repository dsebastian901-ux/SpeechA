@echo off
setlocal
rem Laboratorio Whisper: mismos audios, perfiles actual/calidad/rendimiento.
rem No descarga modelos, no toca checkpoints ni resultados previos.
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo BLOQUEADO: no se encontro Python para localizar la instalacion y su venv.
  pause
  exit /b 3
)
echo Interprete inicial, solo para localizar la instalacion y su venv: %PY%
%PY% "%~dp0laboratorio_whisper.py" %*
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" (
  echo.
  echo El laboratorio NO termino bien. Codigo de salida: %CODE%
  echo Revise el mensaje anterior; no se modifico la instalacion.
  pause
  exit /b %CODE%
)
echo.
echo Laboratorio Whisper terminado. Comparta solo RESUMEN_ANONIMIZADO.json.
pause
exit /b 0
