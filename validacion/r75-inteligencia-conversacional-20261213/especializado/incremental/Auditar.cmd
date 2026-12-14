@echo off
setlocal
if "%~1"=="" (
 echo Arrastre un checkpoint MRS .json, .json.gz o un lote .jsonl a este archivo.
 pause
 exit /b 1
)
set "OUT=%~dpn1-auditoria-%RANDOM%"
python "%~dp0validacion\r75-inteligencia-conversacional-20261213\especializado\incremental\auditar_lote_mrs.py" "%~f1" "%OUT%" "%~dp0." "%~dp0privacidad"
if errorlevel 1 (
 pause
 exit /b 1
)
start "" "%OUT%\Auditoria.html"
