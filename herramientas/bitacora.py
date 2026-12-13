# -*- coding: utf-8 -*-
# Agrega una fila al final de la tabla de BITACORA.md, con fecha y hora. Python del sistema:
#   python herramientas\bitacora.py TAREA ESTADO "que se hizo y comandos clave" "evidencia"
# En PowerShell usa comillas simples (las comillas invertidas ` son escape en las dobles).
import datetime, os, sys

RUTA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "BITACORA.md")


def celda(s):
    return s.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def agregar(tarea, estado, que, evidencia):
    fila = "| %s | %s | %s | %s | %s |\n" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                                          celda(tarea), celda(estado), celda(que), celda(evidencia))
    with open(RUTA, "rb") as f:
        datos = f.read()
    with open(RUTA, "ab") as f:
        f.write((b"" if datos.endswith(b"\n") else b"\n") + fila.encode("utf-8"))
    return fila


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__ or "uso: bitacora.py TAREA ESTADO QUE EVIDENCIA")
    print(agregar(*sys.argv[1:5]).strip()[:160])
