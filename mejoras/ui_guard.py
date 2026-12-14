# -*- coding: utf-8 -*-
"""Guardián anti-actualizaciones de la UI AQUARIUS (verificar-ui / reparar-ui).

Fuente única de verdad: ui_manifest.json (a este lado del archivo, en mejoras/), cuyos valores
de esquema se generan desde mejoras\aquarius_theme.json (F3.1). Este módulo consume SOLO el
manifiesto: ninguna paleta se repite en este código.
Solo biblioteca estándar: corre con el Python del sistema, con LibreOffice CERRADO.

  verificar-ui [--perfil clon|real|<ruta user>]   solo lectura; exit 0 limpio, 2 con deriva
  reparar-ui   [--perfil ...] [--forzar-cierre-limpio]
      Reaplica standardbar.xml (8 controles), el bloque Escritura de menubar.xml y las
      entradas XCU del manifiesto (obsidiana, Sifr Dark, textobjectbar oculta y no
      contextual, Sidebar oculta, reglas apagadas). Idempotente. Respaldo rotativo en
      respaldos/ui/ y escritura atómica del XCU. Si soffice.bin usa EL PERFIL destino,
      aborta (exit 3) sin tocar nada: Writer sobrescribiría el perfil al cerrarse.
"""
import argparse
import datetime
import json
import re
import os
import shutil
import subprocess
import sys
import urllib.parse
import xml.etree.ElementTree as ET

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

NS_OOR = "http://openoffice.org/2001/registry"
NS_XS = "http://www.w3.org/2001/XMLSchema"
NS_XSI = "http://www.w3.org/2001/XMLSchema-instance"
NS_MENU = "http://openoffice.org/2001/menu"
NS_TOOLBAR = "http://openoffice.org/2001/toolbar"
NS_XLINK = "http://www.w3.org/1999/xlink"
ET.register_namespace("oor", NS_OOR)
ET.register_namespace("xs", NS_XS)
ET.register_namespace("xsi", NS_XSI)
ET.register_namespace("menu", NS_MENU)
ET.register_namespace("toolbar", NS_TOOLBAR)
ET.register_namespace("xlink", NS_XLINK)

AQUI = os.path.dirname(os.path.abspath(__file__))


def q(ns, tag):
    return "{%s}%s" % (ns, tag)


# ---------------------------------------------------------------- manifiesto/perfil

def cargar_manifest():
    for ruta in (os.path.join(AQUI, "ui_manifest.json"),
                 os.path.join(os.path.dirname(AQUI), "mejoras", "ui_manifest.json")):
        if os.path.exists(ruta):
            with open(ruta, encoding="utf-8") as f:
                return json.load(f)
    raise SystemExit("No encuentro ui_manifest.json junto a ui_guard.py (%s)." % AQUI)


def resolver_perfil(arg):
    if arg in (None, "", "real"):
        return os.path.join(os.environ["APPDATA"], "LibreOffice", "4", "user")
    if arg == "clon":
        return r"D:\temp\lo-pruebas\perfil\user"
    ruta = os.path.abspath(arg)
    if os.path.basename(ruta).lower() != "user" and os.path.exists(os.path.join(ruta, "user")):
        ruta = os.path.join(ruta, "user")
    return ruta


def _es_real(user_dir):
    return os.path.normcase(user_dir) == os.path.normcase(
        os.path.join(os.environ.get("APPDATA", ""), "LibreOffice", "4", "user"))


def _lineas_de_comando_soffice():
    """Salida tipo 'CommandLine=...' por proceso soffice.bin, o None si no se pudo consultar.
    wmic ya no viene en Windows 11 24H2+; si falta, se usa Get-CimInstance."""
    try:
        r = subprocess.run(
            ["wmic", "process", "where", "name='soffice.bin'", "get", "CommandLine", "/format:list"],
            capture_output=True, text=True, errors="ignore", timeout=30)
        if r.returncode == 0:
            return r.stdout
    except Exception:
        pass
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "Get-CimInstance Win32_Process -Filter \"Name='soffice.bin'\" | "
             "ForEach-Object { 'CommandLine=' + $_.CommandLine }"],
            capture_output=True, text=True, errors="ignore", timeout=60)
        if r.returncode == 0:
            return r.stdout
    except Exception:
        pass
    return None


