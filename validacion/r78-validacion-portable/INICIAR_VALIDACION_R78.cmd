@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo MRS Speech Analytics - Validacion portable r78 (sin instalador)
echo No modifica la instalacion actual. Piloto unico: 23 audios.
set /p AUDIOS=Ruta de audios, carpeta o ZIP: 
set /p EXCEL=Excel opcional (Enter = sin Excel): 
set /p MODALIDAD=Modalidad A, B, C o ABC [ABC]: 
if "%MODALIDAD%"=="" set MODALIDAD=ABC
if "%EXCEL%"=="" (
  py -3 validar_r78.py --audios "%AUDIOS%" --modalidad %MODALIDAD% --salida evidencia_r78
) else (
  py -3 validar_r78.py --audios "%AUDIOS%" --excel "%EXCEL%" --modalidad %MODALIDAD% --salida evidencia_r78
)
echo.
echo Evidencia en evidencia_r78\EVIDENCIA_VALIDACION_R78.json
echo Si se interrumpe, vuelve a ejecutar: reanuda desde checkpoint.
pause
