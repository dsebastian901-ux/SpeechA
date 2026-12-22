@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo MRS Speech Analytics - Reparador unico del entorno y preflight r78
echo En una sola ejecucion: localiza y prueba los entornos virtuales previos
echo (r76-py312 y variantes), importa todas las dependencias de ambos
echo motores, localiza MiniLM/cabeza ONNX y Whisper small/medium con hashes,
echo reutiliza dependencias existentes sin reinstalarlas y prueba inferencia
echo real. No descarga modelos, no sobrescribe instalaciones, no procesa audios.
echo El Python inicial solo es bootstrap: el trabajo corre en el entorno
echo validado, el mismo que usara INICIAR_VALIDACION_R78.cmd.
echo.
set "BOOT="
py -3 --version >nul 2>nul && set "BOOT=py -3"
if not defined BOOT python --version >nul 2>nul && set "BOOT=python"
if not defined BOOT (
  echo No se encontro ningun Python bootstrap ^(py -3 ni python en PATH^).
  echo Instala Python 3.12 x64 o verifica el venv r76; no se proceso nada.
  pause
  exit /b 3
)
%BOOT% -B -X utf8 reparar_preflight_r78.py %*
set CODIGO=%ERRORLEVEL%
echo.
if "%CODIGO%"=="0" (
  echo El verificador termino con salida 0. Esto por si solo NO acredita inferencia.
  echo Solo es valido el estado y recibo emitidos por Python en esta ejecucion.
  echo Siguiente paso: INICIAR_VALIDACION_R78.cmd para el piloto de 23.
) else (
  echo ESTADO DEGRADADO: no continuar con los 23 audios.
  echo Todos los bloqueos estan en INFORME_REPARACION_PREFLIGHT_R78.json
)
pause
exit /b %CODIGO%
