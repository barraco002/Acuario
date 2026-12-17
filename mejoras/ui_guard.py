# -*- coding: utf-8 -*-
"""Guardián y Gestor de Espacios de Trabajo AQUARIUS v2 (verificar-ui / reparar-ui).

Evolución no destructiva:
- Respeta el espacio de trabajo activo guardado en <user_dir>/config/aquarius_workspace.json:
    * word          (Default): Ribbon nativo (Tabbed), regla toggleable, cero poda de barras.
    * word_compacto          : Ribbon compacto (TabbedCompact) para maximizar área vertical.
    * clasico                : LibreOffice Writer estándar completo (Default).
    * aquarius               : Modo minimalista opcional de 1 fila (barra podada de 8 controles).
- Fuente de paletas: mejoras/aquarius_theme.json (v2) vía estudio_temas.py; nunca elimina
  esquemas existentes en ColorSchemes al aplicar un tema.
- Solo biblioteca estándar: corre con el Python del sistema, con LibreOffice CERRADO.

  verificar-ui [--perfil clon|real|<ruta user>]
  reparar-ui   [--perfil ...] [--espacio ...] [--tema ...] [--reglas true|false] [--forzar-cierre-limpio]
  cambiar-espacio --espacio word|word_compacto|clasico|aquarius [--tema ...] [--reglas ...] [--perfil ...]
  esperar-y-relanzar --pid <pid> --perfil <user_dir> [--reabrir <ruta>...]
"""
import argparse
import copy
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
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

ESPACIOS_VALIDOS = ("word", "word_compacto", "clasico", "aquarius")
DEFAULT_WORKSPACE = "word"
DEFAULT_THEME = "word_gris_oscuro"

TOOLBAR_MODE_PATH = "/org.openoffice.Office.UI.ToolbarMode"
TOOLBAR_WRITER_APP_PATH = "/org.openoffice.Office.UI.ToolbarMode/Applications/org.openoffice.Office.UI.ToolbarMode:Application['Writer']"


def q(ns, tag):
    return "{%s}%s" % (ns, tag)


def _cargar_estudio_temas():
    import importlib.util
    for ruta in (os.path.join(AQUI, "estudio_temas.py"),
                 os.path.join(os.path.dirname(AQUI), "mejoras", "estudio_temas.py")):
        if os.path.exists(ruta):
            spec = importlib.util.spec_from_file_location("estudio_temas_ug", ruta)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    return None


def _ruta_theme_json():
    for ruta in (os.path.join(AQUI, "aquarius_theme.json"),
                 os.path.join(os.path.dirname(AQUI), "mejoras", "aquarius_theme.json")):
        if os.path.exists(ruta):
            return ruta
    return None


# ---------------------------------------------------------------- manifiesto/perfil/estado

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


def ruta_estado_workspace(user_dir):
    return os.path.join(user_dir, "config", "aquarius_workspace.json")


def estado_workspace_defecto():
    return {
        "version": 2,
        "workspace": DEFAULT_WORKSPACE,
        "theme": DEFAULT_THEME,
        "show_rulers": False,
        "show_statusbar": True,
        "show_hud": True,
        "session_goal_words": 500,
        "dialogue_style": "raya",
        "page_preset": "word_a4",
        "application_appearance_override": None,
        "symbol_style_override": None,
    }


def cargar_estado_workspace(user_dir):
    estado = estado_workspace_defecto()
    ruta = ruta_estado_workspace(user_dir)
    if os.path.exists(ruta):
        try:
            with open(ruta, encoding="utf-8") as f:
                leido = json.load(f)
            if isinstance(leido, dict):
                for k, v in leido.items():
                    if v is not None:
                        estado[k] = v
                estado["_implicito"] = False
                if estado.get("workspace") not in ESPACIOS_VALIDOS:
                    estado["workspace"] = DEFAULT_WORKSPACE
                return estado
        except Exception:
            pass
    estado["_implicito"] = True
    return estado


def escribir_estado_workspace(user_dir, estado):
    ruta = ruta_estado_workspace(user_dir)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    limpio = estado_workspace_defecto()
    for k, v in (estado or {}).items():
        if not k.startswith("_") and v is not None:
            limpio[k] = v
    if limpio.get("workspace") not in ESPACIOS_VALIDOS:
        limpio["workspace"] = DEFAULT_WORKSPACE
    try:
        apar_override = int(limpio.get("application_appearance_override")) if limpio.get("application_appearance_override") is not None else None
    except Exception:
        apar_override = None
    limpio["application_appearance_override"] = apar_override if apar_override in (1, 2) else None
    icono_override = limpio.get("symbol_style_override")
    limpio["symbol_style_override"] = str(icono_override).strip() or None if isinstance(icono_override, str) else None
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(limpio, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, ruta)
    return ruta