def soffice_usa_perfil(user_dir):
    """True si hay un soffice.bin vivo usando EL PERFIL destino (explícito o el real por defecto)."""
    salida = _lineas_de_comando_soffice()
    if salida is None:
        # No se pudo consultar (sin wmic ni PowerShell): ante la duda, se asume abierto.
        return True, ["no se pudo comprobar si LibreOffice está abierto (wmic y PowerShell fallaron)"]
    # Raiz del perfil (padre de 'user'), con / y en minusculas. Se parte a mano en vez de con
    # os.path.dirname para que la ruta de Windows se lea igual en cualquier sistema (pruebas).
    padre = user_dir.replace("\\", "/").rstrip("/").rsplit("/", 1)[0].lower() if user_dir else ""
    # Limite de palabra como probar_restaurar.soffice_en: 'perfil' no casa con 'perfil-restaurar'
    # (antes era un 'in' y daba falso "en uso" con el perfil de restaurar abierto).
    patron = re.compile(re.escape(padre) + r"(?![-\w.])") if padre else None
    es_real = _es_real(user_dir)
    comandos = []
    for linea in salida.splitlines():
        if "CommandLine=" not in linea:
            continue
        cmd = linea.split("=", 1)[1].strip()
        comandos.append(cmd)
        if not cmd:
            # soffice de otro usuario o elevado: su línea de comando no se puede leer. Ante la duda, en uso.
            return True, comandos + ["(un soffice.bin sin línea de comando legible)"]
        c = cmd.replace("\\", "/").lower()
        # La URL de UserInstallation llega codificada (%20 por espacio, %C3%AD por í): sin
        # decodificarla, un perfil con espacios o acentos se daba por libre estando abierto.
        c_dec = urllib.parse.unquote(c).lower()
        if (patron and (patron.search(c) or patron.search(c_dec))) or (es_real and "userinstallation" not in c):
            return True, comandos
    return False, comandos


def dir_respaldos(user_dir):
    proyecto = os.path.dirname(AQUI)
    if os.path.exists(os.path.join(proyecto, "aplicar_tema.py")):
        return os.path.join(proyecto, "respaldos", "ui")
    return os.path.join(os.path.dirname(user_dir), "backups", "ui")


# ---------------------------------------------------------------- XCU (ET)

def _loc(el):
    """Nombre local del tag. OJO: LibreOffice escribe el XCU con elementos SIN namespace
    (<item oor:path=...>) y solo los atributos con prefijo oor: — no fiarse del namespace."""
    return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""


def _items(root):
    return [h for h in root if _loc(h) == "item"]


def _props_de(el):
    """[(name, value_text)] de los <prop> hijos directos de el."""
    out = []
    for h in el:
        if _loc(h) == "prop":
            v = None
            for c in h:
                if _loc(c) == "value":
                    v = c
                    break
            out.append((h.get(q(NS_OOR, "name")), (v.text if v is not None and v.text is not None else "")))
    return out


