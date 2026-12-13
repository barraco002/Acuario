@echo off
rem Abrir-Escritura-Aquarius.cmd - version de consola del lanzador (el acceso
rem directo usa el .vbs, que no muestra ninguna ventana). Toda la logica vive
rem en mejoras\lanzador_aquarius.py: en frio verifica la UI y solo repara si
rem hay deriva; en caliente no toca el perfil (A38) y reenvia los archivos.
rem Bootstrap (DEUDA B9): esto solo localiza un Python para arrancar el lanzador;
rem dentro de el, buscar_python() prefiere sys.executable (ese mismo interprete).
setlocal
set "BASE=%~dp0"
if exist "D:\LibreOffice\program\python.exe" (
  "D:\LibreOffice\program\python.exe" "%BASE%mejoras\lanzador_aquarius.py" %*
) else (
  python "%BASE%mejoras\lanzador_aquarius.py" %*
)