def construir_manifiesto_efectivo(man_base, estado, ruta_temas=None):
    """Construye el manifiesto efectivo (sin mutar man_base) según workspace + theme + preferencias."""
    man = copy.deepcopy(man_base)
    ws = (estado or {}).get("workspace") or DEFAULT_WORKSPACE
    if ws not in ESPACIOS_VALIDOS:
        ws = DEFAULT_WORKSPACE
    tema_id = (estado or {}).get("theme") or DEFAULT_THEME
    show_rulers = bool((estado or {}).get("show_rulers", False))
    show_statusbar = bool((estado or {}).get("show_statusbar", True))

    et_mod = _cargar_estudio_temas()
    ruta_json = ruta_temas or _ruta_theme_json()
    tema_obj = None
    if et_mod and ruta_json and os.path.exists(ruta_json):
        try:
            tema_obj = et_mod.resolver_tema(tema_id, ruta_json)
        except Exception:
            tema_obj = None

    if tema_obj and tema_obj.get("palette"):
        sch_name = tema_obj.get("scheme_name") or "AQUARIUS"
        if et_mod and hasattr(et_mod, "icono_efectivo"):
            sym = et_mod.icono_efectivo(estado, tema_obj)
        else:
            sym = tema_obj.get("symbol_style") or "colibre_dark_svg"
        if et_mod and hasattr(et_mod, "apariencia_efectiva"):
            app_app = str(et_mod.apariencia_efectiva(estado, tema_obj))
        else:
            app_app = str(tema_obj.get("application_appearance", 2))
        lo_theme = str(tema_obj.get("libreoffice_theme", 1))
        use_white = "true" if tema_obj.get("use_only_white_doc", False) else "false"
        visibles = tema_obj.get("visibles") or {"Links": True, "LinksVisited": True, "Shadow": True}
        hijos = []
        for k, hx in tema_obj["palette"].items():
            try:
                dec = str(int(str(hx).strip().lstrip("#"), 16))
            except Exception:
                continue
            hijos.append({"node": k, "prop": "Color", "value": dec})
        for k, vbool in visibles.items():
            hijos.append({"node": k, "prop": "IsVisible", "value": "true" if vbool else "false"})
        man["xcu_scheme"] = {
            "path": "/org.openoffice.Office.UI/ColorScheme/ColorSchemes",
            "node": sch_name,
            "hijos": hijos,
        }
    else:
        sch_name = (man.get("xcu_scheme") or {}).get("node", "AQUARIUS")
        sym = "sifr_dark_svg"
        app_app = "2"
        lo_theme = "1"
        use_white = "false"

    # Overrides explícitos también valen si el tema no pudo resolverse.
    _ov_ap = (estado or {}).get("application_appearance_override")
    try:
        if _ov_ap is not None and int(_ov_ap) in (1, 2):
            app_app = str(int(_ov_ap))
    except Exception:
        pass
    _ov_ic = (estado or {}).get("symbol_style_override")
    if isinstance(_ov_ic, str) and _ov_ic.strip():
        _validos_ic = None
        try:
            _validos_ic = {c[0] for c in (et_mod.ICONOS_DISPONIBLES if et_mod else ())}
        except Exception:
            _validos_ic = None
        if _validos_ic is None or _ov_ic.strip() in _validos_ic:
            sym = _ov_ic.strip()

    rulers_val = "true" if show_rulers else "false"
    status_val = "true" if show_statusbar else "false"

    # Hojas XCU comunes + ToolbarMode
    xcu_leaf = [
        {"path": "/org.openoffice.Office.UI/ColorScheme", "name": "CurrentColorScheme", "value": sch_name},
        {"path": "/org.openoffice.Office.Common/Misc", "name": "SymbolStyle", "value": sym},
        {"path": "/org.openoffice.Office.Common/Appearance", "name": "LibreOfficeTheme", "value": lo_theme},
        {"path": "/org.openoffice.Office.Common/Appearance", "name": "ApplicationAppearance", "value": app_app},
        {"path": "/org.openoffice.Office.Common/Appearance", "name": "UseOnlyWhiteDocBackground", "value": use_white},
        {"path": "/org.openoffice.Office.Writer/Layout/Window", "name": "ShowRulers", "value": rulers_val},
        {"path": "/org.openoffice.Office.Writer/Layout/Window", "name": "HorizontalRuler", "value": rulers_val},
        {"path": "/org.openoffice.Office.Writer/Layout/Window", "name": "VerticalRuler", "value": rulers_val},
    ]

    if ws == "word":
        xcu_leaf.extend([
            {"path": TOOLBAR_MODE_PATH, "name": "ActiveWriter", "value": "notebookbar.ui"},
            {"path": TOOLBAR_WRITER_APP_PATH, "name": "Active", "value": "notebookbar.ui"},
        ])
        man["standardbar_modo"] = "nativo"
        man["xcu_states"] = [
            {"resource": "private:resource/statusbar/statusbar", "props": {"Visible": status_val}},
        ]
        man["xcu_data_token"] = {}
    elif ws == "word_compacto":
        xcu_leaf.extend([
            {"path": TOOLBAR_MODE_PATH, "name": "ActiveWriter", "value": "notebookbar_compact.ui"},
            {"path": TOOLBAR_WRITER_APP_PATH, "name": "Active", "value": "notebookbar_compact.ui"},
        ])
        man["standardbar_modo"] = "nativo"
        man["xcu_states"] = [
            {"resource": "private:resource/statusbar/statusbar", "props": {"Visible": status_val}},
        ]
        man["xcu_data_token"] = {}
    elif ws == "clasico":
        xcu_leaf.extend([
            {"path": TOOLBAR_WRITER_APP_PATH, "name": "Active", "value": "Default"},
        ])
        man["standardbar_modo"] = "nativo"
        man["xcu_states"] = [
            {"resource": "private:resource/toolbar/standardbar", "props": {"Visible": "true", "Docked": "true"}},
            {"resource": "private:resource/toolbar/textobjectbar", "props": {"Visible": "true", "ContextSensitive": "true"}},
            {"resource": "private:resource/statusbar/statusbar", "props": {"Visible": status_val}},
        ]
        man["xcu_data_token"] = {}
    else:  # aquarius (minimalista opcional)
        xcu_leaf.extend([
            {"path": TOOLBAR_WRITER_APP_PATH, "name": "Active", "value": "Default"},
            {"path": "/org.openoffice.Office.Views/Windows/org.openoffice.Office.Views:WindowType['swriter/10336']", "name": "Visible", "value": "false"},
        ])
        man["standardbar_modo"] = "podado"
        man["xcu_states"] = list(man_base.get("xcu_states") or [])

    man["xcu_leaf"] = xcu_leaf
    man["_workspace"] = ws
    man["_theme"] = tema_id
    return man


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
        return True, ["no se pudo comprobar si LibreOffice está abierto (wmic y PowerShell fallaron)"]
    padre = user_dir.replace("\\", "/").rstrip("/").rsplit("/", 1)[0].lower() if user_dir else ""
    patron = re.compile(re.escape(padre) + r"(?![-\w.])") if padre else None
    es_real = _es_real(user_dir)
    comandos = []
    for linea in salida.splitlines():
        if "CommandLine=" not in linea:
            continue
        cmd = linea.split("=", 1)[1].strip()
        comandos.append(cmd)
        if not cmd:
            return True, comandos + ["(un soffice.bin sin línea de comando legible)"]
        c = cmd.replace("\\", "/").lower()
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
    return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""