def _valor_efectivo(root, man):
    """Devuelve [(clave, actual_o_None, esperado)] para cada entrada XCU del manifiesto.
    Efectivo = ultimo valor en orden de documento en cualquiera de las formas que
    LibreOffice escribe (item hoja, nodo States con replace, hojas WindowStateType)."""
    filas = []
    por_path = {}
    for idx, it in enumerate(_items(root)):
        por_path.setdefault(it.get(q(NS_OOR, "path")), []).append((idx, it))

    for e in man.get("xcu_leaf", []):
        actual = None
        for _idx, it in por_path.get(e["path"], ()):
            for nm, val in _props_de(it):
                if nm == e["name"]:
                    actual = val
        filas.append(("%s %s" % (e["path"].rsplit("/", 1)[-1], e["name"]), actual, e["value"]))

    sch = man.get("xcu_scheme") or {}
    sch_items = por_path.get(sch.get("path"), ())
    # Pre-indexar hijos del nodo de esquema en orden de documento
    sch_props = {}
    for _idx, it in sch_items:
        for nodo in it:
            if _loc(nodo) == "node" and nodo.get(q(NS_OOR, "name")) == sch.get("node"):
                for hijo in nodo:
                    if _loc(hijo) == "node":
                        h_name = hijo.get(q(NS_OOR, "name"))
                        for nm, val in _props_de(hijo):
                            sch_props[(h_name, nm)] = val
    for h in sch.get("hijos", []):
        actual = sch_props.get((h["node"], h["prop"]))
        filas.append(("ColorScheme[%s] %s.%s" % (sch.get("node"), h["node"], h["prop"]), actual, h["value"]))

    states_path = man.get("states_path") or ""
    states_items = por_path.get(states_path, ())
    states_pref = states_path + "/" if states_path else ""
    states_leaf = [
        (p, idx, it)
        for p, lst in por_path.items()
        if states_pref and p and p.startswith(states_pref)
        for idx, it in lst
    ]
    for s in man.get("xcu_states", []):
        res = s["resource"]
        sufijo = "WindowStateType['%s']" % res
        eventos = []
        for idx, it in states_items:
            for nodo in it:
                if _loc(nodo) == "node" and nodo.get(q(NS_OOR, "name")) == res:
                    eventos.append((idx, nodo))
        for p, idx, it in states_leaf:
            if p.endswith(sufijo):
                eventos.append((idx, it))
        eventos.sort(key=lambda par: par[0])
        ultimos = {}
        for _idx, el in eventos:
            for nm, val in _props_de(el):
                ultimos[nm] = val
        for prop, esperado in s["props"].items():
            actual = ultimos.get(prop)
            filas.append(("WindowState %s %s" % (res.rsplit("/", 1)[-1], prop), actual, esperado))

    tok = man.get("xcu_data_token") or {}
    if tok.get("path"):
        actual = None
        for _idx, it in por_path.get(tok["path"], ()):
            for nm, val in _props_de(it):
                if nm == tok["name"]:
                    actual = val
        prefijo = tok["prefijo_ok"]
        actual_tok = actual[:len(prefijo)] if actual else None
        filas.append(("Views swriter/10336 Data token (H=oculto)", actual_tok, prefijo))
    return filas


def _nuevo_item(path):
    # Elementos SIN namespace, como los escribe LibreOffice en el XCU; atributos oor: si.
    it = ET.Element("item")
    it.set(q(NS_OOR, "path"), path)
    return it


def _fijar_prop(el, nombre, valor):
    for h in el:
        if _loc(h) == "prop" and h.get(q(NS_OOR, "name")) == nombre:
            v = None
            for c in h:
                if _loc(c) == "value":
                    v = c
                    break
            if v is None:
                v = ET.SubElement(h, "value")
            v.text = valor
            h.set(q(NS_OOR, "op"), "fuse")
            # quitar representaciones nil/heredadas que contradigan el valor
            for a in list(v.attrib):
                if a == q(NS_XSI, "nil"):
                    del v.attrib[a]
            return
    p = ET.SubElement(el, "prop")
    p.set(q(NS_OOR, "name"), nombre)
    p.set(q(NS_OOR, "op"), "fuse")
    v = ET.SubElement(p, "value")
    v.text = valor


