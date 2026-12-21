@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo MRS Speech Analytics - Reparacion y diagnostico del preflight r78
echo Localiza MiniLM y la cabeza ONNX en instalaciones anteriores.
echo No descarga modelos, no sobrescribe instalaciones, no procesa audios.
echo.
py -3 reparar_preflight_r78.py %*
set CODIGO=%ERRORLEVEL%
echo.
if "%CODIGO%"=="0" (
  echo ESTADO COMPLETO verificado con inferencia real.
  echo Siguiente paso: INICIAR_VALIDACION_R78.cmd para el piloto de 23.
) else (
  echo ESTADO DEGRADADO: no continuar con los 23 audios.
  echo Revisa INFORME_REPARACION_PREFLIGHT_R78.json en esta carpeta.
)
pause
exit /b %CODIGO%
