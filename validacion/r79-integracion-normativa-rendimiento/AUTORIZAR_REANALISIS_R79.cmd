@echo off
setlocal
cd /d "%~dp0"
set "MRS_PYTHON=%USERPROFILE%\Documents\mrs-r76-venv-py312\Scripts\python.exe"
if not exist "%MRS_PYTHON%" set /p "MRS_PYTHON=Ruta de python.exe del venv existente validado: "
if not exist "%MRS_PYTHON%" exit /b 3
echo Escriba la ruta del checkpoint o resultado.json. Enter busca el piloto R78 conocido.
set "MRS_CHECKPOINT=C:\MRS_R78_AUDITORIA_2\EJECUCIONES\piloto-20261222-094113-9f5b21dd\r78\resultado.json"
set /p "MRS_CHECKPOINT=Ruta (Enter: piloto original): "
"%MRS_PYTHON%" -I -B "%~dp0validar_focal_r79.py" --prepare-authorization "%MRS_CHECKPOINT%"
set "MRS_EXIT=%ERRORLEVEL%"
pause
exit /b %MRS_EXIT%