def _aplicar_xcu(root, man):
    import re as _re
    items = _items(root)
    # 0) Token del blob Data del lateral (V2,V = visible -> V2,H = oculto; solo ese token).
    tok = man.get("xcu_data_token") or {}
    if tok.get("path"):
        for it in _items(root):
            if it.get(q(NS_OOR, "path")) == tok["path"]:
                for nm, val in _props_de(it):
                    if nm == tok["name"] and val:
                        nuevo = _re.sub(r"^V2,V,", "V2,H,", val, count=1)
                        if nuevo != val:
                            _fijar_prop(it, nm, nuevo)
                break
    # 1) Hojas simples: primer item manda, duplicados fuera; crear si falta.
    for e in man.get("xcu_leaf", []):
        hallados = []
        for it in items:
            if it.get(q(NS_OOR, "path")) == e["path"]:
                if any(nm == e["name"] for nm, _ in _props_de(it)):
                    hallados.append(it)
        if hallados:
            _fijar_prop(hallados[0], e["name"], e["value"])
            for sobra in hallados[1:]:
                root.remove(sobra)
        else:
            it = _nuevo_item(e["path"])
            _fijar_prop(it, e["name"], e["value"])
            root.append(it)
    # 2) Esquema de color: nodos hijo del nodo del esquema.
    sch = man.get("xcu_scheme") or {}
    if sch.get("hijos"):
        nodo_item = None
        for it in _items(root):
            if it.get(q(NS_OOR, "path")) == sch["path"]:
                for nodo in it:
                    if _loc(nodo) == "node" and nodo.get(q(NS_OOR, "name")) == sch["node"]:
                        nodo_item = it
                        nodo_esq = nodo
                        break
            if nodo_item is not None:
                break
        if nodo_item is None:
            nodo_item = _nuevo_item(sch["path"])
            nodo_esq = ET.SubElement(nodo_item, "node")
            nodo_esq.set(q(NS_OOR, "name"), sch["node"])
            nodo_esq.set(q(NS_OOR, "op"), "replace")
            root.append(nodo_item)
        for h in sch["hijos"]:
            hijo = None
            for nodo in nodo_esq:
                if _loc(nodo) == "node" and nodo.get(q(NS_OOR, "name")) == h["node"]:
                    hijo = nodo
                    break
            if hijo is None:
                hijo = ET.SubElement(nodo_esq, "node")
                hijo.set(q(NS_OOR, "name"), h["node"])
                hijo.set(q(NS_OOR, "op"), "fuse")
            _fijar_prop(hijo, h["prop"], h["value"])
    # 3) WindowState: nodo States manda; hojas WindowStateType contradictorias fuera.
    states_path = man.get("states_path")
    for s in man.get("xcu_states", []):
        res = s["resource"]
        nodo_items = []
        for it in _items(root):
            if it.get(q(NS_OOR, "path")) == states_path:
                if any(_loc(nodo) == "node" and nodo.get(q(NS_OOR, "name")) == res for nodo in it):
                    nodo_items.append(it)
        if nodo_items:
            it0 = nodo_items[0]
            nodo = [n for n in it0 if _loc(n) == "node" and n.get(q(NS_OOR, "name")) == res][0]
            for prop, valor in s["props"].items():
                _fijar_prop(nodo, prop, valor)
            for sobra in nodo_items[1:]:
                root.remove(sobra)
            sufijo = "WindowStateType['%s']" % res
            for it in list(_items(root)):
                path = it.get(q(NS_OOR, "path")) or ""
                if path.startswith(states_path + "/") and path.endswith(sufijo) and any(nm in s["props"] for nm, _ in _props_de(it)):
                    root.remove(it)
        else:
            it = _nuevo_item(states_path)
            nodo = ET.SubElement(it, "node")
            nodo.set(q(NS_OOR, "name"), res)
            nodo.set(q(NS_OOR, "op"), "replace")
            for prop, valor in s["props"].items():
                _fijar_prop(nodo, prop, valor)
            root.append(it)
            sufijo = "WindowStateType['%s']" % res  # la hoja tambien manda si existe: limpiarla
            for otra in list(_items(root)):
                if otra is it:
                    continue
                path = otra.get(q(NS_OOR, "path")) or ""
                if path.startswith(states_path + "/") and path.endswith(sufijo) and any(nm in s["props"] for nm, _ in _props_de(otra)):
                    root.remove(otra)
    return root


def _serializar_atomico(ruta, tree, expandir_value=False):
    """Escribe el arbol con la forma exacta que espera el backend de LibreOffice:
    declaracion canonica, xmlns:xs en la raiz (ET lo descarta por no usado) y, para el
    XCU, <value></value> expandido en vez de <value/>. Probado en la build 26.8.3.1:
    sin esto, el backend descarta en silencio el esquema y los WindowState al abrir."""
    cuerpo = ET.tostring(tree.getroot(), encoding="unicode")
    if cuerpo.startswith("<?xml"):
        cuerpo = cuerpo.split("?>", 1)[1].lstrip("\n")
    if "xmlns:xs=" not in cuerpo[:300]:
        cuerpo = cuerpo.replace(">", ' xmlns:xs="%s">' % NS_XS, 1) if cuerpo.startswith("<oor:items") else cuerpo
    if expandir_value:
        cuerpo = cuerpo.replace("<value/>", "<value></value>").replace("<value />", "<value></value>")
    tmp = ruta + ".ui-guard-tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
        f.write(cuerpo)
    ET.parse(tmp)  # validar antes de reemplazar
    os.replace(tmp, ruta)


def _escribir_xcu_atomico(ruta, root):
    _serializar_atomico(ruta, ET.ElementTree(root), expandir_value=True)


