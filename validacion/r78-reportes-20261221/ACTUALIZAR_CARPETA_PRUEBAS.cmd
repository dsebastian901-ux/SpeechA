@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
echo MRS r78 - ACTUALIZACION DE CODIGO DE LA CARPETA DE PRUEBAS
echo Cierre la aplicacion de pruebas. No se actualiza un EXE ni se copian modelos.
set /p "MRS_PYTHON_REPORTES=Ruta de su python.exe existente (sin comillas; Enter usa py -3.12): "
if defined MRS_PYTHON_REPORTES (
  "%MRS_PYTHON_REPORTES%" -I -X utf8 -B "%~dp0actualizar.py"
) else (
  py -3.12 -I -X utf8 -B "%~dp0actualizar.py"
)
set "MRS_REPORTES_EXIT=%ERRORLEVEL%"
echo Codigo de salida: %MRS_REPORTES_EXIT%
pause
exit /b %MRS_REPORTES_EXIT%