def _items(root):
    return [h for h in root if _loc(h) == "item"]


def _props_de(el):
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
    """Devuelve [(clave, actual_o_None, esperado)] para cada entrada XCU del manifiesto."""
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
    sch_props = {}
    for _idx, it in sch_items:
        for nodo in it:
            if _loc(nodo) == "node" and nodo.get(q(NS_OOR, "name")) == sch.get("node"):
                for hijo in nodo:
                    if _loc(hijo) == "node":
                        h_name = hijo.get(q(NS_OOR, "name"))
                        for nm, val in _props_de(hijo):
                            sch_props[(h_name, nm)] = val
    # También soportar forma plana si LibreOffice reserializó ColorScheme['<node>']/<prop>
    sch_pref = "%s/org.openoffice.Office.UI:ColorScheme['%s']/" % (sch.get("path", ""), sch.get("node", ""))
    if sch.get("node"):
        for p, lst in por_path.items():
            if p and p.startswith(sch_pref):
                h_name = p[len(sch_pref):]
                for _idx, it in lst:
                    for nm, val in _props_de(it):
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

    ev_path = man.get("events_path") or ""
    if ev_path and man.get("xcu_events"):
        ev_items = por_path.get(ev_path, ())
        ev_pref = ev_path + "/"
        ev_leaf = [
            (p, idx, it)
            for p, lst in por_path.items()
            if p and p.startswith(ev_pref)
            for idx, it in lst
        ]
        for ev in man.get("xcu_events", []):
            enom = ev["event"]
            suf_ev = "BindingType['%s']" % enom
            suf_ev2 = "['%s']" % enom
            hallados_ev = []
            for idx, it in ev_items:
                for nodo in it:
                    if _loc(nodo) == "node" and nodo.get(q(NS_OOR, "name")) == enom:
                        hallados_ev.append((idx, nodo))
            for p, idx, it in ev_leaf:
                if p.endswith(suf_ev) or p.endswith(suf_ev2):
                    hallados_ev.append((idx, it))
            hallados_ev.sort(key=lambda par: par[0])
            act_url = None
            for _idx, el in hallados_ev:
                for nm, val in _props_de(el):
                    if nm == "BindingURL":
                        act_url = val
            filas.append(("ApplicationEvent %s" % enom, act_url, ev["url"]))
    return filas


