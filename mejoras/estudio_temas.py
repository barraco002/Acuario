# -*- coding: utf-8 -*-
"""Estudio de Temas y Tipografía para LibreOffice-Aquarius Powerhouse (v2).

Módulo dual:
1. API pura (solo stdlib) para:
   - Rescatar e importar esquemas de color desde registrymodifications.xcu sin
     sobrescribir presets ni configuraciones propias del usuario.
   - Construir paletas completas de 71 claves LibreOffice + colores de overlay HUD
     a partir de colores base (escritorio, hoja, tinta, borde, acento).
   - Cargar, listar, resolver y persistir presets personalizados en aquarius_theme.json.
2. Ventana ligera «Estudio Visual y Página» (Tkinter, acabado nítido 1px para Windows 10)
   para editar colores, elegir iconos, espacio de trabajo, meta diaria, estilo de diálogos
   y presets de geometría de página.
"""
import argparse
import datetime
import json
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET

AQUI = os.path.dirname(os.path.abspath(__file__))
RUTA_THEME_DEFECTO = os.path.join(AQUI, "aquarius_theme.json")

NS_OOR = "http://openoffice.org/2001/registry"

ICONOS_DISPONIBLES = (
    ("colibre_svg", "Colibre (Claro estándar)"),
    ("colibre_dark_svg", "Colibre Dark (Oscuro nítido)"),
    ("sifr_dark_svg", "Sifr Dark (Minimalista oscuro)"),
    ("sifr_svg", "Sifr (Minimalista claro)"),
    ("breeze_dark_svg", "Breeze Dark"),
    ("breeze_svg", "Breeze"),
)

# Claves esperadas por LibreOffice ColorScheme (71 claves pobladas en AQUARIUS)
CLAVES_ESQUEMA_71 = (
    "DocColor", "AppBackground", "DocBoundaries", "TableBoundaries", "FontColor",
    "Links", "LinksVisited", "Spell", "Grammar", "SmartTags", "Shadow",
    "WriterTextGrid", "WriterFieldShadings", "WriterIdxShadings",
    "WriterDirectCursor", "WriterSectionBoundaries", "WriterHeaderFooterMark",
    "WriterPageBreaks", "WriterNonPrintChars",
    "CalcGrid", "CalcCellFocus", "CalcPageBreak", "CalcPageBreakManual",
    "CalcPageBreakAutomatic", "CalcTextOverflow", "CalcComments",
    "CalcDetective", "CalcDetectiveError", "CalcReference",
    "CalcNotesBackground", "CalcValue", "CalcFormula", "CalcText",
    "CalcProtectedBackground", "DrawGrid",
    "WindowColor", "WindowTextColor", "BaseColor", "ButtonColor", "ButtonTextColor",
    "AccentColor", "DisabledColor", "DisabledTextColor", "ShadowColor",
    "SeparatorColor", "FaceColor", "ActiveColor", "ActiveTextColor",
    "ActiveBorderColor", "FieldColor", "MenuBarColor", "MenuBarTextColor",
    "MenuBarHighlightColor", "MenuBarHighlightTextColor", "MenuColor",
    "MenuTextColor", "MenuHighlightColor", "MenuHighlightTextColor",
    "MenuBorderColor", "InactiveColor", "InactiveTextColor", "InactiveBorderColor",
    "Author1", "Author2", "Author3", "Author4", "Author5",
    "Author6", "Author7", "Author8", "Author9",
)

AUTORES_DEFECTO = {
    "Author1": "#8B9EB3",
    "Author2": "#D67D7D",
    "Author3": "#80A066",
    "Author4": "#CE854D",
    "Author5": "#A86B87",
    "Author6": "#8E9E30",
    "Author7": "#BF7940",
    "Author8": "#6A7FC0",
    "Author9": "#4FA3A3",
}


# ------------------------------------------------------------------ utilidades color

def normalizar_hex(valor, defecto="#000000"):
    s = str(valor or "").strip()
    if s.startswith("#"):
        s = s[1:]
    if len(s) == 3 and all(c in "0123456789abcdefABCDEF" for c in s):
        s = "".join(c * 2 for c in s)
    if len(s) != 6 or not all(c in "0123456789abcdefABCDEF" for c in s):
        return defecto.upper()
    return "#" + s.upper()


def hex_a_rgb(hexcol):
    h = normalizar_hex(hexcol).lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_a_hex(r, g, b):
    return "#%02X%02X%02X" % (
        max(0, min(255, int(round(r)))),
        max(0, min(255, int(round(g)))),
        max(0, min(255, int(round(b)))),
    )


def mezclar_hex(c1, c2, factor_c2):
    r1, g1, b1 = hex_a_rgb(c1)
    r2, g2, b2 = hex_a_rgb(c2)
    t = max(0.0, min(1.0, float(factor_c2)))
    return rgb_a_hex(r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t)


