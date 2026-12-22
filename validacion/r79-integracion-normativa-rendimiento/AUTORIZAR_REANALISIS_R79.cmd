@echo off
setlocal
cd /d "%~dp0"
set "MRS_PYTHON=%USERPROFILE%\Documents\mrs-r76-venv-py312\Scripts\python.exe"
if not exist "%MRS_PYTHON%" set /p "MRS_PYTHON=Ruta de python.exe del venv existente validado: "
if not exist "%MRS_PYTHON%" exit /b 3
set /p "MRS_CHECKPOINT=Ruta del checkpoint del piloto: "
"%MRS_PYTHON%" -I -B "%~dp0validar_focal_r79.py" --prepare-authorization "%MRS_CHECKPOINT%"
set "MRS_EXIT=%ERRORLEVEL%"
pause
exit /b %MRS_EXIT%