def _nuevo_item(path):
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
    items = _items(root)
    # 0) Token del blob Data del lateral (solo si xcu_data_token está activo en el espacio).
    tok = man.get("xcu_data_token") or {}
    if tok.get("path"):
        for it in _items(root):
            if it.get(q(NS_OOR, "path")) == tok["path"]:
                for nm, val in _props_de(it):
                    if nm == tok["name"] and val:
                        nuevo = re.sub(r"^V2,V,", "V2,H,", val, count=1)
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
            items.append(it)
    # 2) Esquema de color: upsert SOLO del esquema destino (preserva otros esquemas).
    sch = man.get("xcu_scheme") or {}
    if sch.get("hijos"):
        nodo_item = None
        nodo_esq = None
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
        # Limpiar items planos sueltos de ESE esquema si los hubiera para evitar conflicto con el nodo replace
        sch_pref = "%s/org.openoffice.Office.UI:ColorScheme['%s']/" % (sch["path"], sch["node"])
        for it in list(_items(root)):
            p = it.get(q(NS_OOR, "path")) or ""
            if p.startswith(sch_pref):
                root.remove(it)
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
            sufijo = "WindowStateType['%s']" % res
            for otra in list(_items(root)):
                if otra is it:
                    continue
                path = otra.get(q(NS_OOR, "path")) or ""
                if path.startswith(states_path + "/") and path.endswith(sufijo) and any(nm in s["props"] for nm, _ in _props_de(otra)):
                    root.remove(otra)
    # 4) ApplicationEvents/Bindings: autolanzador de HUD y sincronizacion Google Docs al guardar.
    ev_path = man.get("events_path")
    if ev_path and man.get("xcu_events"):
        for ev in man.get("xcu_events", []):
            enom = ev["event"]
            eurl = ev["url"]
            ev_nodos = []
            for it in _items(root):
                if it.get(q(NS_OOR, "path")) == ev_path:
                    if any(_loc(nodo) == "node" and nodo.get(q(NS_OOR, "name")) == enom for nodo in it):
                        ev_nodos.append(it)
            if ev_nodos:
                it0 = ev_nodos[0]
                nodo = [n for n in it0 if _loc(n) == "node" and n.get(q(NS_OOR, "name")) == enom][0]
                _fijar_prop(nodo, "BindingURL", eurl)
                for sobra in ev_nodos[1:]:
                    root.remove(sobra)
            else:
                it = _nuevo_item(ev_path)
                nodo = ET.SubElement(it, "node")
                nodo.set(q(NS_OOR, "name"), enom)
                nodo.set(q(NS_OOR, "op"), "replace")
                _fijar_prop(nodo, "BindingURL", eurl)
                root.append(it)
            suf_ev = "['%s']" % enom
            for otra in list(_items(root)):
                p_o = otra.get(q(NS_OOR, "path")) or ""
                if p_o.startswith(ev_path + "/") and p_o.endswith(suf_ev):
                    root.remove(otra)
    return root


def _serializar_atomico(ruta, tree, expandir_value=False):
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
    ET.parse(tmp)
    os.replace(tmp, ruta)