# ---------------------------------------------------------------- standardbar/menubar

def _href_macro(nombre):
    return "vnd.sun.star.script:Escritura.Escritura.%s?language=Basic&location=application" % nombre


def standardbar_esperada(man):
    seq = [_href_macro(b["macro"]) for b in man["standardbar_bloque1"]]
    seq.append(None)  # separador unico
    seq.extend(man["standardbar_bloque2"])
    return seq


def generar_standardbar_xml(man):
    lineas = ['<?xml version="1.0" encoding="UTF-8"?>',
              '<!DOCTYPE toolbar:toolbar PUBLIC "-//OpenOffice.org//DTD OfficeDocument 1.0//EN" "toolbar.dtd">',
              '<toolbar:toolbar xmlns:toolbar="%s" xmlns:xlink="%s">' % (NS_TOOLBAR, NS_XLINK)]
    for b in man["standardbar_bloque1"]:
        lineas.append(' <toolbar:toolbaritem xlink:href="%s" toolbar:text="%s" toolbar:style="text"/>'
                      % (_href_macro(b["macro"]).replace("&", "&amp;"), b["texto"]))
    lineas.append(" <toolbar:toolbarseparator/>")
    for href in man["standardbar_bloque2"]:
        lineas.append(' <toolbar:toolbaritem xlink:href="%s"/>' % href)
    lineas.append("</toolbar:toolbar>")
    return "\n".join(lineas) + "\n"


def _estado_standardbar(ruta, man):
    if not os.path.exists(ruta):
        return ("AUSENTE", "no existe standardbar.xml en el perfil (barra de fabrica)")
    try:
        raiz = ET.parse(ruta).getroot()
    except Exception as e:
        return ("ILEGIBLE", "XML invalido: %s" % e)
    seq = []
    for h in raiz:
        if h.tag == q(NS_TOOLBAR, "toolbarseparator"):
            seq.append(None)
        elif h.tag == q(NS_TOOLBAR, "toolbaritem"):
            seq.append(h.get(q(NS_XLINK, "href")))
    esp = standardbar_esperada(man)
    if seq == esp:
        return ("OK", "exactamente 8 controles (4 de escritura + 4 esenciales), 1 separador")
    return ("DRIFT", "secuencia actual: %r (esperada: %r)" % (seq, esp))


def _popup_escritura(raiz_menubar, man):
    for menu in raiz_menubar.iter(q(NS_MENU, "menu")):
        if menu.get(q(NS_MENU, "id")) == man["menubar_id"]:
            pop = menu.find(q(NS_MENU, "menupopup"))
            return pop
    return None


def aplanar_menubar_arbol(man):
    """F3.3: aplana menubar_arbol a [(macro, label, ruta, condicional)]; ruta=() es el nivel 1
    de Escritura y ruta=(submenu_id,) el interior de ese submenu. Los condicionales G7
    (si_g7) quedan fuera de lo exigido (menubar_requeridos_derivados)."""
    hojas = []

    def rec(nodos, ruta):
        for n in nodos or []:
            if n.get("separador"):
                continue
            if "submenu" in n:
                rec(n.get("items", []), ruta + (n["submenu"],))
            elif "macro" in n:
                hojas.append((n["macro"], n.get("label", ""), ruta, bool(n.get("si_g7"))))

    rec(man.get("menubar_arbol"), ())
    return hojas


def menubar_requeridos_derivados(man):
    """{macro: label} de las 27 incondicionales, derivadas aplanando menubar_arbol."""
    return {m: lb for (m, lb, _r, g) in aplanar_menubar_arbol(man) if not g}


def _mnemotecnico(label):
    i = (label or "").find("~")
    return label[i + 1].lower() if 0 <= i < len(label or "") - 1 else None


def _recorrer_popup(pop, ruta=()):
    """Recorrido recursivo de un popup: (hojas, cabeceras) como (ruta, id, label).
    En las cabeceras, ruta es el popup padre; en las hojas, el popup que las contiene."""
    hojas, cabeceras = [], []

    def rec(p, r):
        for h in p:
            if h.tag == q(NS_MENU, "menuitem"):
                hojas.append((r, h.get(q(NS_MENU, "id")) or "", h.get(q(NS_MENU, "label")) or ""))
            elif h.tag == q(NS_MENU, "menu"):
                sub_id = h.get(q(NS_MENU, "id")) or ""
                cabeceras.append((r, sub_id, h.get(q(NS_MENU, "label")) or ""))
                subpop = h.find(q(NS_MENU, "menupopup"))
                if subpop is not None:
                    rec(subpop, r + (sub_id,))

    rec(pop, ruta)
    return hojas, cabeceras


