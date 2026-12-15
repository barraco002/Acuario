# -*- coding: utf-8 -*-
"""Fase 2: Validación integral sin LibreOffice sobre fixture sintético sanitizado.

Ejecuta en un perfil temporal generado desde tests/fixtures/:
  - Validación de sanitización y XML bien formado de fixtures (registrymodifications_min.xcu, notebookbar_min.ui)
  - Instalación Powerhouse sintética + esquema estricto de config/aquarius_workspace.json
  - probar_aquarius.py --user <tmp/user> con AQ01-AQ09 todos en PASS (0 FAIL, 0 OMITIDO)
  - ui_guard.verificar() = 0 derivas
  - Idempotencia x2 (0 bytes crecimiento, 0 duplicados, hash canónico idéntico)
  - Validación XML de artefactos generados + compilación Python (py_compile) de mejoras/ y herramientas/
"""
import hashlib
import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
MEJORAS = os.path.join(PROYECTO, "mejoras")
FIXTURES = os.path.join(PROYECTO, "tests", "fixtures")
sys.path.insert(0, MEJORAS)
sys.path.insert(0, AQUI)

import ui_guard  # noqa: E402
import probar_idempotencia as pidemp  # noqa: E402

fallos = 0


def res(ok, tid, desc, det=""):
    global fallos
    if not ok:
        fallos += 1
    print("%-5s %-6s %s%s" % ("PASS" if ok else "FAIL", tid, desc, ("  -> " + str(det)) if det else ""))


def _validar_esquema_workspace(ws, tema_json):
    errores = []
    if not isinstance(ws, dict):
        return ["no es un objeto JSON"]
    req = {
        "version": int,
        "workspace": str,
        "theme": str,
        "show_rulers": bool,
        "show_statusbar": bool,
        "show_hud": bool,
        "session_goal_words": int,
        "dialogue_style": str,
        "page_preset": str,
    }
    for k, tp in req.items():
        if k not in ws:
            errores.append("falta clave %s" % k)
        elif not isinstance(ws[k], tp):
            errores.append("%s tipo %s (esperado %s)" % (k, type(ws[k]).__name__, tp.__name__))
    if ws.get("version") != 2:
        errores.append("version=%r != 2" % ws.get("version"))
    if ws.get("workspace") not in ui_guard.ESPACIOS_VALIDOS:
        errores.append("workspace invalido=%r" % ws.get("workspace"))
    temas_conocidos = (
        set((tema_json.get("palettes") or {}).keys())
        | set((tema_json.get("rescued_schemes") or {}).keys())
        | set((tema_json.get("custom_presets") or {}).keys())
    )
    if ws.get("theme") not in temas_conocidos:
        errores.append("theme desconocido=%r" % ws.get("theme"))
    if ws.get("dialogue_style") not in ("raya", "angulares", "inglesas"):
        errores.append("dialogue_style invalido=%r" % ws.get("dialogue_style"))
    if ws.get("page_preset") not in (tema_json.get("page_presets") or {}):
        errores.append("page_preset desconocido=%r" % ws.get("page_preset"))
    return errores


