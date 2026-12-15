@echo off
rem Reparar la UI AQUARIUS tras una actualizacion de LibreOffice.
rem Cierra LibreOffice Writer ANTES de ejecutarlo (el guardian aborta si esta abierto).
rem Con la UI limpia es no-op: no reescribe nada ni crea respaldo nuevo.
rem Uso: reparar-aquarius.cmd [--perfil clon|real|ruta] [--forzar-cierre-limpio]
setlocal
cd /d "%~dp0"
rem Mismo orden que el lanzador: primero el Python de LibreOffice (siempre esta),
rem luego el del PATH y al final el lanzador py. Asi no depende del alias de la Store.
set "PYTHON=python"
if exist "D:\LibreOffice\program\python.exe" (
  set "PYTHON=D:\LibreOffice\program\python.exe"
) else (
  python --version >nul 2>&1 || set "PYTHON=py -3"
)
%PYTHON% "%~dp0mejoras\ui_guard.py" reparar-ui %*
echo.
echo (exit code %ERRORLEVEL%)
pause
