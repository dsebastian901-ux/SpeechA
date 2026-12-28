@echo off
setlocal
cd /d "%~dp0"
set "MRS_PYTHON=%USERPROFILE%\Documents\mrs-r76-venv-py312\Scripts\python.exe"
if not exist "%MRS_PYTHON%" (
  echo No se encontro el venv existente. Indique la ruta de su python.exe validado.
  set /p "MRS_PYTHON=Python validado: "
)
if not exist "%MRS_PYTHON%" (
  echo BLOQUEADO: no se instala ni descarga Python ni dependencias.
  pause
  exit /b 3
)
echo Escriba la ruta del checkpoint o resultado.json. Enter busca el piloto R78 conocido.
set "MRS_CHECKPOINT=C:\MRS_R78_AUDITORIA_2\EJECUCIONES\piloto-20261222-094113-9f5b21dd\r78\resultado.json"
set /p "MRS_CHECKPOINT=Ruta (Enter: piloto original): "
set /p "MRS_MODELS=Carpeta modelos_reparados_r78 verificada: "
set /p "MRS_SETTINGS=Carpeta de preferencias congeladas del piloto inputs\preferences: "
set /p "MRS_AUTH=Archivo de autorizacion especifica R79: "
"%MRS_PYTHON%" -I -B "%~dp0validar_focal_r79.py" --checkpoint "%MRS_CHECKPOINT%" --models "%MRS_MODELS%" --settings "%MRS_SETTINGS%" --authorization "%MRS_AUTH%"
set "MRS_EXIT=%ERRORLEVEL%"
echo Fin del reanalisis. Codigo %MRS_EXIT%. Revise RESUMEN.json; no acredita cierre operativo.
pause
exit /b %MRS_EXIT%
