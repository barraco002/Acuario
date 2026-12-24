# -*- coding: utf-8 -*-
"""Fase 0: Auditoría de duplicados e idempotencia de instalación Powerhouse v2.

Modos:
  python herramientas\\probar_idempotencia.py            # offline sobre perfil temporal (CI-ready)
  D:\\LibreOffice\\program\\python.exe herramientas\\probar_idempotencia.py --con-lo
                                                        # 2 corridas consecutivas de instalar_escritura.py --forzar
"""
import argparse
import collections
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
MEJORAS = os.path.join(PROYECTO, "mejoras")
sys.path.insert(0, MEJORAS)

import ui_guard  # noqa: E402

NS = "{http://openoffice.org/2001/registry}"

RUTAS_AQUARIUS = (
    "/org.openoffice.Office.UI/ColorScheme",
    "/org.openoffice.Office.Common/Misc",
    "/org.openoffice.Office.Common/View",
    "/org.openoffice.Office.Writer/Layout/Window",
    "/org.openoffice.Office.UI.ToolbarMode",
    "/org.openoffice.Office.UI.WriterWindowState",
    "/org.openoffice.Office.Accelerators",
    "/org.openoffice.Office.Events/ApplicationEvents",
)

XCU_MINIMO = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<oor:items xmlns:oor="http://openoffice.org/2001/registry"'
    ' xmlns:xs="http://www.w3.org/2001/XMLSchema"'
    ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n'
    '  <item oor:path="/org.openoffice.Office.Common/Misc">'
    '<prop oor:name="SymbolStyle" oor:op="fuse"><value>colibre_svg</value></prop></item>\n'
    '</oor:items>\n'
)

fallos = 0


def res(ok, tid, desc, det=""):
    global fallos
    if not ok:
        fallos += 1
    print("%-5s %-6s %s%s" % ("PASS" if ok else "FAIL", tid, desc, ("  -> " + str(det)) if det else ""))


def _firma_item(it):
    path = it.get(NS + "path") or ""
    partes = [path]
    for ch in it:
        partes.append(ch.tag.split("}")[-1] + ":" + (ch.get(NS + "name") or ""))
        for g in ch:
            partes.append("  " + g.tag.split("}")[-1] + ":" + (g.get(NS + "name") or ""))
    return "|".join(partes)


def _xml_canonico_sha256(ruta_xcu):
    with open(ruta_xcu, "rb") as f:
        crudo = f.read()
    root = ET.fromstring(crudo)
    # Ordenar items por firma canonica para hash estructural determinista (independiente de orden de guardado)
    items_canon = []
    for it in root.findall("item"):
        s = ET.tostring(it, encoding="unicode")
        items_canon.append(ET.canonicalize(s, strip_text=True))
    items_canon.sort()
    h_canon = hashlib.sha256("\n".join(items_canon).encode("utf-8")).hexdigest()
    return {
        "bytes": len(crudo),
        "n_items": len(items_canon),
        "hash_canonico": h_canon,
        "root": root,
    }


def _duplicados_en_rutas(root, prefijos=RUTAS_AQUARIUS):
    conteo = collections.Counter()
    for it in root.findall("item"):
        path = it.get(NS + "path") or ""
        if any(path.startswith(p) for p in prefijos):
            conteo[_firma_item(it)] += 1
    return {k: v for k, v in conteo.items() if v > 1}


def _crear_menubar_sintetico(user_dir, man):
    """Genera un menubar.xml valido con el arbol Escritura desde ui_manifest.json."""
    ns_m = "http://openoffice.org/2001/menu"
    ET.register_namespace("menu", ns_m)
    qm = lambda n: "{%s}%s" % (ns_m, n)
    raiz = ET.Element(qm("menubar"), {qm("id"): "menubar"})
    ET.SubElement(raiz, qm("menu"), {qm("id"): ".uno:ToolsMenu", qm("label"): "~Herramientas"})
    m_esc = ET.SubElement(raiz, qm("menu"), {
        qm("id"): "vnd.openoffice.org:CustomMenuEscritura",
        qm("label"): "E~scritura",
    })
    pop = ET.SubElement(m_esc, qm("menupopup"))

    def _poblar(cont, nodos):
        for n in nodos or []:
            tipo = n.get("tipo")
            if tipo == "sep":
                ET.SubElement(cont, qm("menuseparator"))
            elif tipo == "submenu":
                sm = ET.SubElement(cont, qm("menu"), {
                    qm("id"): n["id"],
                    qm("label"): n.get("label", ""),
                })
                _poblar(ET.SubElement(sm, qm("menupopup")), n.get("hijos"))
            elif tipo == "item":
                ET.SubElement(cont, qm("menuitem"), {
                    qm("id"): ui_guard._href_macro(n["macro"]),
                    qm("label"): n.get("label", ""),
                })

    _poblar(pop, man.get("menubar_arbol"))
    mb = os.path.join(user_dir, man["menubar_rel"].replace("/", os.sep))
    os.makedirs(os.path.dirname(mb), exist_ok=True)
    with open(mb, "w", encoding="utf-8", newline="\n") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(raiz, encoding="unicode") + "\n")