def _escribir_xcu_atomico(ruta, root):
    _serializar_atomico(ruta, ET.ElementTree(root), expandir_value=True)


# ---------------------------------------------------------------- standardbar/menubar

def _href_macro(nombre):
    return "vnd.sun.star.script:Escritura.Escritura.%s?language=Basic&location=application" % nombre


def standardbar_esperada(man):
    seq = [_href_macro(b["macro"]) for b in man["standardbar_bloque1"]]
    seq.append(None)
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


def es_standardbar_podada(ruta, man):
    if not os.path.exists(ruta):
        return False
    try:
        raiz = ET.parse(ruta).getroot()
    except Exception:
        return False
    seq = []
    for h in raiz:
        if h.tag == q(NS_TOOLBAR, "toolbarseparator"):
            seq.append(None)
        elif h.tag == q(NS_TOOLBAR, "toolbaritem"):
            seq.append(h.get(q(NS_XLINK, "href")))
    return seq == standardbar_esperada(man)


def _estado_standardbar(ruta, man):
    modo = man.get("standardbar_modo", "podado")
    if modo == "nativo":
        if es_standardbar_podada(ruta, man):
            return ("DRIFT", "standardbar podada de Aquarius presente en espacio no destructivo (debe retirarse)")
        if not os.path.exists(ruta):
            return ("OK", "barra estandar nativa intacta (sin poda destructiva)")
        return ("OK", "standardbar.xml personalizado del usuario preservado")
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
            return menu.find(q(NS_MENU, "menupopup"))
    return None


def aplanar_menubar_arbol(man):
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
    return {m: lb for (m, lb, _r, g) in aplanar_menubar_arbol(man) if not g}


def _mnemotecnico(label):
    i = (label or "").find("~")
    return label[i + 1].lower() if 0 <= i < len(label or "") - 1 else None


def _recorrer_popup(pop, ruta=()):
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

def _resolver_manifiesto_para_perfil(user_dir, man):
    if man is not None:
        # Si existe aquarius_workspace.json en el perfil, el estado del usuario gobierna.
        if os.path.exists(ruta_estado_workspace(user_dir)):
            return construir_manifiesto_efectivo(man, cargar_estado_workspace(user_dir))
        # Si man ya trae standardbar_modo o viene de pruebas sintéticas sin workspace JSON, respetarlo.
        return man
    base = cargar_manifest()
    estado = cargar_estado_workspace(user_dir)
    return construir_manifiesto_efectivo(base, estado)


def verificar(user_dir, man=None):
    """Solo lectura. Devuelve (filas, nº de derivas)."""
    man = _resolver_manifiesto_para_perfil(user_dir, man)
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
    try:
        dirs = sorted(d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)))
        for vieja in dirs[:-20]:
            shutil.rmtree(os.path.join(base, vieja), ignore_errors=True)
    except Exception:
        pass
    return dest


def reparar(user_dir, man=None, forzar=False):
    """Reaplica la UI del manifiesto efectivo. Devuelve (filas, codigo): 0 limpio, 2 deriva residual, 3 abortado."""
    man = _resolver_manifiesto_para_perfil(user_dir, man)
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
        filas.append("XCU reaplicado (atomico, namespaces y esquemas existentes preservados)")
    else:
        filas.append("XCU ausente: no se creo uno nuevo (abre LibreOffice una vez y reintenta)")

    pack = os.path.join(user_dir, "pack", man["standardbar_rel"].replace("/", os.sep))
    if man.get("standardbar_modo", "podado") == "nativo":
        if es_standardbar_podada(stdbar, man):
            try:
                os.remove(stdbar)
            except Exception:
                pass
            try:
                if os.path.exists(pack):
                    os.remove(pack)
            except Exception:
                pass
            filas.append("standardbar podada de Aquarius retirada (modo nativo no destructivo)")
        else:
            filas.append("standardbar nativo/usuario intacto")
    else:
        os.makedirs(os.path.dirname(stdbar), exist_ok=True)
        tmp_bar = stdbar + ".ui-guard-tmp"
        with open(tmp_bar, "w", encoding="utf-8", newline="\n") as f:
            f.write(generar_standardbar_xml(man))
            f.flush()
            os.fsync(f.fileno())
        ET.parse(tmp_bar)
        os.replace(tmp_bar, stdbar)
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


