@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo MRS Speech Analytics - Validacion portable r78 (sin instalador)
echo No modifica la instalacion actual. Piloto unico: 23 audios.
echo.
echo Verificaciones previas automaticas (dependencias, Whisper, MiniLM, ONNX)...
py -3 validar_r78.py --preflight
if errorlevel 3 (
  echo.
  echo ESTADO DEGRADADO: faltan dependencias o pesos ONNX verificados.
  echo Revisa la lista anterior. Sin pesos, el segundo motor NO interpreta.
  set /p SEGUIR=Continuar de todos modos en DEGRADADO? [S/N]:
  if /I not "%SEGUIR%"=="S" ( echo Detenido antes de procesar audios. & pause & exit /b 3 )
  set DEGRADADO=--permitir-degradado
)
set /p AUDIOS=Ruta de audios, carpeta o ZIP:
set /p EXCEL=Excel opcional (Enter = sin Excel):
set /p MODALIDAD=Modalidad A, B, C o ABC [ABC]:
if "%MODALIDAD%"=="" set MODALIDAD=ABC
if "%EXCEL%"=="" (
  py -3 validar_r78.py --audios "%AUDIOS%" --modalidad %MODALIDAD% --salida evidencia_r78 %DEGRADADO%
) else (
  py -3 validar_r78.py --audios "%AUDIOS%" --excel "%EXCEL%" --modalidad %MODALIDAD% --salida evidencia_r78 %DEGRADADO%
)
echo.
echo Evidencia en evidencia_r78\EVIDENCIA_VALIDACION_R78.json
echo Si se interrumpe, vuelve a ejecutar: reanuda desde checkpoint.
pause
