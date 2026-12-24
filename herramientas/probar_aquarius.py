# -*- coding: utf-8 -*-
# F3.1: identidad AQUARIUS centralizada (mejoras\aquarius_theme.json es la fuente unica).
# Python del sistema:
#   python herramientas\probar_aquarius.py [--perfil clon] [--user RUTA]
# Sale con codigo = numero de FAIL. Antes de F3.1 (Dark Castle) debe dar FAIL en AQ01-AQ09 (RED).
import argparse, hashlib, json, os, re, sys, zipfile

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
resultados = []


def res(estado, ident, desc, detalle=""):
    resultados.append(estado)
    print("%-8s %-5s %s%s" % (estado, ident, desc, ("  -> " + str(detalle)) if detalle else ""))


def ok(cond, ident, desc, detalle=""):
    res("PASS" if cond else "FAIL", ident, desc, "" if cond else detalle)


def lum(hexcol):
    h = hexcol.lstrip("#")
    r, g, b = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def cr(a, b):
    return (max(lum(a), lum(b)) + 0.05) / (min(lum(a), lum(b)) + 0.05)


def dec(hexcol):
    return int(hexcol.lstrip("#"), 16)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", default="clon")
    ap.add_argument("--user", default=None)
    ap.add_argument("--solo-fuente", action="store_true",
                    help="omite AQ07-AQ09 (sin perfil instalado, p. ej. CI)")
    a = ap.parse_args()
    if a.user:
        user = os.path.abspath(a.user)
    elif a.perfil == "clon":
        user = r"D:\temp\lo-pruebas\perfil\user"
    elif a.perfil == "real":
        user = os.path.join(os.environ["APPDATA"], "LibreOffice", "4", "user")
    else:
        user = os.path.abspath(a.perfil)
        if os.path.basename(user).lower() != "user" and os.path.isdir(os.path.join(user, "user")):
            user = os.path.join(user, "user")

    ruta_json = os.path.join(PROYECTO, "mejoras", "aquarius_theme.json")
    tema = {}
    try:
        with open(ruta_json, encoding="utf-8") as f:
            tema = json.load(f)
    except Exception as e:
        ok(False, "AQ01", "aquarius_theme.json existe y parsea", e)
    pal = tema.get("palette") or {}
    est = tema.get("template_styles") or {}
    ok(tema.get("scheme_name") == "AQUARIUS" and tema.get("template_filename") == "AQUARIUS.ott",
       "AQ01", "fuente unica: esquema AQUARIUS y plantilla AQUARIUS.ott",
       "scheme=%r template=%r" % (tema.get("scheme_name"), tema.get("template_filename")))

    nucleo = {
        "DocColor": "#0D141B", "AppBackground": "#0D141B", "WindowColor": "#0D141B",
        "FaceColor": "#0D141B", "ShadowColor": "#0D141B", "FontColor": "#D8E6E8",
        "WindowTextColor": "#D7E2E5", "MenuTextColor": "#D7E2E5", "MenuBarTextColor": "#D7E2E5",
        "ButtonTextColor": "#D7E2E5", "BaseColor": "#111B23", "MenuColor": "#111B23",
        "FieldColor": "#111B23", "DisabledColor": "#111B23", "ButtonColor": "#16222C",
        "MenuHighlightColor": "#16222C", "MenuBarHighlightColor": "#16222C",
        "ActiveColor": "#1B2A35", "ActiveTextColor": "#D8E6E8", "AccentColor": "#175E68",
        "SeparatorColor": "#26343E", "MenuBorderColor": "#26343E", "InactiveBorderColor": "#26343E",
        "DocBoundaries": "#26343E", "InactiveColor": "#0D141B", "InactiveTextColor": "#A8BEC4",
        "DisabledTextColor": "#93A5AD", "Links": "#8FD8B4", "LinksVisited": "#8FB8D8",
        "Shadow": "#0D141B", "Spell": "#F28B8B", "Grammar": "#79C7E3", "SmartTags": "#8FD8B4",
    }
    mal = [k for k, v in nucleo.items() if pal.get(k) != v]
    ok(not mal and bool(pal), "AQ02", "paleta nucleo AQUARIUS (variante A) exacta en JSON", "difieren: " + ", ".join(mal))
    _vis = tema.get("visibles") or {}
    ok(_vis.get("Shadow") is False and _vis.get("Links") is True and _vis.get("LinksVisited") is True,
       "AQ02b", "visibles: Shadow false, Links/LinksVisited true", str(tema.get("visibles")))

    # AQ03 manifiesto <-> JSON: decimales generados, nunca tecleados a mano
    try:
        man = json.load(open(os.path.join(PROYECTO, "mejoras", "ui_manifest.json"), encoding="utf-8"))
        leaf = {(e["path"], e["name"]): e["value"] for e in man.get("xcu_leaf", [])}
        sch = man.get("xcu_scheme") or {}
        hijos = {(h["node"], h["prop"]): h["value"] for h in sch.get("hijos", [])}
        mal3 = []
        if leaf.get(("/org.openoffice.Office.UI/ColorScheme", "CurrentColorScheme")) != "AQUARIUS":
            mal3.append("CurrentColorScheme=%r" % leaf.get(("/org.openoffice.Office.UI/ColorScheme", "CurrentColorScheme")))
        if sch.get("node") != "AQUARIUS":
            mal3.append("node=%r" % sch.get("node"))
        for nombre, hexv in pal.items():
            if hijos.get((nombre, "Color")) != str(dec(hexv)):
                mal3.append("%s=%r esperado %s" % (nombre, hijos.get((nombre, "Color")), dec(hexv)))
        ok(not mal3, "AQ03", "ui_manifest: CurrentColorScheme/node AQUARIUS y decimales = JSON", "; ".join(mal3[:6]))
    except Exception as e:
        ok(False, "AQ03", "ui_manifest AQUARIUS", e)

    # AQ04 equivalentes claros definidos y con contraste suficiente sobre blanco
    claro = tema.get("light_equivalents") or {}
    pares_claro = [("Heading1", 3.0), ("Heading2_6", 4.5), ("Emphasis", 4.5), ("Links", 4.5), ("FontColor", 4.5), ("NotaDeEscena", 4.5)]
    mal4 = []
    for clave, minimo in pares_claro:
        v = claro.get(clave)
        if not v or cr(v, "#FFFFFF") < minimo:
            mal4.append("%s=%r (%.2f:1 < %.1f)" % (clave, v, cr(v, "#FFFFFF") if v else 0, minimo))
    ok(not mal4, "AQ04", "equivalentes claros con contraste >= minimo sobre #FFFFFF", "; ".join(mal4))

    # AQ05 autores >= 4.5:1 sobre #0D141B y overlay exacto
    # DEUDA C22: definicion unica en palette.Author1..9 (sin lista "authors" duplicada).
    autores = [pal.get("Author%d" % i) for i in range(1, 10)]
    mal5 = [c for c in autores if not c or cr(c, "#0D141B") < 4.5]
    ov = tema.get("overlay") or {}
    ov_ok = ov == {"fondo": "#111C24", "borde": "#2E5361", "texto": "#9FE3D6",
                   "fila": "#D8E6E8", "hover": "#16222C", "sprint": "#8FA6AD"}
    ok(len(autores) == 9 and all(autores) and not mal5 and ov_ok and "authors" not in tema, "AQ05",
       "9 autores (palette.Author1-9, definicion unica) >=4.5:1 sobre #0D141B y overlay AQUARIUS exacto",
       "bajos=%s overlay_ok=%s authors_key=%s" % (mal5, ov_ok, "authors" in tema))

    # AQ06 contrastes nucleo en oscuro
    pares = [("FontColor", "DocColor", 4.5), ("DisabledTextColor", "WindowColor", 4.5),
             ("DisabledTextColor", "AppBackground", 4.5), ("WriterNonPrintChars", "DocColor", 3.0),
             ("Links", "DocColor", 4.5)]
    mal6 = []
    # DEUDA A6: sin clave de paleta el contraste es FAIL explicito, nunca un PASS vacuo.
    _claves6 = {c for par in pares for c in par[:2]} | {"AccentColor"}
    for clave6 in sorted(_claves6):
        if not pal.get(clave6):
            mal6.append("falta %s" % clave6)
    for fg, bg, mn in pares:
        if pal.get(fg) and pal.get(bg) and cr(pal[fg], pal[bg]) < mn:
            mal6.append("%s/%s" % (fg, bg))
    if pal.get("AccentColor") and cr("#FFFFFF", pal["AccentColor"]) < 4.5:
        mal6.append("blanco/AccentColor")
    ok(not mal6, "AQ06", "contrastes nucleo oscuro cumplen minimos", "; ".join(mal6))

    if a.solo_fuente:
        for tid_o, desc_o in (
            ("AQ07", "clon XCU AQUARIUS (omitido con --solo-fuente)"),
            ("AQ08", "AQUARIUS.ott estilos (omitido con --solo-fuente)"),
            ("AQ09", "aquarius_theme.json instalado (omitido con --solo-fuente)"),
        ):
            res("OMITIDO", tid_o, desc_o)
    else:
        # AQ07 perfil: XCU esquema activo segun aquarius_workspace.json + nodo AQUARIUS preservado + plantilla por defecto
        try:
            esperado_cur = "AQUARIUS"
            nombre_plan = "AQUARIUS.ott"
            ws_json = os.path.join(user, "config", "aquarius_workspace.json")
            if os.path.exists(ws_json):
                try:
                    ws = json.load(open(ws_json, encoding="utf-8"))
                    tid = ws.get("theme") or tema.get("default_theme") or ""
                    if tid == "obsidian":
                        nombre_plan = tema["obsidian"]["template_filename"]
                    for bucket in ("palettes", "rescued_schemes", "custom_presets"):
                        tb = (tema.get(bucket) or {}).get(tid)
                        if isinstance(tb, dict) and tb.get("scheme_name"):
                            esperado_cur = tb["scheme_name"]
                            break
                except Exception:
                    pass
            xcu = open(os.path.join(user, "registrymodifications.xcu"), encoding="utf-8", errors="replace").read()
            # solo el item ColorSchemes (LO tambien crea un nodo AQUARIUS en "Mis plantillas")
            nodos = len(re.findall(r'ColorSchemes"><node oor:name="AQUARIUS"', xcu))
            nodo_activo = bool(re.search(r'ColorSchemes"><node oor:name="%s"' % re.escape(esperado_cur), xcu))
            mcur = re.findall(r'CurrentColorScheme[^>]*><value>([^<]+)</value>', xcu)
            mdoc = re.search(r'ColorSchemes"><node oor:name="AQUARIUS"[^>]*>(.*?)</node>\s*</item>', xcu, re.S)
            bloque = mdoc.group(1) if mdoc else ""
            mcol = re.search(r'oor:name="DocColor"[^>]*>(.*?)</node>', bloque, re.S)
            docdec = None
            if mcol:
                mm = re.search(r'oor:name="Color"[^>]*><value>(\d+)</value>', mcol.group(1))
                docdec = int(mm.group(1)) if mm else None
            mplan = re.findall(r'ooSetupFactoryTemplateFile[^>]*><value>([^<]+)</value>', xcu)
            plan_ok = bool(mplan) and mplan[-1].endswith(nombre_plan)
            ruta_plan = os.path.join(user, "template", nombre_plan)
            ok(mcur and mcur[-1] == esperado_cur and nodos == 1 and nodo_activo and docdec == dec("#0D141B") and plan_ok and os.path.exists(ruta_plan),
               "AQ07", "perfil: CurrentColorScheme=%s, nodo AQUARIUS unico (%d), DocColor=#0D141B, plantilla por defecto existe" % (esperado_cur, nodos),
               "cur=%r esperado=%r nodos=%d nodo_activo=%s docdec=%r plan=%r existe=%s" % (mcur[-1:], esperado_cur, nodos, nodo_activo, docdec, mplan[-1:], os.path.exists(ruta_plan)))
        except Exception as e:
            ok(False, "AQ07", "perfil XCU AQUARIUS", e)

        # AQ08 estilos de la plantilla AQUARIUS.ott presentes en el .ott del clon
        try:
            ruta_ott = os.path.join(user, "template", "AQUARIUS.ott")
            with zipfile.ZipFile(ruta_ott) as z:
                todo = z.read("styles.xml").decode("utf-8", "replace") + z.read("content.xml").decode("utf-8", "replace")
            faltan = [c for c in ("#7DD3C7", "#8FB8D8", "#79C7E3", "#8FD8B4", "#A8BEC4") if c.lower() not in todo.lower()]
            ok(not faltan and "Segoe UI" in todo and 'fo:line-height="150%"' in todo,
               "AQ08", "AQUARIUS.ott: colores de estilos, Segoe UI y 150%", "faltan " + ", ".join(faltan))
        except Exception as e:
            ok(False, "AQ08", "AQUARIUS.ott estilos", e)

        # AQ09 JSON instalado en Scripts\python identico al fuente
        try:
            inst = os.path.join(user, "Scripts", "python", "aquarius_theme.json")
            h = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
            ok(os.path.exists(inst) and h(inst) == h(ruta_json), "AQ09",
               "aquarius_theme.json instalado en Scripts\\python == fuente", inst)
        except Exception as e:
            ok(False, "AQ09", "JSON instalado", e)

    n = {e: resultados.count(e) for e in ("PASS", "FAIL", "OMITIDO")}
    print("Resumen: %(PASS)d PASS, %(FAIL)d FAIL, %(OMITIDO)d OMITIDO" % n)
    return n["FAIL"]


if __name__ == "__main__":
    sys.exit(main())
