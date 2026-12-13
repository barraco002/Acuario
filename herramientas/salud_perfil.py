# -*- coding: utf-8 -*-
r"""Diagnóstico y limpieza segura de artefactos huérfanos en un perfil de LibreOffice.

Uso (Python del sistema):
  python herramientas\salud_perfil.py [--perfil clon|real|RUTA] [--limpiar]

Detecta:
  - archivo `.lock` huérfano cuando `soffice.bin` NO está abierto;
  - archivos temporales `*.tmp` de 0 bytes dejados en `user\` por un apagado brusco;
  - marcas de `SafeMode` (`user\SafeMode`, `safemode`);
  - volcados pendientes en `crash\dump.ini` (`DumpFile=`);
  - validez XML de `user\registrymodifications.xcu`;
  - temporales `lo-impresion-*.odt` o `lo-obs-*.md` olvidados en `%TEMP%`.

El apartado de `%TEMP%` desglosa por tipo (prefijo) y la edad del temporal más antiguo. Con `--limpiar`
(SOLO si `soffice.bin` está cerrado) elimina `.lock` huérfano, `user\*.tmp` de 0 bytes y temporales
antiguos de Escritura en `%TEMP%`, sin tocar nunca `user\backup` ni documentos del usuario.
"""
import argparse
import collections
import glob
import os
import subprocess
import sys
import tempfile
import time
import xml.dom.minidom


def soffice_abierto():
    """True si soffice.bin esta abierto O si no se pudo comprobar (fail-closed, como las
    demas guardas del proyecto): excepcion (tasklist ausente o timeout) o codigo de
    salida != 0 cuentan como EN USO. Es la guarda de --limpiar: ante la duda no se
    borra nada."""
    try:
        r = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq soffice.bin"],
            capture_output=True, text=True, errors="ignore", timeout=30)
    except Exception:
        return True
    if r.returncode != 0:
        return True
    return "soffice.bin" in (r.stdout or "")


def _edad_mas_antigua_dias(restos, ahora_ts=None):
    """DEUDA C17: edad (dias) del temporal mas antiguo, o None si no se pudo medir
    (un temporal desaparecio entre el listado y el calculo: TOCTOU). None se imprime
    como «desconocida», nunca como un 0.0 silencioso que parece «recien creado»."""
    if ahora_ts is None:
        ahora_ts = time.time()
    try:
        mas_viejo = min(restos, key=os.path.getmtime)
        return (ahora_ts - os.path.getmtime(mas_viejo)) / 86400.0
    except (OSError, ValueError):
        return None


def raiz_perfil(nombre):
    if nombre == "real":
        return os.path.join(os.environ["APPDATA"], "LibreOffice", "4")
    if nombre == "clon":
        return r"D:\temp\lo-pruebas\perfil"
    return os.path.abspath(nombre)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", default="real")
    ap.add_argument("--limpiar", action="store_true")
    a = ap.parse_args()

    raiz = raiz_perfil(a.perfil)
    user = os.path.join(raiz, "user")
    abierto = soffice_abierto()
    print("Perfil: %s (%s) | soffice.bin abierto: %s" % (a.perfil, raiz, "SI" if abierto else "NO"))

    if a.limpiar and abierto:
        print("ABORTADO: LibreOffice está abierto. Ciérralo antes de usar --limpiar (R1).")
        return 1

    avisos = 0

    # 1. .lock huérfano
    lock = os.path.join(raiz, ".lock")
    if os.path.exists(lock) and not abierto:
        if a.limpiar:
            os.remove(lock)
            print("LIMPIADO  .lock huérfano eliminado (%s)" % lock)
        else:
            avisos += 1
            print("AVISO     .lock huérfano con LibreOffice cerrado (%s)" % lock)
    else:
        print("OK        Estado de .lock consistente")

    # 2. *.tmp de 0 bytes en user\
    tmps_cero = [p for p in glob.glob(os.path.join(user, "*.tmp")) if os.path.isfile(p) and os.path.getsize(p) == 0]
    if tmps_cero:
        if a.limpiar and not abierto:
            for p in tmps_cero:
                os.remove(p)
            print("LIMPIADO  %d archivo(s) .tmp de 0 bytes eliminados en user\\" % len(tmps_cero))
        else:
            avisos += 1
            print("AVISO     %d archivo(s) .tmp de 0 bytes en user\\: %s"
                  % (len(tmps_cero), ", ".join(os.path.basename(x) for x in tmps_cero)))
    else:
        print("OK        Sin archivos .tmp de 0 bytes en user\\")

    # 3. SafeMode
    marcas_sm = [m for m in (os.path.join(user, "SafeMode"), os.path.join(raiz, "safemode")) if os.path.exists(m)]
    if marcas_sm:
        avisos += 1
        print("ALERTA    Marca de Modo Seguro detectada: %s" % ", ".join(marcas_sm))
    else:
        print("OK        Sin marcas de Modo Seguro")

    # 4. crash\dump.ini
    dump_ini = os.path.join(raiz, "crash", "dump.ini")
    if os.path.exists(dump_ini):
        txt = open(dump_ini, encoding="utf-8", errors="replace").read()
        if "DumpFile=" in txt:
            avisos += 1
            print("AVISO     crash\\dump.ini tiene un DumpFile pendiente (mostrará diálogo de informe al abrir)")
        else:
            print("OK        crash\\dump.ini sin volcado pendiente")

    # 5. registrymodifications.xcu válido
    xcu = os.path.join(user, "registrymodifications.xcu")
    if os.path.exists(xcu):
        try:
            xml.dom.minidom.parse(xcu)
            print("OK        registrymodifications.xcu es XML válido (%d KB)" % (os.path.getsize(xcu) // 1024))
        except Exception as e:
            avisos += 1
            print("FALLO     registrymodifications.xcu corrupto: %s" % e)
            return 2

    # 6. Temporales olvidados en %TEMP%
    tmp_sys = tempfile.gettempdir()
    restos = (
        glob.glob(os.path.join(tmp_sys, "lo-impresion-*.odt"))
        + glob.glob(os.path.join(tmp_sys, "lo-obs-*.md"))
        + glob.glob(os.path.join(tmp_sys, "lo-epub-*.odt"))
        + glob.glob(os.path.join(tmp_sys, "lo-tesis-gate-*.docx"))
    )
    def _tipo_temp(ruta):
        nombre = os.path.basename(ruta)
        for prefijo in ("lo-obs-open-", "lo-obs-exp-", "lo-impresion-", "lo-epub-", "lo-tesis-gate-"):
            if nombre.startswith(prefijo):
                return prefijo
        return nombre.split("-")[0] + "-"

    if restos and a.limpiar and not abierto:
        for r in restos:
            try:
                os.remove(r)
            except Exception:
                pass
        print("LIMPIADO  %d archivo(s) temporal(es) limpiado(s) en TEMP" % len(restos))
    elif restos:
        avisos += 1
        por_tipo = collections.Counter(_tipo_temp(r) for r in restos)
        edad_dias = _edad_mas_antigua_dias(restos)
        edad_txt = ("desconocida (un temporal desapareció al medirla)" if edad_dias is None
                    else "%.1f días" % edad_dias)
        print("AVISO     %d temporal(es) pendiente(s) en TEMP (%s); el más antiguo tiene %s"
              % (len(restos), ", ".join("%s=%d" % (k, v) for k, v in sorted(por_tipo.items())), edad_txt))
    else:
        print("OK        Carpeta TEMP limpia de temporales de Escritura")

    print("Resumen salud: %d aviso(s)" % avisos)
    return 0


if __name__ == "__main__":
    sys.exit(main())