def _estado_menubar(ruta, man):
    """F3.3 (estricto, recursivo): presencia, unicidad en todo el subarbol Escritura, ruta
    correcta (6 diarias en nivel 1, resto en su submenu), etiqueta del manifiesto, ~
    unico por nivel y cabeceras de submenu (id+label, exactamente una en nivel 1).
    Condicionales G7: ausentes OK; si estan, una sola vez en Plant~illas con su etiqueta.
    Orden y separadores NO se exigen."""
    if not os.path.exists(ruta):
        return ("DRIFT", "menubar.xml ausente (lo debe recrear el instalador)")
    try:
        raiz = ET.parse(ruta).getroot()
    except Exception as e:
        return ("ILEGIBLE", "XML invalido: %s" % e)
    pop = _popup_escritura(raiz, man)
    if pop is None:
        return ("DRIFT", "no existe el submenu Escritura")
    if not man.get("menubar_arbol"):
        return ("DRIFT", "manifiesto sin menubar_arbol (F3.3): copia el ui_manifest.json nuevo al perfil")
    hojas, cabeceras = _recorrer_popup(pop)
    problemas = []
    presentes_cond = 0
    for macro, label, ruta_esp, condicional in aplanar_menubar_arbol(man):
        occ = [(r, lb) for (r, i, lb) in hojas if i == _href_macro(macro)]
        if condicional:
            if len(occ) > 1:
                problemas.append("%s repetida x%d" % (macro, len(occ)))
            elif occ:
                presentes_cond += 1
                if occ[0][0] != ruta_esp or occ[0][1] != label:
                    problemas.append("%s (condicional G7) mal ubicada o con otra etiqueta" % macro)
            continue
        if len(occ) != 1:
            problemas.append("%s aparece %d veces" % (macro, len(occ)))
        elif occ[0][0] != ruta_esp:
            problemas.append("%s en ruta %r (esperada %r)" % (macro, occ[0][0], ruta_esp))
        elif occ[0][1] != label:
            problemas.append("%s con etiqueta %r (esperada %r)" % (macro, occ[0][1], label))
    for n in man["menubar_arbol"]:
        if "submenu" not in n:
            continue
        occ = [(r, lb) for (r, i, lb) in cabeceras if i == n["submenu"]]
        if len(occ) != 1:
            problemas.append("submenu %s aparece %d veces" % (n["submenu"], len(occ)))
        elif occ[0][0] != () or occ[0][1] != n["label"]:
            problemas.append("submenu %s mal ubicado o con otra etiqueta" % n["submenu"])
    por_nivel = {}
    for (r, _i, lb) in hojas + cabeceras:
        mn = _mnemotecnico(lb)
        if mn:
            por_nivel.setdefault(r, []).append(mn)
    for r, mns in por_nivel.items():
        repet = sorted({x for x in mns if mns.count(x) > 1})
        if repet:
            problemas.append("mnemotecnicos ~ duplicados en nivel %r: %s" % (r, ", ".join(repet)))
    if problemas:
        return ("DRIFT", "Escritura agrupado: " + "; ".join(problemas))
    req = menubar_requeridos_derivados(man)
    return ("OK", "submenu Escritura agrupado con las %d funciones requeridas (+%d condicionales G7 presentes)"
            % (len(req), presentes_cond))