def luminancia(hexcol):
    r, g, b = [v / 255.0 for v in hex_a_rgb(hexcol)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contraste_wcag(c1, c2):
    l1, l2 = sorted((luminancia(c1), luminancia(c2)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def es_color_oscuro(hexcol):
    return luminancia(hexcol) < 0.22


def _escritura_atomica_json(ruta, datos):
    os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, ruta)


# ------------------------------------------------------------------ constructor de paletas

def construir_paleta_completa(
    app_bg,
    doc_bg,
    font_fg,
    border_hex,
    accent_hex,
    oscuro=None,
    symbol_style=None,
    label=None,
    scheme_name=None,
    chrome_bg=None,
    chrome_fg=None,
    shadow_hex=None,
    links_hex=None,
):
    """Construye una paleta completa de 71 claves LibreOffice + sección overlay + metadatos."""
    app_bg = normalizar_hex(app_bg)
    doc_bg = normalizar_hex(doc_bg)
    font_fg = normalizar_hex(font_fg)
    border_hex = normalizar_hex(border_hex)
    accent_hex = normalizar_hex(accent_hex)

    doc_oscuro = es_color_oscuro(doc_bg)
    if oscuro is None:
        oscuro = es_color_oscuro(app_bg)
    if chrome_bg is None:
        chrome_bg = app_bg
    else:
        chrome_bg = normalizar_hex(chrome_bg)

    if chrome_fg is None:
        chrome_fg = "#E6E9EF" if oscuro else "#1F2328"
    else:
        chrome_fg = normalizar_hex(chrome_fg)

    if shadow_hex is None:
        shadow_hex = mezclar_hex(app_bg, "#000000", 0.45 if oscuro else 0.22)
    else:
        shadow_hex = normalizar_hex(shadow_hex)

    if symbol_style is None:
        symbol_style = "colibre_dark_svg" if oscuro else "colibre_svg"

    # Colores dentro de la hoja (dependen de si la HOJA es oscura o clara, no solo el cromo)
    if doc_oscuro:
        links = normalizar_hex(links_hex or "#8FD8B4")
        links_vis = "#8FB8D8"
        spell = "#F28B8B"
        grammar = "#79C7E3"
        calc_val = "#7DD3C7"
        calc_form = "#8FD8B4"
        field_shad = mezclar_hex(doc_bg, "#FFFFFF", 0.06)
        grid_doc = mezclar_hex(doc_bg, "#FFFFFF", 0.28)
    else:
        links = normalizar_hex(links_hex or accent_hex)
        if contraste_wcag(links, doc_bg) < 4.5:
            links = "#185ABD"
        links_vis = "#5A32A3"
        spell = "#C62828"
        grammar = "#0277BD"
        calc_val = "#0F766E"
        calc_form = "#166534"
        field_shad = mezclar_hex(doc_bg, "#000000", 0.05)
        grid_doc = mezclar_hex(doc_bg, "#000000", 0.28)

    # Superficies del cromo
    if oscuro:
        base_bg = mezclar_hex(chrome_bg, "#FFFFFF", 0.04)
        btn_bg = mezclar_hex(chrome_bg, "#FFFFFF", 0.08)
        active_bg = mezclar_hex(chrome_bg, accent_hex, 0.28)
        sep_col = mezclar_hex(chrome_bg, "#FFFFFF", 0.14)
        disabled_fg = mezclar_hex(chrome_fg, chrome_bg, 0.38)
        inactive_fg = mezclar_hex(chrome_fg, chrome_bg, 0.25)
        hl_fg = "#FFFFFF" if contraste_wcag("#FFFFFF", btn_bg) >= 4.5 else chrome_fg
    else:
        base_bg = mezclar_hex(chrome_bg, "#FFFFFF", 0.55)
        btn_bg = mezclar_hex(chrome_bg, "#000000", 0.04)
        active_bg = mezclar_hex(chrome_bg, accent_hex, 0.16)
        sep_col = mezclar_hex(chrome_bg, "#000000", 0.14)
        disabled_fg = mezclar_hex(chrome_fg, chrome_bg, 0.42)
        inactive_fg = mezclar_hex(chrome_fg, chrome_bg, 0.28)
        hl_fg = accent_hex if contraste_wcag(accent_hex, btn_bg) >= 4.5 else chrome_fg

    # Garantizar contraste mínimo de DisabledTextColor sobre WindowColor y AppBackground
    if contraste_wcag(disabled_fg, chrome_bg) < 4.5:
        disabled_fg = mezclar_hex(chrome_fg, chrome_bg, 0.25)

    pal = {
        "DocColor": doc_bg,
        "AppBackground": app_bg,
        "DocBoundaries": border_hex,
        "TableBoundaries": grid_doc,
        "FontColor": font_fg,
        "Links": links,
        "LinksVisited": links_vis,
        "Spell": spell,
        "Grammar": grammar,
        "SmartTags": links,
        "Shadow": shadow_hex,
        "WriterTextGrid": grid_doc,
        "WriterFieldShadings": field_shad,
        "WriterIdxShadings": field_shad,
        "WriterDirectCursor": links,
        "WriterSectionBoundaries": grid_doc,
        "WriterHeaderFooterMark": links,
        "WriterPageBreaks": grid_doc,
        "WriterNonPrintChars": grid_doc,
        "CalcGrid": grid_doc,
        "CalcCellFocus": links,
        "CalcPageBreak": grid_doc,
        "CalcPageBreakManual": links,
        "CalcPageBreakAutomatic": grid_doc,
        "CalcTextOverflow": spell,
        "CalcComments": links,
        "CalcDetective": grammar,
        "CalcDetectiveError": spell,
        "CalcReference": links,
        "CalcNotesBackground": field_shad,
        "CalcValue": calc_val,
        "CalcFormula": calc_form,
        "CalcText": font_fg,
        "CalcProtectedBackground": field_shad,
        "DrawGrid": grid_doc,
        "WindowColor": chrome_bg,
        "WindowTextColor": chrome_fg,
        "BaseColor": base_bg,
        "ButtonColor": btn_bg,
        "ButtonTextColor": chrome_fg,
        "AccentColor": accent_hex,
        "DisabledColor": disabled_fg,
        "DisabledTextColor": disabled_fg,
        "ShadowColor": shadow_hex,
        "SeparatorColor": sep_col,
        "FaceColor": chrome_bg,
        "ActiveColor": active_bg,
        "ActiveTextColor": chrome_fg,
        "ActiveBorderColor": accent_hex,
        "FieldColor": base_bg,
        "MenuBarColor": chrome_bg,
        "MenuBarTextColor": chrome_fg,
        "MenuBarHighlightColor": btn_bg,
        "MenuBarHighlightTextColor": hl_fg,
        "MenuColor": base_bg,
        "MenuTextColor": chrome_fg,
        "MenuHighlightColor": btn_bg,
        "MenuHighlightTextColor": hl_fg,
        "MenuBorderColor": sep_col,
        "InactiveColor": chrome_bg,
        "InactiveTextColor": inactive_fg,
        "InactiveBorderColor": sep_col,
    }
    pal.update(AUTORES_DEFECTO)

    # Colores del HUD Aquarius (siempre nítidos y legibles sobre Windows 10)
    if oscuro:
        ov_bg = mezclar_hex(chrome_bg, "#FFFFFF", 0.04)
        ov_sup = mezclar_hex(ov_bg, "#FFFFFF", 0.06)
        ov_borde = mezclar_hex(chrome_bg, "#FFFFFF", 0.22)
        ov_texto = "#9FE3D6" if app_bg == "#0D141B" else "#F3F4F6"
        ov_fila = chrome_fg
        ov_hover = mezclar_hex(ov_bg, accent_hex, 0.30)
        ov_accent_soft = mezclar_hex(ov_bg, accent_hex, 0.24)
        ov_ok = "#34D399"
        ov_ok_soft = "#17342C"
        ov_warn = "#FBBF24"
        ov_warn_soft = "#3A2C16"
        ov_sprint = mezclar_hex(chrome_fg, ov_bg, 0.32)
        ov_prog_bg = mezclar_hex(ov_bg, "#FFFFFF", 0.12)
        ov_prog_fg = accent_hex if contraste_wcag(accent_hex, ov_bg) >= 3.0 else "#60A5FA"
    else:
        ov_bg = "#FFFFFF"
        ov_sup = "#F3F5F8"
        ov_borde = border_hex if contraste_wcag(border_hex, "#FFFFFF") >= 1.4 else "#B8C0CC"
        ov_texto = accent_hex if contraste_wcag(accent_hex, "#FFFFFF") >= 4.5 else "#185ABD"
        ov_fila = "#1F2328"
        ov_hover = mezclar_hex("#FFFFFF", accent_hex, 0.12)
        ov_accent_soft = mezclar_hex("#FFFFFF", accent_hex, 0.16)
        ov_ok = "#047857"
        ov_ok_soft = "#DDF4EA"
        ov_warn = "#B45309"
        ov_warn_soft = "#FEF3C7"
        ov_sprint = "#57606A"
        ov_prog_bg = "#E5E7EB"
        ov_prog_fg = accent_hex

    overlay = {
        "fondo": ov_bg,
        "superficie": ov_sup,
        "borde": ov_borde,
        "texto": ov_texto,
        "fila": ov_fila,
        "muted": ov_sprint,
        "hover": ov_hover,
        "accent": accent_hex,
        "accent_soft": ov_accent_soft,
        "ok": ov_ok,
        "ok_soft": ov_ok_soft,
        "warn": ov_warn,
        "warn_soft": ov_warn_soft,
        "sprint": ov_sprint,
        "progress_bg": ov_prog_bg,
        "progress_fg": ov_prog_fg,
        "swatch_bg": app_bg,
        "swatch_doc": doc_bg,
        "swatch_border": border_hex,
    }

    return {
        "label": label or scheme_name or "Personalizado",
        "scheme_name": scheme_name or "Aquarius Custom",
        "application_appearance": 2 if oscuro else 1,
        "libreoffice_theme": 1,
        "use_only_white_doc": False,
        "symbol_style": symbol_style,
        "visibles": {"Links": True, "LinksVisited": True, "Shadow": True},
        "palette": pal,
        "overlay": overlay,
    }


# ------------------------------------------------------------------ rescate desde XCU

def _loc(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _int_a_hex(val_str):
    try:
        n = int(str(val_str).strip())
        if n < 0:
            return None
        return "#%06X" % (n & 0xFFFFFF)
    except Exception:
        return None


def extraer_esquemas_xcu(ruta_xcu):
    """Extrae todos los ColorSchemes presentes en un registrymodifications.xcu.
    Soporta tanto <node oor:name='Nombre'>...</node> dentro de ColorSchemes como items sueltos
    ColorScheme['Nombre']/Prop. Devuelve {nombre: {"palette": {...}, "visibles": {...}}}."""
    if not ruta_xcu or not os.path.exists(ruta_xcu):
        return {}
    root = ET.parse(ruta_xcu).getroot()
    esquemas = {}

    def asegurar(nombre):
        if nombre not in esquemas:
            esquemas[nombre] = {"palette": {}, "visibles": {}}
        return esquemas[nombre]

    pat_flat = re.compile(
        r"/org\.openoffice\.Office\.UI/ColorScheme/ColorSchemes/"
        r"org\.openoffice\.Office\.UI:ColorScheme\['([^']+)'\]/([^/]+)$"
    )

    for it in root:
        if _loc(it.tag) != "item":
            continue
        path = it.get("{%s}path" % NS_OOR) or ""
        if path == "/org.openoffice.Office.UI/ColorScheme/ColorSchemes":
            for nd in it:
                if _loc(nd.tag) != "node":
                    continue
                nombre = nd.get("{%s}name" % NS_OOR)
                if not nombre:
                    continue
                dst = asegurar(nombre)
                for hijo in nd:
                    if _loc(hijo.tag) != "node":
                        continue
                    h_name = hijo.get("{%s}name" % NS_OOR)
                    if not h_name:
                        continue
                    for pr in hijo:
                        if _loc(pr.tag) != "prop":
                            continue
                        p_name = pr.get("{%s}name" % NS_OOR)
                        v_el = next((c for c in pr if _loc(c.tag) == "value"), None)
                        val = (v_el.text or "").strip() if v_el is not None and v_el.text else ""
                        if not val:
                            continue
                        if p_name == "Color":
                            hx = _int_a_hex(val)
                            if hx:
                                dst["palette"][h_name] = hx
                        elif p_name == "IsVisible":
                            dst["visibles"][h_name] = val.lower() == "true"
        else:
            m = pat_flat.match(path)
            if m:
                nombre, h_name = m.group(1), m.group(2)
                dst = asegurar(nombre)
                for pr in it:
                    if _loc(pr.tag) != "prop":
                        continue
                    p_name = pr.get("{%s}name" % NS_OOR)
                    v_el = next((c for c in pr if _loc(c.tag) == "value"), None)
                    val = (v_el.text or "").strip() if v_el is not None and v_el.text else ""
                    if not val:
                        continue
                    if p_name == "Color":
                        hx = _int_a_hex(val)
                        if hx:
                            dst["palette"][h_name] = hx
                    elif p_name == "IsVisible":
                        dst["visibles"][h_name] = val.lower() == "true"

    return {k: v for k, v in esquemas.items() if v["palette"]}


def rescatar_esquemas_xcu(ruta_xcu, ruta_theme_json=None, guardar=True):
    """Importa esquemas de color desde un respaldo XCU hacia rescued_schemes en aquarius_theme.json.
    Preserva esquemas ya rescatados y NUNCA sobrescribe palettes ni custom_presets del usuario."""
    ruta_json = ruta_theme_json or RUTA_THEME_DEFECTO
    extraidos = extraer_esquemas_xcu(ruta_xcu)
    with open(ruta_json, encoding="utf-8") as f:
        data = json.load(f)

    rescued = dict(data.get("rescued_schemes") or {})
    importados = []
    preservados = []
    marca = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for nombre, contenido in extraidos.items():
        if nombre in rescued:
            preservados.append(nombre)
            continue
        pal = contenido["palette"]
        app_bg = pal.get("AppBackground", "#0D141B")
        doc_bg = pal.get("DocColor", app_bg)
        oscuro = es_color_oscuro(app_bg)
        base = construir_paleta_completa(
            app_bg=app_bg,
            doc_bg=doc_bg,
            font_fg=pal.get("FontColor", "#D8E6E8" if oscuro else "#1F2328"),
            border_hex=pal.get("DocBoundaries", "#26343E" if oscuro else "#D0D7DE"),
            accent_hex=pal.get("AccentColor", "#175E68" if oscuro else "#185ABD"),
            oscuro=oscuro,
            symbol_style="sifr_dark_svg" if oscuro else "colibre_svg",
            label=f"{nombre} (Respaldo)",
            scheme_name=nombre,
            shadow_hex=pal.get("Shadow"),
            links_hex=pal.get("Links"),
        )
        # Conservar 100% de los valores exactos rescatados del respaldo
        pal_completa = dict(base["palette"])
        pal_completa.update(pal)
        base["palette"] = pal_completa
        if contenido.get("visibles"):
            vis = dict(base["visibles"])
            vis.update(contenido["visibles"])
            base["visibles"] = vis
        base["source_xcu"] = ruta_xcu
        base["rescued_at"] = marca
        rescued[nombre] = base
        importados.append(nombre)

    data["rescued_schemes"] = rescued
    if guardar and importados:
        _escritura_atomica_json(ruta_json, data)

    return {
        "importados": importados,
        "preservados": preservados,
        "total_rescued": len(rescued),
        "esquemas": sorted(rescued.keys()),
    }


# ------------------------------------------------------------------ lectura y presets v2

def cargar_temas_v2(ruta=None):
    ruta_json = ruta or RUTA_THEME_DEFECTO
    with open(ruta_json, encoding="utf-8") as f:
        return json.load(f)


def _clave_normalizada(nombre):
    return re.sub(r"[^a-z0-9_]+", "_", str(nombre or "").strip().lower()).strip("_")


def _normalizar_busqueda(valor):
    txt = unicodedata.normalize("NFKD", str(valor or ""))
    return txt.encode("ascii", "ignore").decode("ascii").lower()


def apariencia_efectiva(estado_workspace, tema_obj):
    """Apariencia del cromo: override explícito del workspace o recomendación del tema."""
    override = (estado_workspace or {}).get("application_appearance_override")
    try:
        override = int(override) if override is not None else None
    except Exception:
        override = None
    if override in (1, 2):
        return override
    try:
        app = int((tema_obj or {}).get("application_appearance", 2))
    except Exception:
        app = 2
    return app if app in (1, 2) else 2


def icono_efectivo(estado_workspace, tema_obj):
    """Pack de iconos: override explícito del workspace o recomendación del tema."""
    validos = {codigo for codigo, _etiqueta in ICONOS_DISPONIBLES}
    override = str((estado_workspace or {}).get("symbol_style_override") or "").strip()
    if override in validos:
        return override
    recomendado = str((tema_obj or {}).get("symbol_style") or "").strip()
    if recomendado in validos:
        return recomendado
    return "colibre_dark_svg" if apariencia_efectiva(estado_workspace, tema_obj) == 2 else "colibre_svg"


def agrupar_filtrar_temas(temas, consulta=""):
    """Agrupa el catálogo por origen y filtra por texto sin distinción de acentos."""
    grupos = {"Incluidos": [], "Mis presets": [], "Rescatados": []}
    por_origen = {"base": "Incluidos", "custom": "Mis presets", "rescued": "Rescatados"}
    q = _normalizar_busqueda(consulta).strip()
    for item in temas or []:
        grupo = por_origen.get(item.get("origen"), "Incluidos")
        if q:
            texto = _normalizar_busqueda(" ".join(str(item.get(k, "")) for k in
                                                  ("label", "id", "raw_id", "scheme_name")))
            if q not in texto:
                continue
        grupos[grupo].append(item)
    return grupos


def resolver_tema(tema_id, ruta=None):
    """Resuelve un tema por ID o scheme_name buscando en palettes, custom_presets,
    rescued_schemes y finalmente el root AQUARIUS / dark_castle."""
    data = cargar_temas_v2(ruta)
    tid = str(tema_id or "").strip()
    palettes = data.get("palettes") or {}
    custom = data.get("custom_presets") or {}
    rescued = data.get("rescued_schemes") or {}

    # listar_temas() expone los rescatados como "rescatado:<nombre>"; ese prefijo
    # debe forzar el bloque rescatado, incluso si otro bloque usa un nombre parecido.
    if tid.startswith("rescatado:"):
        crudo = tid[len("rescatado:"):].strip()
        tnorm_resc = _clave_normalizada(crudo)
        for k, v in rescued.items():
            if k == crudo or _clave_normalizada(k) == tnorm_resc or _clave_normalizada(v.get("scheme_name")) == tnorm_resc:
                res = dict(v)
                res["id"] = tid
                res["_origen"] = "rescued"
                return res

    for fuente, origen in ((custom, "custom"), (palettes, "base"), (rescued, "rescued")):
        if tid in fuente:
            res = dict(fuente[tid])
            res["id"] = f"rescatado:{tid}" if origen == "rescued" else tid
            res["_origen"] = origen
            return res

    # Buscar por scheme_name o clave normalizada
    tnorm = _clave_normalizada(tid)
    for fuente, origen in ((custom, "custom"), (palettes, "base"), (rescued, "rescued")):
        for k, v in fuente.items():
            if _clave_normalizada(k) == tnorm or _clave_normalizada(v.get("scheme_name")) == tnorm:
                res = dict(v)
                res["id"] = f"rescatado:{k}" if origen == "rescued" else k
                res["_origen"] = origen
                return res

    if tnorm in ("aquarius", "aquarius_abismo", ""):
        if "aquarius_abismo" in palettes:
            res = dict(palettes["aquarius_abismo"])
            res["id"] = "aquarius_abismo"
            res["_origen"] = "base"
            return res
        if "word_gris_oscuro" in palettes:
            res = dict(palettes["word_gris_oscuro"])
            res["id"] = "word_gris_oscuro"
            res["_origen"] = "base"
            return res

    # Fallback final al root v1
    return {
        "id": "aquarius",
        "label": "Aquarius",
        "scheme_name": data.get("scheme_name", "AQUARIUS"),
        "application_appearance": 2,
        "libreoffice_theme": 1,
        "use_only_white_doc": False,
        "symbol_style": "sifr_dark_svg",
        "visibles": dict(data.get("visibles") or {"Links": True, "LinksVisited": True, "Shadow": False}),
        "palette": dict(data.get("palette") or {}),
        "overlay": dict(data.get("overlay") or {}),
        "_origen": "root_v1",
    }


def listar_temas(ruta=None):
    """Lista ordenada de temas para UI/HUD: base + personalizados + rescatados."""
    data = cargar_temas_v2(ruta)
    out = []
    vistos = set()
    for seccion, origen in (("palettes", "base"), ("custom_presets", "custom"), ("rescued_schemes", "rescued")):
        bloque = data.get(seccion) or {}
        for tid, t in bloque.items():
            key = (origen, tid)
            if key in vistos:
                continue
            vistos.add(key)
            pal = t.get("palette") or {}
            ov = t.get("overlay") or {}
            out.append({
                "id": tid if origen != "rescued" else f"rescatado:{tid}",
                "raw_id": tid,
                "label": t.get("label") or tid,
                "scheme_name": t.get("scheme_name") or tid,
                "origen": origen,
                "oscuro": int(t.get("application_appearance", 2)) == 2,
                "symbol_style": t.get("symbol_style", "colibre_dark_svg"),
                "swatch_bg": ov.get("swatch_bg") or pal.get("AppBackground", "#242629"),
                "swatch_doc": ov.get("swatch_doc") or pal.get("DocColor", "#F8F7F4"),
                "swatch_border": ov.get("swatch_border") or pal.get("DocBoundaries", "#3B3F46"),
                "swatch_font": pal.get("FontColor", "#1E1F22"),
                "accent": pal.get("AccentColor", "#2B6CB0"),
            })
    return out


def guardar_preset_personalizado(preset_id, datos, ruta=None):
    ruta_json = ruta or RUTA_THEME_DEFECTO
    pid = _clave_normalizada(preset_id)
    if not pid:
        raise ValueError("El identificador del preset no puede estar vacío.")
    data = cargar_temas_v2(ruta_json)
    custom = dict(data.get("custom_presets") or {})
    entrada = dict(datos)
    entrada["id"] = pid
    entrada.setdefault("scheme_name", f"Aquarius Custom {pid}")
    custom[pid] = entrada
    data["custom_presets"] = custom
    _escritura_atomica_json(ruta_json, data)
    return pid


def eliminar_preset_personalizado(preset_id, ruta=None):
    ruta_json = ruta or RUTA_THEME_DEFECTO
    data = cargar_temas_v2(ruta_json)
    custom = dict(data.get("custom_presets") or {})
    if preset_id in custom:
        del custom[preset_id]
        data["custom_presets"] = custom
        _escritura_atomica_json(ruta_json, data)
        return True
    return False


# ------------------------------------------------------------------ GUI Estudio Visual (Win10 nativo)

class EstudioVisualApp:
    """Ventana Estudio Visual y Página (acabado 1px Win10, sin depender de atributos Win11)."""

    def __init__(self, root, ruta_temas=None, user_dir=None, ruta_cmd=None):
        import tkinter as tk
        from tkinter import colorchooser, messagebox, simpledialog, ttk

        self.tk = tk
        self.ttk = ttk
        self.colorchooser = colorchooser
        self.messagebox = messagebox
        self.simpledialog = simpledialog

        self.root = root
        self.ruta_temas = ruta_temas or RUTA_THEME_DEFECTO
        self.user_dir = user_dir
        self.ruta_cmd = ruta_cmd

        # Importar ui_guard de forma local si está disponible
        import importlib.util
        ug_path = os.path.join(AQUI, "ui_guard.py")
        spec = importlib.util.spec_from_file_location("ui_guard_estudio", ug_path)
        self.ui_guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.ui_guard)

        if not self.user_dir:
            self.user_dir = self.ui_guard.resolver_perfil("real")

        self.data = cargar_temas_v2(self.ruta_temas)
        self.ws_estado = self.ui_guard.cargar_estado_workspace(self.user_dir)

        self.tema_actual_id = self.ws_estado.get("theme", self.data.get("default_theme", "word_gris_oscuro"))
        tema_obj = resolver_tema(self.tema_actual_id, self.ruta_temas)
        pal = tema_obj.get("palette") or {}

        # Variables de estado UI
        self.var_app_bg = tk.StringVar(value=pal.get("AppBackground", "#242629"))
        self.var_doc_bg = tk.StringVar(value=pal.get("DocColor", "#F8F7F4"))
        self.var_font_fg = tk.StringVar(value=pal.get("FontColor", "#1E1F22"))
        self.var_border = tk.StringVar(value=pal.get("DocBoundaries", "#3B3F46"))
        self.var_accent = tk.StringVar(value=pal.get("AccentColor", "#2B6CB0"))
        self.var_oscuro = tk.BooleanVar(value=apariencia_efectiva(self.ws_estado, tema_obj) == 2)
        self.var_iconos = tk.StringVar(value=icono_efectivo(self.ws_estado, tema_obj))
        self.var_workspace = tk.StringVar(value=self.ws_estado.get("workspace", "word"))
        self.var_reglas = tk.BooleanVar(value=bool(self.ws_estado.get("show_rulers", False)))
        self.var_status = tk.BooleanVar(value=bool(self.ws_estado.get("show_statusbar", True)))
        self.var_hud = tk.BooleanVar(value=bool(self.ws_estado.get("show_hud", True)))
        self.var_meta = tk.StringVar(value=str(self.ws_estado.get("session_goal_words", 500)))
        self.var_dialogos = tk.StringVar(value=self.ws_estado.get("dialogue_style", "raya"))
        self.var_page_preset = tk.StringVar(value=self.ws_estado.get("page_preset", "word_a4"))
        self.var_scheme_name = tk.StringVar(value=tema_obj.get("scheme_name", "AQUARIUS"))
        self._apar_manual = False
        self._icono_manual = False

        self._construir_ui()
        self._redibujar_preview()

    def _construir_ui(self):
        tk = self.tk
        BG = "#15181D"
        PANEL = "#1E2228"
        BORDE = "#353C49"
        FG = "#EEF1F6"
        MUTED = "#9AA4B4"
        ACENTO = "#3B82F6"

        self.root.title("Aquarius Powerhouse — Estudio Visual y Página")
        self.root.configure(bg=BG)
        self.root.geometry("960x700")
        self.root.minsize(880, 620)

        try:
            st = self.ttk.Style(self.root)
            st.theme_use("clam")
            st.configure(
                "TCombobox",
                fieldbackground="#121519",
                background="#262C36",
                foreground=FG,
                arrowcolor=MUTED,
                bordercolor=BORDE,
                lightcolor=BORDE,
                darkcolor=BORDE,
                selectbackground=ACENTO,
                selectforeground="#FFFFFF",
                padding=4,
            )
            st.map(
                "TCombobox",
                fieldbackground=[("readonly", "#121519")],
                foreground=[("readonly", FG)],
                background=[("active", "#303846"), ("readonly", "#262C36")],
            )
            self.root.option_add("*TCombobox*Listbox*Background", PANEL)
            self.root.option_add("*TCombobox*Listbox*Foreground", FG)
            self.root.option_add("*TCombobox*Listbox*selectBackground", ACENTO)
            self.root.option_add("*TCombobox*Listbox*selectForeground", "#FFFFFF")
        except Exception:
            pass

        # Marco exterior 1px nítido Win10
        marco = tk.Frame(self.root, bg=BG, highlightbackground=BORDE, highlightthickness=1)
        marco.pack(fill="both", expand=True, padx=10, pady=10)

        # Cabecera
        hdr = tk.Frame(marco, bg=PANEL, highlightbackground=BORDE, highlightthickness=1, padx=14, pady=10)
        hdr.pack(fill="x", padx=8, pady=(8, 6))
        tk.Label(hdr, text="Estudio Visual y Geometría de Página", bg=PANEL, fg=FG,
                 font=("Segoe UI", 13, "bold")).pack(side="left")
        tk.Label(hdr, text="Windows 10 Nativo · Cambios deterministas", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).pack(side="right")

        cuerpo = tk.Frame(marco, bg=BG)
        cuerpo.pack(fill="both", expand=True, padx=8, pady=4)

        # Columna izquierda: Lista de paletas con swatches reales
        col_izq = tk.Frame(cuerpo, bg=PANEL, highlightbackground=BORDE, highlightthickness=1, width=250)
        col_izq.pack(side="left", fill="y", padx=(0, 8))
        col_izq.pack_propagate(False)

        tk.Label(col_izq, text="PALETAS Y RESCATE", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold"), anchor="w", padx=12, pady=8).pack(fill="x")

        f_busca_temas = tk.Frame(col_izq, bg=PANEL)
        f_busca_temas.pack(fill="x", padx=6, pady=(0, 4))
        tk.Label(f_busca_temas, text="Buscar:", bg=PANEL, fg=FG, font=("Segoe UI", 9)).pack(side="left")
        self.var_filtro_temas = tk.StringVar()
        ent_busca_temas = tk.Entry(f_busca_temas, textvariable=self.var_filtro_temas, bg="#121519", fg=FG,
                                   insertbackground=FG, relief="flat", highlightbackground=BORDE,
                                   highlightthickness=1, font=("Segoe UI", 9))
        ent_busca_temas.pack(side="left", fill="x", expand=True, padx=(6, 0), ipady=2)
        ent_busca_temas.bind("<KeyRelease>", lambda _e: self._poblar_lista_paletas())

        lista_wrap = tk.Frame(col_izq, bg=PANEL)
        lista_wrap.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.lista_canvas = tk.Canvas(lista_wrap, bg=PANEL, highlightthickness=0, bd=0)
        self.lista_barra = tk.Scrollbar(lista_wrap, orient="vertical", command=self.lista_canvas.yview,
                                        troughcolor=PANEL, bg="#262C36", activebackground="#303846",
                                        highlightbackground=BORDE)
        self.lista_paletas_frame = tk.Frame(self.lista_canvas, bg=PANEL)
        self._lista_window = self.lista_canvas.create_window((0, 0), window=self.lista_paletas_frame, anchor="nw")
        self.lista_canvas.configure(yscrollcommand=self.lista_barra.set)
        self.lista_barra.pack(side="right", fill="y")
        self.lista_canvas.pack(side="left", fill="both", expand=True)
        self.lista_canvas.bind("<Configure>", self._al_redimensionar_lista_temas)
        self.lista_paletas_frame.bind("<Configure>", lambda _e: self._actualizar_scroll_lista_temas())
        self._poblar_lista_paletas()

        # Columna centro: Preview en vivo + selectores de color
        col_cen = tk.Frame(cuerpo, bg=PANEL, highlightbackground=BORDE, highlightthickness=1)
        col_cen.pack(side="left", fill="both", expand=True, padx=(0, 8))

        tk.Label(col_cen, text="VISTA PREVIA EN VIVO (ESCRITORIO / HOJA / BORDE)", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold"), anchor="w", padx=12, pady=8).pack(fill="x")

        self.canvas = tk.Canvas(col_cen, height=230, bg="#111316", highlightthickness=1,
                                highlightbackground=BORDE, bd=0)
        self.canvas.pack(fill="x", padx=12, pady=(0, 10))
        self.canvas.bind("<Configure>", lambda _e: self._redibujar_preview())

        grid_col = tk.Frame(col_cen, bg=PANEL)
        grid_col.pack(fill="x", padx=12, pady=4)

        campos = [
            ("Escritorio (AppBackground)", self.var_app_bg),
            ("Hoja (DocColor)", self.var_doc_bg),
            ("Tinta (FontColor)", self.var_font_fg),
            ("Borde de hoja", self.var_border),
            ("Acento UI", self.var_accent),
        ]
        self._swatches = {}
        for idx, (etq, var) in enumerate(campos):
            fila = tk.Frame(grid_col, bg=PANEL)
            fila.pack(fill="x", pady=3)
            tk.Label(fila, text=etq, bg=PANEL, fg=FG, font=("Segoe UI", 9), width=24, anchor="w").pack(side="left")
            sw = tk.Label(fila, text="   ", bg=var.get(), width=4, cursor="hand2",
                          highlightbackground=BORDE, highlightthickness=1)
            sw.pack(side="left", padx=(4, 8))
            sw.bind("<Button-1>", lambda _e, v=var, s=sw: self._elegir_color(v, s))
            self._swatches[id(var)] = sw
            ent = tk.Entry(fila, textvariable=var, width=10, bg="#121519", fg=FG,
                           insertbackground=FG, relief="flat", highlightbackground=BORDE, highlightthickness=1,
                           font=("Consolas", 9))
            ent.pack(side="left")
            ent.bind("<FocusOut>", lambda _e: self._sincronizar_preview())
            ent.bind("<Return>", lambda _e: self._sincronizar_preview())

        # Iconos + Cromo oscuro
        fila_ic = tk.Frame(col_cen, bg=PANEL)
        fila_ic.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(fila_ic, text="Pack de iconos", bg=PANEL, fg=FG, font=("Segoe UI", 9), width=16, anchor="w").pack(side="left")
        cb_ic = self.ttk.Combobox(fila_ic, textvariable=self.var_iconos,
                                  values=[c[0] for c in ICONOS_DISPONIBLES], state="readonly", width=22)
        cb_ic.pack(side="left", padx=(4, 10))
        cb_ic.bind("<<ComboboxSelected>>", lambda _e: setattr(self, "_icono_manual", True))
        tk.Checkbutton(col_cen, text="Cromo oscuro en menús/Ribbon (ApplicationAppearance=2)",
                       variable=self.var_oscuro, bg=PANEL, fg=FG, selectcolor="#121519",
                       activebackground=PANEL, activeforeground=FG, font=("Segoe UI", 9),
                       command=self._al_cambiar_apar_manual).pack(anchor="w", padx=12, pady=4)
        tk.Button(col_cen, text="Restablecer apariencia e iconos al tema", bg="#262C36", fg=FG,
                  relief="flat", highlightbackground=BORDE, highlightthickness=1, cursor="hand2",
                  font=("Segoe UI", 9), command=self._restablecer_apariencia_iconos).pack(anchor="w", padx=12, pady=(0, 4))

        # Columna derecha: Espacio de trabajo, Página y Opciones
        col_der = tk.Frame(cuerpo, bg=PANEL, highlightbackground=BORDE, highlightthickness=1, width=265)
        col_der.pack(side="right", fill="y")
        col_der.pack_propagate(False)

        tk.Label(col_der, text="ESPACIO Y GEOMETRÍA", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold"), anchor="w", padx=12, pady=8).pack(fill="x")

        tk.Label(col_der, text="Espacio de trabajo", bg=PANEL, fg=FG, font=("Segoe UI", 9), anchor="w").pack(fill="x", padx=12)
        for val, tit in (("word", "Word Ribbon (Estándar)"),
                         ("word_compacto", "Word Compacto"),
                         ("clasico", "Writer Clásico"),
                         ("aquarius", "Aquarius Minimalista")):
            tk.Radiobutton(col_der, text=tit, variable=self.var_workspace, value=val,
                           bg=PANEL, fg=FG, selectcolor="#121519", activebackground=PANEL,
                           activeforeground=FG, font=("Segoe UI", 9)).pack(anchor="w", padx=16)

        tk.Frame(col_der, bg=BORDE, height=1).pack(fill="x", padx=12, pady=8)

        for var, txt in ((self.var_reglas, "Mostrar reglas"),
                         (self.var_status, "Mostrar barra de estado"),
                         (self.var_hud, "Mostrar cápsula HUD Aquarius")):
            tk.Checkbutton(col_der, text=txt, variable=var, bg=PANEL, fg=FG,
                           selectcolor="#121519", activebackground=PANEL, activeforeground=FG,
                           font=("Segoe UI", 9)).pack(anchor="w", padx=12, pady=1)

        f_meta = tk.Frame(col_der, bg=PANEL)
        f_meta.pack(fill="x", padx=12, pady=(8, 4))
        tk.Label(f_meta, text="Meta sesión (pal.):", bg=PANEL, fg=FG, font=("Segoe UI", 9)).pack(side="left")
        tk.Entry(f_meta, textvariable=self.var_meta, width=7, bg="#121519", fg=FG,
                 insertbackground=FG, relief="flat", highlightbackground=BORDE, highlightthickness=1).pack(side="right")

        f_diag = tk.Frame(col_der, bg=PANEL)
        f_diag.pack(fill="x", padx=12, pady=4)
        tk.Label(f_diag, text="Estilo diálogos:", bg=PANEL, fg=FG, font=("Segoe UI", 9)).pack(side="left")
        self.ttk.Combobox(f_diag, textvariable=self.var_dialogos,
                          values=["raya", "angulares", "inglesas"], state="readonly", width=11).pack(side="right")

        tk.Frame(col_der, bg=BORDE, height=1).pack(fill="x", padx=12, pady=8)
        tk.Label(col_der, text="Geometría de página", bg=PANEL, fg=FG, font=("Segoe UI", 9), anchor="w").pack(fill="x", padx=12)
        presets_pg = list((self.data.get("page_presets") or {}).keys()) or ["word_a4", "manuscrito_editorial"]
        self.ttk.Combobox(col_der, textvariable=self.var_page_preset,
                          values=presets_pg, state="readonly", width=26).pack(padx=12, pady=(4, 6))
        tk.Button(col_der, text="Aplicar geometría al documento", bg="#262C36", fg=FG,
                  relief="flat", highlightbackground=BORDE, highlightthickness=1, cursor="hand2",
                  font=("Segoe UI", 9), command=self._aplicar_geometria_live).pack(fill="x", padx=12)

        # Barra inferior de acciones
        pie = tk.Frame(marco, bg=PANEL, highlightbackground=BORDE, highlightthickness=1, padx=12, pady=8)
        pie.pack(side="bottom", fill="x", padx=8, pady=(6, 8), before=cuerpo)
        self.lbl_estado = tk.Label(pie, text="Listo.", bg=PANEL, fg=MUTED, font=("Segoe UI", 9))
        self.lbl_estado.pack(side="left")

        tk.Button(pie, text="Aplicar cambios", bg=ACENTO, fg="#FFFFFF", relief="flat",
                  padx=14, pady=5, cursor="hand2", font=("Segoe UI", 9, "bold"),
                  command=self._aplicar_todo).pack(side="right", padx=(6, 0))
        tk.Button(pie, text="Guardar como preset…", bg="#262C36", fg=FG, relief="flat",
                  highlightbackground=BORDE, highlightthickness=1, padx=12, pady=5, cursor="hand2",
                  font=("Segoe UI", 9), command=self._guardar_preset).pack(side="right", padx=(6, 0))
        tk.Button(pie, text="☁ Google Docs Sync…", bg="#262C36", fg=FG, relief="flat",
                  highlightbackground=BORDE, highlightthickness=1, padx=12, pady=5, cursor="hand2",
                  font=("Segoe UI", 9), command=self._abrir_gdocs_sync).pack(side="right")

    def _al_redimensionar_lista_temas(self, event=None):
        try:
            if event is not None and event.width and event.widget is self.lista_canvas:
                self.lista_canvas.itemconfigure(self._lista_window, width=max(1, int(event.width)))
        except Exception:
            pass
        self._actualizar_scroll_lista_temas()

    def _actualizar_scroll_lista_temas(self):
        try:
            ancho = max(1, self.lista_paletas_frame.winfo_reqwidth(), self.lista_canvas.winfo_width())
            alto = max(1, self.lista_paletas_frame.winfo_reqheight())
            self.lista_canvas.configure(scrollregion=(0, 0, ancho, alto))
        except Exception:
            pass

    def _al_cambiar_apar_manual(self):
        self._apar_manual = True
        self._redibujar_preview()

    def _restablecer_apariencia_iconos(self):
        t = resolver_tema(self.tema_actual_id, self.ruta_temas)
        self._apar_manual = False
        self._icono_manual = False
        self.var_oscuro.set(apariencia_efectiva({}, t) == 2)
        self.var_iconos.set(icono_efectivo({}, t))
        self._redibujar_preview()
        self.lbl_estado.configure(text="Apariencia e iconos restablecidos a la recomendación del tema.")

    def _poblar_lista_paletas(self):
        tk = self.tk
        for w in self.lista_paletas_frame.winfo_children():
            w.destroy()
        consulta = self.var_filtro_temas.get() if hasattr(self, "var_filtro_temas") else ""
        grupos = agrupar_filtrar_temas(listar_temas(self.ruta_temas), consulta)
        for nombre_grupo, items in grupos.items():
            if not items:
                continue
            tk.Label(self.lista_paletas_frame, text=nombre_grupo.upper(), bg="#1E2228", fg="#9AA4B4",
                     font=("Segoe UI", 8, "bold"), anchor="w").pack(fill="x", padx=6, pady=(8, 3))
            for item in items:
                sel = item["id"] == self.tema_actual_id
                bg0 = "#232830" if sel else "#1E2228"
                bg_hov = "#2A303B"
                fila = tk.Frame(self.lista_paletas_frame, bg=bg0,
                                highlightbackground="#3B82F6" if sel else "#282D36",
                                highlightthickness=1, cursor="hand2")
                fila.pack(fill="x", pady=2, padx=2)
                sw = tk.Canvas(fila, width=28, height=16, bg=item["swatch_bg"], highlightthickness=1,
                               highlightbackground=item["swatch_border"], bd=0)
                sw.create_rectangle(14, 2, 26, 14, fill=item["swatch_doc"], outline=item["swatch_border"])
                sw.pack(side="left", padx=6, pady=4)
                lbl = tk.Label(fila, text=item["label"], bg=bg0, fg="#EEF1F6" if sel else "#D5DCE6",
                               font=("Segoe UI", 9, "bold" if sel else "normal"), anchor="w")
                lbl.pack(side="left", fill="x", expand=True)
                for widget in (fila, sw, lbl):
                    widget.bind("<Button-1>", lambda _e, tid=item["id"]: self._seleccionar_tema(tid))
                    if not sel:
                        widget.bind("<Enter>", lambda _e, f=fila, l=lbl: (f.configure(bg=bg_hov), l.configure(bg=bg_hov)))
                        widget.bind("<Leave>", lambda _e, f=fila, l=lbl, b=bg0: (f.configure(bg=b), l.configure(bg=b)))
        try:
            self.root.update_idletasks()
            self._actualizar_scroll_lista_temas()
        except Exception:
            pass

    def _seleccionar_tema(self, tid):
        self.tema_actual_id = tid
        t = resolver_tema(tid, self.ruta_temas)
        pal = t.get("palette") or {}
        self.var_app_bg.set(pal.get("AppBackground", "#242629"))
        self.var_doc_bg.set(pal.get("DocColor", "#F8F7F4"))
        self.var_font_fg.set(pal.get("FontColor", "#1E1F22"))
        self.var_border.set(pal.get("DocBoundaries", "#3B3F46"))
        self.var_accent.set(pal.get("AccentColor", "#2B6CB0"))
        if not getattr(self, "_apar_manual", False):
            self.var_oscuro.set(apariencia_efectiva(self.ws_estado, t) == 2)
        if not getattr(self, "_icono_manual", False):
            self.var_iconos.set(icono_efectivo(self.ws_estado, t))
        self.var_scheme_name.set(t.get("scheme_name", tid))
        self._sincronizar_preview()
        self._poblar_lista_paletas()

    def _elegir_color(self, var, sw):
        actual = normalizar_hex(var.get())
        _rgb, hx = self.colorchooser.askcolor(color=actual, parent=self.root)
        if hx:
            var.set(hx.upper())
            self._sincronizar_preview()

    def _sincronizar_preview(self):
        for var in (self.var_app_bg, self.var_doc_bg, self.var_font_fg, self.var_border, self.var_accent):
            var.set(normalizar_hex(var.get()))
            sw = self._swatches.get(id(var))
            if sw:
                sw.configure(bg=var.get())
        self._redibujar_preview()

    def _redibujar_preview(self):
        c = self.canvas
        c.delete("all")
        app_bg = normalizar_hex(self.var_app_bg.get(), "#242629")
        doc_bg = normalizar_hex(self.var_doc_bg.get(), "#F8F7F4")
        font_fg = normalizar_hex(self.var_font_fg.get(), "#1E1F22")
        border = normalizar_hex(self.var_border.get(), "#3B3F46")
        accent = normalizar_hex(self.var_accent.get(), "#2B6CB0")
        osc = bool(self.var_oscuro.get())

        w = max(340, c.winfo_width() or 380)
        h = 230
        # Escritorio
        c.create_rectangle(0, 0, w, h, fill=app_bg, outline="")

        # Cinta simulada superior con pill WCAG
        rib_bg = mezclar_hex(app_bg, "#FFFFFF", 0.06 if osc else 0.7)
        rib_fg = "#E6E9EF" if osc else "#1F2328"
        c.create_rectangle(0, 0, w, 34, fill=rib_bg, outline="")
        c.create_line(0, 34, w, 34, fill=border)
        c.create_rectangle(10, 8, 66, 26, fill=accent, outline="")
        c.create_text(38, 17, text="Inicio", fill="#FFFFFF", font=("Segoe UI", 8, "bold"))
        c.create_text(78, 17, anchor="w", text="Insertar   Diseño", fill=rib_fg, font=("Segoe UI", 8))

        ratio = contraste_wcag(font_fg, doc_bg)
        if ratio >= 7.0:
            nivel, wcag_bg, wcag_fg = "AAA", "#17342C" if osc else "#DDF4EA", "#34D399" if osc else "#047857"
        elif ratio >= 4.5:
            nivel, wcag_bg, wcag_fg = "AA", "#1E3250" if osc else "#E1ECFA", "#60A5FA" if osc else "#185ABD"
        else:
            nivel, wcag_bg, wcag_fg = "Bajo", "#3A2C16" if osc else "#FEF3C7", "#FBBF24" if osc else "#B45309"
        pill_txt = "Tinta/Hoja %.1f:1 · %s" % (ratio, nivel)
        c.create_rectangle(w - 144, 7, w - 8, 27, fill=wcag_bg, outline=wcag_fg)
        c.create_text(w - 76, 17, text=pill_txt, fill=wcag_fg, font=("Segoe UI", 7, "bold"))

        # Sombra sutil multi-paso y Hoja centrada
        pad_x = 46
        x1, y1, x2, y2 = pad_x, 46, w - pad_x, h - 22
        sh1 = mezclar_hex(app_bg, "#000000", 0.30 if osc else 0.12)
        sh2 = mezclar_hex(app_bg, "#000000", 0.50 if osc else 0.22)
        c.create_rectangle(x1 + 5, y1 + 5, x2 + 5, y2 + 5, fill=sh1, outline="")
        c.create_rectangle(x1 + 2, y1 + 3, x2 + 2, y2 + 3, fill=sh2, outline="")
        c.create_rectangle(x1, y1, x2, y2, fill=doc_bg, outline=border, width=1)
        tit_col = accent if contraste_wcag(accent, doc_bg) >= 3.0 else font_fg
        c.create_text(x1 + 18, y1 + 22, anchor="w", text="Capítulo I — El umbral",
                      fill=tit_col, font=("Georgia", 11, "bold"))
        c.create_text(x1 + 18, y1 + 48, anchor="nw", width=(x2 - x1 - 36),
                      text="—La diferencia entre escritorio y hoja define el ritmo de lectura —dijo ella, "
                           "observando el borde nítido del papel.",
                      fill=font_fg, font=("Georgia", 9))

        # Mini cápsula HUD flotante Aquarius en la parte inferior
        ov_bg = mezclar_hex(app_bg, "#FFFFFF", 0.08) if osc else "#FFFFFF"
        ov_bd = mezclar_hex(app_bg, "#FFFFFF", 0.22) if osc else "#B8C0CC"
        ov_fg = "#F3F6FA" if osc else "#1F2328"
        ov_mut = "#9AA4B4" if osc else "#57606A"
        cw = min(226, w - 40)
        cx1 = (w - cw) // 2
        cy1, cy2 = h - 32, h - 8
        c.create_rectangle(cx1, cy1, cx1 + cw, cy2, fill=ov_bg, outline=ov_bd, width=1)
        c.create_text(cx1 + 14, (cy1 + cy2) // 2, anchor="w", text="1.240 palabras ▾",
                      fill=ov_fg, font=("Segoe UI", 8, "bold"))
        c.create_text(cx1 + cw - 12, (cy1 + cy2) // 2, anchor="e", text="▸ Sprint  |  ○ Docs  |  Aquarius",
                      fill=ov_mut, font=("Segoe UI", 7))

    def _construir_datos_actuales(self, pid=None, label=None):
        return construir_paleta_completa(
            app_bg=self.var_app_bg.get(),
            doc_bg=self.var_doc_bg.get(),
            font_fg=self.var_font_fg.get(),
            border_hex=self.var_border.get(),
            accent_hex=self.var_accent.get(),
            oscuro=bool(self.var_oscuro.get()),
            symbol_style=self.var_iconos.get(),
            label=label or pid or "Personalizado",
            scheme_name=pid or self.var_scheme_name.get(),
        )

    def _guardar_preset(self):
        nombre = self.simpledialog.askstring("Guardar preset", "Nombre del preset visual:", parent=self.root)
        if not nombre:
            return
        pid = _clave_normalizada(nombre)
        if not pid:
            return
        datos = self._construir_datos_actuales(pid=f"Aquarius {nombre.strip()}", label=nombre.strip())
        guardar_preset_personalizado(pid, datos, self.ruta_temas)
        self.tema_actual_id = pid
        self._poblar_lista_paletas()
        self.lbl_estado.configure(text=f"Preset '{nombre.strip()}' guardado en aquarius_theme.json.")

    def _enviar_comando_vivo(self, payload):
        if not self.ruta_cmd:
            return False
        try:
            payload = dict(payload)
            payload["nonce"] = str(int(datetime.datetime.now().timestamp() * 1000))
            _escritura_atomica_json(self.ruta_cmd, payload)
            return True
        except Exception:
            return False

    def _abrir_gdocs_sync(self):
        en_uso, _ = self.ui_guard.soffice_usa_perfil(self.user_dir)
        if en_uso and self._enviar_comando_vivo({"accion": "gdocs_abrir_gestor"}):
            self.lbl_estado.configure(text="Abriendo gestor de Google Docs desde Writer…")
            return
        try:
            import subprocess as _sp
            ruta_gd = os.path.join(AQUI, "gdocs_sync.py")
            if os.path.isfile(ruta_gd):
                osc = "1" if bool(self.var_oscuro.get()) else "0"
                args_gd = [sys.executable, ruta_gd, "--oscuro", osc]
                if self.ruta_cmd:
                    args_gd += ["--cmd", self.ruta_cmd,
                                "--resp", os.path.join(os.path.dirname(os.path.abspath(self.ruta_cmd)),
                                                       "aquarius-resp.json")]
                _sp.Popen(args_gd, creationflags=getattr(_sp, "CREATE_NO_WINDOW", 0))
                self.lbl_estado.configure(text="Gestor de Google Docs abierto.")
        except Exception as exc:
            self.lbl_estado.configure(text=f"No pude abrir Google Docs Sync: {exc}")

    def _aplicar_geometria_live(self):
        preset = self.var_page_preset.get()
        if self._enviar_comando_vivo({"accion": "aplicar_geometria_pagina", "preset_id": preset}):
            self.lbl_estado.configure(text=f"Geometría '{preset}' enviada a Writer.")
        else:
            self.ws_estado["page_preset"] = preset
            self.ui_guard.escribir_estado_workspace(self.user_dir, self.ws_estado)
            self.lbl_estado.configure(text=f"Preset '{preset}' guardado (abre Writer para aplicarlo).")

    def _aplicar_todo(self):
        try:
            meta = max(50, int(self.var_meta.get().strip()))
        except Exception:
            meta = 500
        # Solo los cinco colores de papel/escritorio crean el preset personalizado.
        # Apariencia e iconos son overrides del workspace y no deben clonar un tema.
        tema_sel = resolver_tema(self.tema_actual_id, self.ruta_temas)
        pal_sel = tema_sel.get("palette") or {}
        cambio_color = any(
            normalizar_hex(pal_sel.get(k, "")) != normalizar_hex(v.get())
            for k, v in (
                ("AppBackground", self.var_app_bg),
                ("DocColor", self.var_doc_bg),
                ("FontColor", self.var_font_fg),
                ("DocBoundaries", self.var_border),
                ("AccentColor", self.var_accent),
            )
        )
        tema_id = self.tema_actual_id
        tema_final = tema_sel
        if cambio_color:
            tema_id = "estudio_usuario"
            guardar_preset_personalizado(
                tema_id,
                self._construir_datos_actuales(pid="Aquarius Estudio", label="Estudio (Personal)"),
                self.ruta_temas,
            )
            self.tema_actual_id = tema_id
            tema_final = resolver_tema(tema_id, self.ruta_temas)
            self._poblar_lista_paletas()

        apar_deseada = 2 if bool(self.var_oscuro.get()) else 1
        apar_override = apar_deseada if apar_deseada != int(tema_final.get("application_appearance", 2)) else None
        icono_deseado = str(self.var_iconos.get() or "").strip()
        icono_override = icono_deseado if icono_deseado != tema_final.get("symbol_style") else None

        nuevo_ws = {
            "version": 2,
            "workspace": self.var_workspace.get(),
            "theme": tema_id,
            "show_rulers": bool(self.var_reglas.get()),
            "show_statusbar": bool(self.var_status.get()),
            "show_hud": bool(self.var_hud.get()),
            "session_goal_words": meta,
            "dialogue_style": self.var_dialogos.get(),
            "page_preset": self.var_page_preset.get(),
            "application_appearance_override": apar_override,
            "symbol_style_override": icono_override or None,
        }
        self.ui_guard.escribir_estado_workspace(self.user_dir, nuevo_ws)
        self.ws_estado = dict(nuevo_ws)
        en_uso, _ = self.ui_guard.soffice_usa_perfil(self.user_dir)
        if en_uso and self._enviar_comando_vivo({"accion": "aplicar_estudio", "estado": nuevo_ws}):
            self.lbl_estado.configure(text="Cambios enviados al perfil activo (recarga segura si cambia Ribbon/cromo).")
            return
        if not en_uso:
            _filas, codigo = self.ui_guard.reparar(self.user_dir)
            self.lbl_estado.configure(
                text="Configuración aplicada al perfil (exit=%d)." % codigo
            )
        else:
            self.lbl_estado.configure(
                text="Preferencias guardadas. Cierra y reabre Writer para aplicar el cambio de Ribbon/cromo."
            )


def main(argv=None):
    ap = argparse.ArgumentParser(description="Estudio Visual y Rescate de Temas Aquarius")
    ap.add_argument("--rescatar-xcu", default="", help="Ruta a registrymodifications.xcu para rescatar esquemas")
    ap.add_argument("--temas", default=RUTA_THEME_DEFECTO, help="Ruta a aquarius_theme.json")
    ap.add_argument("--perfil", default="real", help="Perfil LibreOffice (clon, real o ruta)")
    ap.add_argument("--cmd", default="", help="Ruta al puente aquarius-cmd.json")
    a = ap.parse_args(argv)

    if a.rescatar_xcu:
        res = rescatar_esquemas_xcu(a.rescatar_xcu, a.temas, guardar=True)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    try:
        import ctypes
        ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

    import tkinter as tk
    import importlib.util
    ug_path = os.path.join(AQUI, "ui_guard.py")
    spec = importlib.util.spec_from_file_location("ui_guard_cli", ug_path)
    ug = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ug)
    user_dir = ug.resolver_perfil(a.perfil)

    root = tk.Tk()
    EstudioVisualApp(root, ruta_temas=a.temas, user_dir=user_dir, ruta_cmd=a.cmd or None)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