def prueba_offline():
    """Dos corridas consecutivas de ui_guard.reparar sobre fixture temporal sin LibreOffice."""
    man = ui_guard.cargar_manifest()
    tmp = tempfile.mkdtemp(prefix="aquarius-idemp-off-")
    orig_usa = ui_guard.soffice_usa_perfil
    orig_bk = ui_guard.dir_respaldos
    try:
        user = os.path.join(tmp, "user")
        os.makedirs(user, exist_ok=True)
        xcu = os.path.join(user, "registrymodifications.xcu")
        with open(xcu, "w", encoding="utf-8", newline="\n") as f:
            f.write(XCU_MINIMO)
        _crear_menubar_sintetico(user, man)
        ws = ui_guard.estado_workspace_defecto()
        ws["workspace"] = "word"
        ws["theme"] = "word_gris_oscuro"
        ui_guard.escribir_estado_workspace(user, ws)

        ui_guard.soffice_usa_perfil = lambda ud: (False, [])
        ui_guard.dir_respaldos = lambda ud: os.path.join(tmp, "respaldos")

        _, cod1 = ui_guard.reparar(user)
        m1 = _xml_canonico_sha256(xcu)
        dups1 = _duplicados_en_rutas(m1["root"])
        res(cod1 == 0 and not dups1, "ID01",
            "Offline corrida 1: XML valido y 0 items duplicados en rutas Aquarius",
            "cod=%d bytes=%d items=%d dups=%d" % (cod1, m1["bytes"], m1["n_items"], len(dups1)))

        # Forzar 2.a corrida (simular invocacion consecutiva completa)
        _, cod2 = ui_guard.reparar(user)
        m2 = _xml_canonico_sha256(xcu)
        dups2 = _duplicados_en_rutas(m2["root"])
        delta_b = m2["bytes"] - m1["bytes"]
        ok2 = (cod2 == 0 and not dups2 and delta_b == 0
               and m2["n_items"] == m1["n_items"] and m2["hash_canonico"] == m1["hash_canonico"])
        res(ok2, "ID02",
            "Offline corrida 2: idempotente (0 bytes crecimiento, mismo conteo y hash canonico)",
            "cod=%d delta_bytes=%d items=%d/%d hash_eq=%s" % (
                cod2, delta_b, m1["n_items"], m2["n_items"], m1["hash_canonico"] == m2["hash_canonico"]))

        # Tambien verificar que reescribir XCU directamente dos veces con _aplicar_xcu es 100% estable
        man_ef = ui_guard.construir_manifiesto_efectivo(man, ws)
        r_a = ET.parse(xcu).getroot()
        ui_guard._aplicar_xcu(r_a, man_ef)
        ui_guard._escribir_xcu_atomico(xcu, r_a)
        m3 = _xml_canonico_sha256(xcu)
        r_b = ET.parse(xcu).getroot()
        ui_guard._aplicar_xcu(r_b, man_ef)
        ui_guard._escribir_xcu_atomico(xcu, r_b)
        m4 = _xml_canonico_sha256(xcu)
        ok3 = (m4["bytes"] == m3["bytes"] and m4["n_items"] == m3["n_items"]
               and m4["hash_canonico"] == m3["hash_canonico"] and not _duplicados_en_rutas(m4["root"]))
        res(ok3, "ID03",
            "Offline _aplicar_xcu x2: 0 bytes crecimiento, 0 duplicados y hash canonico identico",
            "bytes=%d/%d items=%d/%d hash_eq=%s" % (
                m3["bytes"], m4["bytes"], m3["n_items"], m4["n_items"], m3["hash_canonico"] == m4["hash_canonico"]))
    finally:
        ui_guard.soffice_usa_perfil = orig_usa
        ui_guard.dir_respaldos = orig_bk
        shutil.rmtree(tmp, ignore_errors=True)