def _buscar_submenu(pop_raiz, sub_id, man):
    """(menu, menupopup) del submenu sub_id hijo directo de pop_raiz; crea el submenu en la
    forma nativa (<menu:menu><menu:menupopup>) si falta y devuelve lo creado."""
    for h in pop_raiz:
        if h.tag == q(NS_MENU, "menu") and h.get(q(NS_MENU, "id")) == sub_id:
            subpop = h.find(q(NS_MENU, "menupopup"))
            if subpop is None:
                subpop = ET.SubElement(h, q(NS_MENU, "menupopup"))
            return h, subpop
    label = ""
    for n in man.get("menubar_arbol", []):
        if n.get("submenu") == sub_id:
            label = n.get("label", "")
            break
    menu_nuevo = ET.Element(q(NS_MENU, "menu"))
    menu_nuevo.set(q(NS_MENU, "id"), sub_id)
    menu_nuevo.set(q(NS_MENU, "label"), label)
    subpop = ET.SubElement(menu_nuevo, q(NS_MENU, "menupopup"))
    pop_raiz.append(menu_nuevo)
    return menu_nuevo, subpop


def _reparar_menubar(ruta, man):
    """F3.3: inserta SOLO las macros ausentes en todo el subarbol, en su popup destino
    (creando el submenu si falta); nunca mueve ni duplica las mal ubicadas/duplicadas,
    que quedan como DRIFT residual para que la reinstalacion las arregle."""
    if not os.path.exists(ruta):
        return "menubar.xml ausente: no se puede parchear (ejecuta el instalador)"
    arbol = ET.parse(ruta)
    raiz = arbol.getroot()
    pop = _popup_escritura(raiz, man)
    if pop is None:
        return "sin submenu Escritura: no se toca (ejecuta el instalador)"
    hojas, _cab = _recorrer_popup(pop)
    ids = {i for (_r, i, _lb) in hojas}
    faltan = [(m, lb, r) for (m, lb, r, g) in aplanar_menubar_arbol(man)
              if not g and _href_macro(m) not in ids]
    if not faltan:
        return "menubar.xml ya estaba completo"
    agregados = []
    for macro, label, ruta_esp in faltan:
        if ruta_esp:
            _menu_sub, destino = _buscar_submenu(pop, ruta_esp[0], man)
        else:
            destino = pop
        # insertar antes del ultimo separador del popup destino si existe; si no, al final
        idx = len(list(destino))
        for i, h in enumerate(list(destino)):
            if h.tag == q(NS_MENU, "menuseparator"):
                idx = i
        it = ET.Element(q(NS_MENU, "menuitem"))
        it.set(q(NS_MENU, "id"), _href_macro(macro))
        it.set(q(NS_MENU, "label"), label)
        destino.insert(idx, it)
        agregados.append(macro)
    _serializar_atomico(ruta, arbol)
    return "menubar.xml parcheado (agregados: %s)" % ", ".join(agregados)


# ---------------------------------------------------------------- verificar / reparar

def verificar(user_dir, man=None):
    """Solo lectura. Devuelve (filas, nº de derivas)."""
    man = man or cargar_manifest()
    filas = []
    derivas = 0
    xcu = os.path.join(user_dir, "registrymodifications.xcu")
    if not os.path.exists(xcu):
        filas.append("DRIFT  XCU completo               -> registrymodifications.xcu AUSENTE")
        return filas, 1
    try:
        root = ET.parse(xcu).getroot()
    except Exception as e:
        filas.append("DRIFT  XCU completo               -> XML invalido: %s" % e)
        return filas, 1
    for clave, actual, esperado in _valor_efectivo(root, man):
        if actual == esperado:
            filas.append("OK     %-38s = %s" % (clave, esperado))
        else:
            derivas += 1
            filas.append("DRIFT  %-38s actual=%r esperado=%r" % (clave, actual, esperado))
    est, det = _estado_standardbar(os.path.join(user_dir, man["standardbar_rel"]), man)
    if est != "OK":
        derivas += 1
    filas.append("%-7s standardbar.xml              -> %s" % (est, det))
    est, det = _estado_menubar(os.path.join(user_dir, man["menubar_rel"]), man)
    if est != "OK":
        derivas += 1
    filas.append("%-7s menubar.xml                 -> %s" % (est, det))
    return filas, derivas


def _respaldar(user_dir, man, xcu, stdbar, menubar):
    base = dir_respaldos(user_dir)
    dest = os.path.join(base, datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    os.makedirs(dest, exist_ok=True)
    for ruta in (xcu, stdbar, menubar):
        if os.path.exists(ruta):
            shutil.copy2(ruta, os.path.join(dest, os.path.basename(ruta)))
    # rotacion: conservar los 20 mas recientes
    try:
        dirs = sorted(d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)))
        for vieja in dirs[:-20]:
            shutil.rmtree(os.path.join(base, vieja), ignore_errors=True)
    except Exception:
        pass
    return dest