def cambiar_espacio(user_dir, espacio=None, tema=None, reglas=None, statusbar=None, forzar=False):
    estado = cargar_estado_workspace(user_dir)
    if espacio is not None:
        if espacio not in ESPACIOS_VALIDOS:
            raise ValueError("Espacio no valido: %r" % espacio)
        estado["workspace"] = espacio
    if tema is not None:
        estado["theme"] = tema
    if reglas is not None:
        estado["show_rulers"] = bool(reglas)
    if statusbar is not None:
        estado["show_statusbar"] = bool(statusbar)
    escribir_estado_workspace(user_dir, estado)
    return reparar(user_dir, man=None, forzar=forzar)


# ---------------------------------------------------------------- recarga segura

def _pid_vivo(pid):
    if not pid:
        return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x1000, False, int(pid))
            if not h:
                return False
            cod = wintypes.DWORD(0)
            ok = k32.GetExitCodeProcess(h, ctypes.byref(cod))
            k32.CloseHandle(h)
            return bool(ok) and cod.value == 259
        except Exception:
            return False
    return False


def esperar_y_relanzar(pid_espera, user_dir, reabrir=()):
    """Espera a que termine soffice.bin (máx 30s), aplica workspace en XCU y relanza Writer."""
    t0 = time.time()
    while time.time() - t0 < 30.0:
        if not _pid_vivo(pid_espera):
            en_uso, _ = soffice_usa_perfil(user_dir)
            if not en_uso:
                break
        time.sleep(0.25)
    time.sleep(0.3)
    filas, codigo = reparar(user_dir, man=None, forzar=False)
    soffice = r"D:\LibreOffice\program\soffice.bin"
    if not os.path.exists(soffice):
        soffice = r"D:\LibreOffice\program\soffice.exe"
    cmd = [soffice]
    if not _es_real(user_dir):
        raiz = os.path.dirname(user_dir) if os.path.basename(user_dir).lower() == "user" else user_dir
        url = "file:///" + raiz.replace("\\", "/")
        cmd.append("-env:UserInstallation=" + url)
    cmd.append("--writer")
    for r in (reabrir or []):
        if r:
            cmd.append(r)
    subprocess.Popen(cmd, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return filas, codigo


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ui_guard", description="Guardian y Gestor de Espacios AQUARIUS v2")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nombre in ("verificar-ui", "reparar-ui", "cambiar-espacio"):
        p = sub.add_parser(nombre)
        p.add_argument("--perfil", default="real",
                       help="clon, real o ruta a la carpeta user del perfil (defecto: real)")
    for nombre in ("reparar-ui", "cambiar-espacio"):
        sub.choices[nombre].add_argument(
            "--forzar-cierre-limpio", action="store_true",
            help="omite la guarda de proceso (SOLO tests/sandbox)")
        sub.choices[nombre].add_argument("--espacio", choices=ESPACIOS_VALIDOS, default=None)
        sub.choices[nombre].add_argument("--tema", default=None)
        sub.choices[nombre].add_argument("--reglas", choices=("true", "false"), default=None)
        sub.choices[nombre].add_argument("--statusbar", choices=("true", "false"), default=None)

    p_rel = sub.add_parser("esperar-y-relanzar")
    p_rel.add_argument("--pid", type=int, required=True)
    p_rel.add_argument("--perfil", required=True)
    p_rel.add_argument("--reabrir", nargs="*", default=[])

    a = ap.parse_args(argv)
    user_dir = resolver_perfil(a.perfil)

    if a.cmd == "esperar-y-relanzar":
        filas, codigo = esperar_y_relanzar(a.pid, user_dir, a.reabrir)
        for f in filas:
            print(f)
        return codigo

    if a.cmd == "verificar-ui":
        man = cargar_manifest()
        filas, derivas = verificar(user_dir, man)
        print("Perfil: %s" % user_dir)
        for f in filas:
            print(f)
        print("Resultado: %d deriva(s)" % derivas)
        return 0 if derivas == 0 else 2

    if a.cmd == "cambiar-espacio" or any(getattr(a, k, None) is not None for k in ("espacio", "tema", "reglas", "statusbar")):
        reg = None if a.reglas is None else (a.reglas == "true")
        sb = None if a.statusbar is None else (a.statusbar == "true")
        filas, codigo = cambiar_espacio(
            user_dir,
            espacio=a.espacio,
            tema=a.tema,
            reglas=reg,
            statusbar=sb,
            forzar=a.forzar_cierre_limpio,
        )
    else:
        filas, codigo = reparar(user_dir, man=None, forzar=a.forzar_cierre_limpio)
    for f in filas:
        print(f)
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