def _arbol_scripts(user_dir):
    """{ruta relativa: sha256} de Scripts\\python (motor en pythonpath, puente, ganchos y .pyc)."""
    base = os.path.join(user_dir, "Scripts", "python")
    arbol = {}
    for raiz, _dirs, archivos in os.walk(base):
        for nom in archivos:
            ruta = os.path.join(raiz, nom)
            with open(ruta, "rb") as f:
                arbol[os.path.relpath(ruta, base)] = hashlib.sha256(f.read()).hexdigest()
    return arbol


def prueba_motor_offline():
    """ID04/ID05: instalar el motor dos veces deja el mismo arbol (también desde el diseño viejo,
    con el motor completo en Scripts\\python) y desinstalar no deja piezas sueltas."""
    import importlib.util
    import instalar_escritura as inst
    tmp = tempfile.mkdtemp(prefix="idemp-motor-")
    try:
        user = os.path.join(tmp, "user")
        viejo = os.path.join(user, "Scripts", "python")
        os.makedirs(os.path.join(viejo, "__pycache__"))
        shutil.copyfile(os.path.join(MEJORAS, "motor_escritura.py"), os.path.join(viejo, "motor_escritura.py"))
        with open(os.path.join(viejo, "__pycache__", "motor_escritura.cpython-313.pyc"), "wb") as f:
            f.write(b"viejo")
        inst.instalar_motor_py(user)
        a1 = _arbol_scripts(user)
        inst.instalar_motor_py(user)
        a2 = _arbol_scripts(user)
        motor_pp = os.path.join(viejo, "pythonpath", "motor_escritura.py")
        pyc = importlib.util.cache_from_source(motor_pp)
        with open(os.path.join(MEJORAS, "motor_escritura_puente.py"), "rb") as f:
            puente_ok = _arbol_scripts(user).get("motor_escritura.py") == hashlib.sha256(f.read()).hexdigest()
        ok4 = (a1 == a2 and os.path.exists(motor_pp) and os.path.exists(pyc) and puente_ok
               and "aquarius_eventos.py" in a1
               and not any(k.startswith("__pycache__") and "motor_escritura" in k for k in a1))
        res(ok4, "ID04",
            "Instalar el motor 2 veces (desde el diseño viejo): mismo árbol, motor+.pyc en pythonpath, puente y ganchos",
            "iguales=%s archivos=%d puente=%s" % (a1 == a2, len(a1), puente_ok))
        inst.desinstalar_motor_py(user)
        quedan = _arbol_scripts(user)
        res(not quedan and not os.path.exists(os.path.join(user, "Scripts")), "ID05",
            "Desinstalar el motor no deja piezas sueltas (puente, pythonpath, .pyc ni ganchos)",
            ", ".join(sorted(quedan)) or ("carpeta Scripts sobrante" if os.path.exists(os.path.join(user, "Scripts")) else ""))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _limpiar_rutas_volatiles_para_canon(root):
    """Devuelve resumen de nodos Aquarius (excluye solo timestamps volatiles de LO fuera de Aquarius)."""
    items_aq = []
    for it in root.findall("item"):
        path = it.get(NS + "path") or ""
        if any(path.startswith(p) for p in RUTAS_AQUARIUS):
            items_aq.append(ET.canonicalize(ET.tostring(it, encoding="unicode"), strip_text=True))
    items_aq.sort()
    return len(items_aq), hashlib.sha256("\n".join(items_aq).encode("utf-8")).hexdigest()


