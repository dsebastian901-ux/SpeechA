@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo MRS Speech Analytics - Validacion portable r78 (sin instalador)
echo No modifica la instalacion actual. Piloto unico: 23 audios.
echo Usa el mismo entorno validado por REPARAR_PREFLIGHT_R78.cmd,
echo revalidado en cada arranque. Sin estado COMPLETO no procesa audios.
echo.
set "BOOT="
py -3 --version >nul 2>nul && set "BOOT=py -3"
if not defined BOOT python --version >nul 2>nul && set "BOOT=python"
if not defined BOOT (
  echo No se encontro ningun Python bootstrap ^(py -3 ni python en PATH^).
  pause
  exit /b 3
)
%BOOT% validar_r78.py --preflight
if errorlevel 3 (
  echo.
  echo ESTADO DEGRADADO: no se procesa ningun audio.
  echo Ejecuta REPARAR_PREFLIGHT_R78.cmd: identifica todos los bloqueos
  echo en una sola ejecucion y deja el entorno validado para este inicio.
  pause
  exit /b 3
)
set /p AUDIOS=Ruta de audios, carpeta o ZIP:
set /p EXCEL=Excel opcional (Enter = sin Excel):
set /p MODALIDAD=Modalidad A, B, C o ABC [ABC]:
if "%MODALIDAD%"=="" set MODALIDAD=ABC
if "%EXCEL%"=="" (
  %BOOT% validar_r78.py --audios "%AUDIOS%" --modalidad %MODALIDAD% --salida evidencia_r78
) else (
  %BOOT% validar_r78.py --audios "%AUDIOS%" --excel "%EXCEL%" --modalidad %MODALIDAD% --salida evidencia_r78
)
echo.
echo Evidencia en evidencia_r78\EVIDENCIA_VALIDACION_R78.json
echo Si se interrumpe, vuelve a ejecutar: reanuda desde checkpoint.
pause