def _crear_ott_sintetico(ruta_ott, tema_json):
    os.makedirs(os.path.dirname(ruta_ott), exist_ok=True)
    ts = tema_json.get("template_styles") or {}
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<office:document-styles xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"'
        ' xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0"'
        ' xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0">\n'
        '  <office:styles>\n'
        '    <style:style style:name="Standard" style:family="paragraph">'
        '<style:paragraph-properties fo:line-height="150%%"/>'
        '<style:text-properties style:font-name="Segoe UI" fo:font-size="12pt"/></style:style>\n'
        '    <style:style style:name="Heading_20_1" style:family="paragraph">'
        '<style:text-properties fo:color="%s"/></style:style>\n'
        '    <style:style style:name="Heading_20_2" style:family="paragraph">'
        '<style:text-properties fo:color="%s"/></style:style>\n'
        '    <style:style style:name="Emphasis" style:family="text">'
        '<style:text-properties fo:color="%s"/></style:style>\n'
        '    <style:style style:name="Internet_20_link" style:family="text">'
        '<style:text-properties fo:color="%s"/></style:style>\n'
        '    <style:style style:name="Nota_20_de_20_escena" style:family="paragraph">'
        '<style:text-properties fo:color="%s"/></style:style>\n'
        '  </office:styles>\n'
        '</office:document-styles>\n'
    ) % (
        ts.get("Heading1", "#7DD3C7"),
        ts.get("Heading2_6", "#8FB8D8"),
        ts.get("Emphasis", "#79C7E3"),
        ts.get("Links", "#8FD8B4"),
        ts.get("NotaDeEscena", "#A8BEC4"),
    )
    content_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0">'
        '<office:body><office:text/></office:body></office:document-content>\n'
    )
    with zipfile.ZipFile(ruta_ott, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.text-template")
        z.writestr("styles.xml", styles_xml)
        z.writestr("content.xml", content_xml)


def main():
    xcu_fix = os.path.join(FIXTURES, "registrymodifications_min.xcu")
    nb_fix = os.path.join(FIXTURES, "notebookbar_min.ui")

    # CI01: Fixtures sanitizados y XML bien formado
    prohibidos = ("C:\\Users", "D:\\", "Joseph", "OBsid", "AppData")
    mal_fix = []
    for p in (xcu_fix, nb_fix):
        if not os.path.exists(p):
            mal_fix.append("falta %s" % os.path.basename(p))
            continue
        txt = open(p, encoding="utf-8").read()
        try:
            ET.fromstring(txt)
        except Exception as e:
            mal_fix.append("%s XML invalido: %s" % (os.path.basename(p), e))
        for tok in prohibidos:
            if tok.lower() in txt.lower():
                mal_fix.append("%s contiene dato local %r" % (os.path.basename(p), tok))
    res(not mal_fix, "CI01",
        "Fixtures sanitizados (registrymodifications_min.xcu + notebookbar_min.ui) son XML validos",
        "; ".join(mal_fix))

    ruta_tema = os.path.join(MEJORAS, "aquarius_theme.json")
    tema_json = json.load(open(ruta_tema, encoding="utf-8"))
    man = ui_guard.cargar_manifest()

    tmp = tempfile.mkdtemp(prefix="aquarius-ci-sint-")
    orig_usa = ui_guard.soffice_usa_perfil
    orig_bk = ui_guard.dir_respaldos
    try:
        user = os.path.join(tmp, "user")
        os.makedirs(user, exist_ok=True)
        xcu_dst = os.path.join(user, "registrymodifications.xcu")
        shutil.copy2(xcu_fix, xcu_dst)

        # Preparar plantilla AQUARIUS.ott, Scripts/python/aquarius_theme.json y menubar.xml
        _crear_ott_sintetico(os.path.join(user, "template", "AQUARIUS.ott"), tema_json)
        sc_dir = os.path.join(user, "Scripts", "python")
        os.makedirs(sc_dir, exist_ok=True)
        shutil.copy2(ruta_tema, os.path.join(sc_dir, "aquarius_theme.json"))
        pidemp._crear_menubar_sintetico(user, man)

        # Configurar workspace word + word_gris_oscuro y reparar XCU offline
        ws = ui_guard.estado_workspace_defecto()
        ws["workspace"] = "word"
        ws["theme"] = "word_gris_oscuro"
        ui_guard.escribir_estado_workspace(user, ws)

        ui_guard.soffice_usa_perfil = lambda ud: (False, [])
        ui_guard.dir_respaldos = lambda ud: os.path.join(tmp, "respaldos")
        _, cod_rep = ui_guard.reparar(user)

        # CI02: Esquema estricto de config/aquarius_workspace.json
        ws_ruta = ui_guard.ruta_estado_workspace(user)
        ws_leido = json.load(open(ws_ruta, encoding="utf-8"))
        err_ws = _validar_esquema_workspace(ws_leido, tema_json)
        res(cod_rep == 0 and not err_ws, "CI02",
            "Instalacion sintetica Powerhouse y esquema estricto de config/aquarius_workspace.json",
            "cod_rep=%d err=%s" % (cod_rep, err_ws))

        # CI03: probar_aquarius.py --user <tmp/user> con AQ01-AQ09 todos PASS (0 FAIL, 0 OMITIDO)
        r_aq = subprocess.run(
            [sys.executable, os.path.join(AQUI, "probar_aquarius.py"), "--user", user],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
        aq_pass = (
            r_aq.returncode == 0
            and "Resumen: 10 PASS, 0 FAIL, 0 OMITIDO" in r_aq.stdout
            and "PASS     AQ07" in r_aq.stdout
            and "PASS     AQ08" in r_aq.stdout
            and "PASS     AQ09" in r_aq.stdout
        )
        res(aq_pass, "CI03",
            "probar_aquarius.py sobre fixture sintetico: AQ01-AQ09 todos PASS (10 PASS, 0 FAIL, 0 OMITIDO)",
            "exit=%d" % r_aq.returncode if aq_pass else (r_aq.stdout + r_aq.stderr)[-350:])

        # CI04: ui_guard.verificar = 0 derivas
        filas, derivas = ui_guard.verificar(user)
        res(derivas == 0, "CI04",
            "ui_guard.verificar sobre perfil sintetico = 0 derivas",
            "derivas=%d %s" % (derivas, [f for f in filas if f.startswith("DRIFT")][:3]))

        # CI05: Idempotencia x2 sobre el perfil sintetico
        m1 = pidemp._xml_canonico_sha256(xcu_dst)
        _, cod_rep2 = ui_guard.reparar(user)
        m2 = pidemp._xml_canonico_sha256(xcu_dst)
        dups = pidemp._duplicados_en_rutas(m2["root"])
        ok_id = (
            cod_rep2 == 0 and not dups
            and m1["bytes"] == m2["bytes"]
            and m1["n_items"] == m2["n_items"]
            and m1["hash_canonico"] == m2["hash_canonico"]
        )
        res(ok_id, "CI05",
            "Idempotencia x2 sobre fixture sintetico (0 bytes crecimiento, 0 duplicados, hash canonico igual)",
            "bytes=%d/%d items=%d/%d hash_eq=%s dups=%d" % (
                m1["bytes"], m2["bytes"], m1["n_items"], m2["n_items"],
                m1["hash_canonico"] == m2["hash_canonico"], len(dups)))

        # CI06: XML bien formado de artefactos generados (XCU, menubar.xml, notebookbar.ui) + py_compile
        xml_err = []
        xmls = [
            xcu_dst,
            os.path.join(user, man["menubar_rel"].replace("/", os.sep)),
            nb_fix,
        ]
        nb_real = r"D:\LibreOffice\share\config\soffice.cfg\modules\swriter\ui\notebookbar.ui"
        if os.path.exists(nb_real):
            xmls.append(nb_real)
        for xp in xmls:
            try:
                ET.parse(xp)
            except Exception as e:
                xml_err.append("%s: %s" % (os.path.basename(xp), e))

        py_err = []
        n_py = 0
        for carpeta in (MEJORAS, AQUI):
            for nom in sorted(os.listdir(carpeta)):
                if nom.endswith(".py"):
                    n_py += 1
                    try:
                        py_compile.compile(os.path.join(carpeta, nom), doraise=True)
                    except Exception as e:
                        py_err.append("%s: %s" % (nom, e))
        res(not xml_err and not py_err, "CI06",
            "XML bien formado (%d archivos incl. notebookbar.ui) y py_compile (%d scripts .py)" % (len(xmls), n_py),
            "xml_err=%s py_err=%s" % (xml_err, py_err))
    finally:
        ui_guard.soffice_usa_perfil = orig_usa
        ui_guard.dir_respaldos = orig_bk
        shutil.rmtree(tmp, ignore_errors=True)

    print("Resumen ci_sintetico: %d FAIL" % fallos)
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
