@echo off
rem Reparar la UI AQUARIUS tras una actualizacion de LibreOffice.
rem Cierra LibreOffice Writer ANTES de ejecutarlo (el guardian aborta si esta abierto).
rem Con la UI limpia es no-op: no reescribe nada ni crea respaldo nuevo.
rem Uso: reparar-aquarius.cmd [--perfil clon|real|ruta] [--forzar-cierre-limpio]
setlocal
cd /d "%~dp0"
set "PYTHON=python"
python --version >nul 2>&1 || set "PYTHON=py -3"
%PYTHON% "%~dp0mejoras\ui_guard.py" reparar-ui %*
echo.
echo (exit code %ERRORLEVEL%)
pause