def reparar(user_dir, man=None, forzar=False):
    """Reaplica la UI del manifiesto. Devuelve (filas, codigo): 0 limpio, 2 deriva residual, 3 abortado por guarda.

    No-op interno (F2.1): si verificar-ui muestra 0 derivas, no reescribe el
    XCU, no crea respaldo en respaldos/ui y no retira el .pack; devuelve 0.
    La guarda de proceso (A38) va ANTES del no-op a proposito: con soffice
    abierto, reparar-ui aborta con exit 3 aunque la UI este limpia, asi el
    contrato A38 nunca cambia. Un no-op no escribe nada de todos modos.
    """
    man = man or cargar_manifest()
    en_uso, comandos = soffice_usa_perfil(user_dir)
    if en_uso and not forzar:
        return (["ABORTADO: LibreOffice esta abierto con este perfil. Cierra LibreOffice Writer "
                 "antes de ejecutar reparar-ui para evitar que sobrescriba el perfil al salir "
                 "(o usa --forzar-cierre-limpio solo en tests/sandbox).",
                 "Procesos: %s" % "; ".join(comandos)]), 3
    _filas_previas, derivas_previas = verificar(user_dir, man)
    if derivas_previas == 0:
        return (["UI limpia (verificar-ui: 0 derivas): sin reparar (no-op F2.1; "
                 "sin reescritura de XCU, sin respaldo nuevo y sin retirar .pack)"]), 0
    xcu = os.path.join(user_dir, "registrymodifications.xcu")
    stdbar = os.path.join(user_dir, man["standardbar_rel"])
    menubar = os.path.join(user_dir, man["menubar_rel"])
    respaldo = _respaldar(user_dir, man, xcu, stdbar, menubar)
    filas = ["respaldo previo: %s" % respaldo]
    if os.path.exists(xcu):
        root = ET.parse(xcu).getroot()
        _aplicar_xcu(root, man)
        _escribir_xcu_atomico(xcu, root)
        filas.append("XCU reaplicado (atomico, namespaces preservados, duplicados contradictorios fuera)")
    else:
        filas.append("XCU ausente: no se creo uno nuevo (abre LibreOffice una vez y reintenta)")
    os.makedirs(os.path.dirname(stdbar), exist_ok=True)
    tmp_bar = stdbar + ".ui-guard-tmp"
    with open(tmp_bar, "w", encoding="utf-8", newline="\n") as f:
        f.write(generar_standardbar_xml(man))
        f.flush()
        os.fsync(f.fileno())
    ET.parse(tmp_bar)  # validar antes de reemplazar
    os.replace(tmp_bar, stdbar)
    pack = os.path.join(user_dir, "pack", man["standardbar_rel"].replace("/", os.sep))
    try:
        if os.path.exists(pack):
            os.remove(pack)
    except Exception:
        pass
    filas.append("standardbar.xml reescrito (8 controles) y cache .pack retirada")
    filas.append(_reparar_menubar(menubar, man))
    finales, derivas = verificar(user_dir, man)
    filas.append("--- verificacion final ---")
    filas.extend(finales)
    return filas, (0 if derivas == 0 else 2)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ui_guard", description="Guardian de UI AQUARIUS")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nombre in ("verificar-ui", "reparar-ui"):
        p = sub.add_parser(nombre)
        p.add_argument("--perfil", default="real",
                       help="clon, real o ruta a la carpeta user del perfil (defecto: real)")
    sub.choices["reparar-ui"].add_argument(
        "--forzar-cierre-limpio", action="store_true",
        help="omite la guarda de proceso (SOLO tests/sandbox, nunca con documentos del usuario sin guardar)")
    a = ap.parse_args(argv)
    user_dir = resolver_perfil(a.perfil)
    man = cargar_manifest()
    if a.cmd == "verificar-ui":
        filas, derivas = verificar(user_dir, man)
        print("Perfil: %s" % user_dir)
        for f in filas:
            print(f)
        print("Resultado: %d deriva(s)" % derivas)
        return 0 if derivas == 0 else 2
    filas, codigo = reparar(user_dir, man, forzar=a.forzar_cierre_limpio)
    for f in filas:
        print(f)
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