def prueba_con_lo(origen_perfil=None):
    """Ejecuta instalar_escritura.py --forzar dos veces consecutivas sobre un perfil temporal aislado."""
    py_lo = r"D:\LibreOffice\program\python.exe"
    if not os.path.exists(py_lo):
        res(False, "ID10", "Python de LibreOffice no encontrado", py_lo)
        return
    base_tmp = r"D:\temp\lo-pruebas" if os.path.isdir(r"D:\temp\lo-pruebas") else tempfile.gettempdir()
    tmp = tempfile.mkdtemp(prefix="idemp-lo-", dir=base_tmp)
    try:
        user = os.path.join(tmp, "user")
        perfil_url = "file:///" + tmp.replace("\\", "/")
        if origen_perfil and os.path.isdir(origen_perfil):
            shutil.copytree(origen_perfil, user, dirs_exist_ok=True)
        else:
            soffice = r"D:\LibreOffice\program\soffice.exe"
            subprocess.run(
                [soffice, "--headless", "--norestore", "--nologo", "--terminate_after_init",
                 "-env:UserInstallation=" + perfil_url],
                capture_output=True, timeout=60,
            )
        cmd = [
            py_lo,
            os.path.join(MEJORAS, "instalar_escritura.py"),
            "--perfil", perfil_url,
            "--pipe", "loidemp",
            "--espacio", "word",
            "--tema", "word_gris_oscuro",
            "--forzar",
        ]
        r1 = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        xcu = os.path.join(user, "registrymodifications.xcu")
        if r1.returncode != 0 or not os.path.exists(xcu):
            res(False, "ID10", "LO corrida 1 instalar_escritura.py --forzar",
                "exit=%d err=%s" % (r1.returncode, (r1.stdout + r1.stderr)[-300:]))
            return
        arbol1 = _arbol_scripts(user)
        m1 = _xml_canonico_sha256(xcu)
        dups1 = _duplicados_en_rutas(m1["root"])
        naq1, haq1 = _limpiar_rutas_volatiles_para_canon(m1["root"])
        res(not dups1 and m1["n_items"] > 0, "ID10",
            "LO corrida 1: XML valido y 0 items duplicados en rutas Aquarius",
            "bytes=%d items=%d aq_items=%d dups=%d" % (m1["bytes"], m1["n_items"], naq1, len(dups1)))

        r2 = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        if r2.returncode != 0:
            res(False, "ID11", "LO corrida 2 instalar_escritura.py --forzar",
                "exit=%d err=%s" % (r2.returncode, (r2.stdout + r2.stderr)[-300:]))
            return
        m2 = _xml_canonico_sha256(xcu)
        dups2 = _duplicados_en_rutas(m2["root"])
        naq2, haq2 = _limpiar_rutas_volatiles_para_canon(m2["root"])
        delta_b = m2["bytes"] - m1["bytes"]
        ok_idemp = (
            not dups2
            and delta_b == 0
            and m2["n_items"] == m1["n_items"]
            and m2["hash_canonico"] == m1["hash_canonico"]
            and naq2 == naq1
            and haq2 == haq1
        )
        res(ok_idemp, "ID11",
            "LO corrida 2: idempotente (0 bytes crecimiento, mismo conteo y hash canonico XML)",
            "delta_bytes=%d bytes=%d/%d items=%d/%d hash_eq=%s aq_eq=%s dups=%d" % (
                delta_b, m1["bytes"], m2["bytes"], m1["n_items"], m2["n_items"],
                m1["hash_canonico"] == m2["hash_canonico"], haq1 == haq2, len(dups2)))

        arbol2 = _arbol_scripts(user)
        res(arbol1 == arbol2 and "pythonpath\\motor_escritura.py" in arbol2, "ID13",
            "LO corrida 2: Scripts\\python idéntico (motor, puente, ganchos y .pyc byte a byte)",
            "archivos=%d/%d distintos=%s" % (len(arbol1), len(arbol2),
                                              sorted(k for k in set(arbol1) | set(arbol2) if arbol1.get(k) != arbol2.get(k))[:5]))

        filas, derivas = ui_guard.verificar(user)
        res(derivas == 0, "ID12",
            "Tras 2 corridas de instalar_escritura.py --forzar, ui_guard.verificar = 0 derivas",
            "derivas=%d" % derivas)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--con-lo", action="store_true",
                    help="ejecuta 2 corridas reales de instalar_escritura.py --forzar sobre perfil temporal")
    ap.add_argument("--desde-clon", action="store_true",
                    help="inicializa el perfil temporal copiando el XCU del clon")
    a = ap.parse_args()
    prueba_offline()
    prueba_motor_offline()
    if a.con_lo:
        src = ui_guard.resolver_perfil("clon") if a.desde_clon else None
        prueba_con_lo(origen_perfil=src)
    print("Resumen idempotencia: %d FAIL" % fallos)
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
