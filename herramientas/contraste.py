# Contraste WCAG 2.2 de los colores del tema AQUARIUS (formula del Apendice B13 del plan).
# Fuente unica: mejoras\aquarius_theme.json (esquema, template_styles, light_equivalents, overlay).
# Python del sistema. Uso:
#   python herramientas\contraste.py [--xcu RUTA]
# Por defecto lee el registrymodifications.xcu del clon (D:\temp\lo-pruebas\perfil\user).
# Codigo de salida = numero de pares "Bajo" + omitidos.
import argparse, json, re, sys
import os
import xml.etree.ElementTree as ET

OOR = "{http://openoffice.org/2001/registry}"
JSON_TEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mejoras", "aquarius_theme.json")
with open(JSON_TEMA, encoding="utf-8") as f:
    TEMA_JSON = json.load(f)
ESQUEMA = TEMA_JSON["scheme_name"]  # nodo XCU "AQUARIUS"
XCU_CLON = r"D:\temp\lo-pruebas\perfil\user\registrymodifications.xcu"
# Colores de estilo de la plantilla AQUARIUS.ott (template_styles); no estan en el esquema.
_ts = TEMA_JSON["template_styles"]
TITULO1, TITULOS, ENFASIS, NOTA_ESCENA = _ts["Heading1"], _ts["Heading2_6"], _ts["Emphasis"], _ts["NotaDeEscena"]
LIGHT = TEMA_JSON["light_equivalents"]
OVERLAY = TEMA_JSON["overlay"]

# (descripcion, primer plano, fondo, minimo). Texto: 4,5:1. Lineas, marcas e indicadores: 3:1 (WCAG 1.4.11).
PARES = [
    ("Texto de ventana", "WindowTextColor", "WindowColor", 4.5),
    ("Texto de boton", "ButtonTextColor", "ButtonColor", 4.5),
    ("Texto de menu", "MenuTextColor", "MenuColor", 4.5),
    ("Texto de la barra de menus", "MenuBarTextColor", "MenuBarColor", 4.5),
    ("Menu resaltado", "MenuHighlightTextColor", "MenuHighlightColor", 4.5),
    ("Barra de menus resaltada", "MenuBarHighlightTextColor", "MenuBarHighlightColor", 4.5),
    ("Texto activo", "ActiveTextColor", "ActiveColor", 4.5),
    ("Texto inactivo", "InactiveTextColor", "InactiveColor", 4.5),
    # T6.2: LO pinta en blanco el elemento elegido de listas, arboles y pestanas sobre AccentColor (medido en las
    # capturas w4, s1 y g1 a g4)
    ("Seleccion en listas y pestanas", "#FFFFFF", "AccentColor", 4.5),
    ("Documento: texto", "FontColor", "DocColor", 4.5),
    ("Documento: Titulo 1", TITULO1, "DocColor", 4.5),
    ("Documento: Titulos 2 a 6", TITULOS, "DocColor", 4.5),
    ("Documento: enfasis", ENFASIS, "DocColor", 4.5),
    ("Documento: enlaces", "Links", "DocColor", 4.5),
    ("Documento: NotaDeEscena (plantilla)", NOTA_ESCENA, "DocColor", 4.5),
    ("Calc: texto", "CalcText", "DocColor", 4.5),
    ("Calc: valores", "CalcValue", "DocColor", 4.5),
    ("Calc: formulas", "CalcFormula", "DocColor", 4.5),
    ("Ortografia", "Spell", "DocColor", 3.0),
    ("Gramatica", "Grammar", "DocColor", 3.0),
    ("Marcas de formato", "WriterNonPrintChars", "DocColor", 3.0),
    ("Saltos de pagina (Writer)", "WriterPageBreaks", "DocColor", 3.0),
    ("Limites de tablas", "TableBoundaries", "DocColor", 3.0),
    ("Limites de secciones", "WriterSectionBoundaries", "DocColor", 3.0),
    ("Cuadricula de texto (Writer)", "WriterTextGrid", "DocColor", 3.0),
    ("Rejilla de Calc", "CalcGrid", "DocColor", 3.0),
    ("Saltos de pagina (Calc)", "CalcPageBreak", "DocColor", 3.0),
    ("Saltos de pagina automaticos (Calc)", "CalcPageBreakAutomatic", "DocColor", 3.0),
    ("Cuadricula de Draw", "DrawGrid", "DocColor", 3.0),
    # DocBoundaries: desactivado en el esquema (IsVisible=false en aplicar_tema.py); sin par a proposito.
    # Overlay de Escritura: borde/fondo SIN par a proposito (como DocBoundaries): es un marco decorativo de 1px,
    # no texto ni indicador; su ratio 2.08 nunca carga informacion. Fijar un minimo aqui haria imposible el 0/0.
    ("Overlay: texto/fondo", OVERLAY["texto"], OVERLAY["fondo"], 4.5),
    ("Overlay: fila/fondo", OVERLAY["fila"], OVERLAY["fondo"], 4.5),
    ("Overlay: sprint/fondo", OVERLAY["sprint"], OVERLAY["fondo"], 4.5),
    ("Overlay: fila/hover", OVERLAY["fila"], OVERLAY["hover"], 4.5),
    ("Overlay: texto/hover", OVERLAY["texto"], OVERLAY["hover"], 4.5),
    # Tema claro (light_equivalents del JSON, validados por AlternarTema): sobre #FFFFFF. H1 es texto grande: 3.0.
    ("Tema claro: titulo 1", LIGHT["Heading1"], "#FFFFFF", 3.0),
    ("Tema claro: titulos 2 a 6", LIGHT["Heading2_6"], "#FFFFFF", 4.5),
    ("Tema claro: enfasis", LIGHT["Emphasis"], "#FFFFFF", 4.5),
    ("Tema claro: enlaces", LIGHT["Links"], "#FFFFFF", 4.5),
    ("Tema claro: texto (FontColor)", LIGHT["FontColor"], "#FFFFFF", 4.5),
    ("Tema claro: NotaDeEscena", LIGHT["NotaDeEscena"], "#FFFFFF", 4.5),
    # Ronda QoL/visual 2026-12-08: foregrounds del esquema que aun no tenian par (medidos sobre DocColor/App)
    ("Texto deshabilitado (ventana)", "DisabledTextColor", "WindowColor", 4.5),
    ("Texto deshabilitado (app)", "DisabledTextColor", "AppBackground", 4.5),
    ("Enlaces visitados", "LinksVisited", "DocColor", 4.5),
    ("Cursor/foco de celda Calc", "CalcCellFocus", "DocColor", 3.0),
    ("Detective de Calc", "CalcDetective", "DocColor", 3.0),
    ("Error del detective Calc", "CalcDetectiveError", "DocColor", 3.0),
    ("Referencias Calc", "CalcReference", "DocColor", 3.0),
    ("Comentarios Calc (borde)", "CalcComments", "DocColor", 3.0),
    ("Saltos manuales Calc", "CalcPageBreakManual", "DocColor", 3.0),
    ("Solape de texto Calc", "CalcTextOverflow", "DocColor", 3.0),
    ("Marcas inteligentes", "SmartTags", "DocColor", 3.0),
    ("Cursor directo Writer", "WriterDirectCursor", "DocColor", 3.0),
    ("Marca encabezado/pie Writer", "WriterHeaderFooterMark", "DocColor", 3.0),
    ("Borde activo (indicador)", "ActiveBorderColor", "AppBackground", 3.0),
    # Fondos/superficies sin par propio (su contraste lo dan los textos de arriba): BaseColor, FaceColor,
    # FieldColor, DisabledColor, CalcNotesBackground, CalcProtectedBackground, WriterFieldShadings,
    # WriterIdxShadings, SeparatorColor, MenuBorderColor, InactiveBorderColor, Shadow, ShadowColor.
]


def lum(h):
    r, g, b = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contraste(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def oscurecer(h, n):
    """Como Color::DecreaseLuminance de LibreOffice: resta n a cada canal, sin bajar de 0."""
    return "#%02X%02X%02X" % tuple(max(int(h[i:i + 2], 16) - n, 0) for i in (1, 3, 5))


def leer_esquema(xcu):
    """Colores del esquema: admite el nodo 'replace' de aplicar_tema.py y el formato de una propiedad por item."""
    colores = {}
    raiz = ET.parse(xcu).getroot()
    patron = re.compile(r"/org\.openoffice\.Office\.UI/ColorScheme/ColorSchemes/"
                        r"org\.openoffice\.Office\.UI:ColorScheme\['%s'\]/(\w+)$" % re.escape(ESQUEMA))

    def color_de(nodo):
        for prop in nodo.findall("prop"):
            if prop.get(OOR + "name") == "Color":
                v = prop.find("value")
                if v is not None and v.text:
                    return "#%06X" % int(v.text)
        return None

    for item in raiz.iter("item"):
        ruta = item.get(OOR + "path", "")
        if ruta == "/org.openoffice.Office.UI/ColorScheme/ColorSchemes":
            for esquema in item.findall("node"):
                if esquema.get(OOR + "name") == ESQUEMA:
                    for hijo in esquema.findall("node"):
                        c = color_de(hijo)
                        if c:
                            colores[hijo.get(OOR + "name")] = c
        m = patron.match(ruta)
        if m:
            c = color_de(item)
            if c:
                colores[m.group(1)] = c
    return colores


def gris_minimo(fondo, minimo, fg):
    """Gris mas oscuro (o mas claro, si el fondo es claro) que cumple el minimo; None si fg no es gris."""
    if not (fg[1:3] == fg[3:5] == fg[5:7]):
        return None
    candidatos = ["#%02X%02X%02X" % (g, g, g) for g in range(256) if contraste("#%02X%02X%02X" % (g, g, g), fondo) >= minimo]
    if not candidatos:
        return None
    # el gris que cumple mas cercano al actual
    actual = int(fg[1:3], 16)
    return min(candidatos, key=lambda c: abs(int(c[1:3], 16) - actual))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xcu", default=XCU_CLON)
    a = ap.parse_args()
    colores = leer_esquema(a.xcu)
    if not colores:
        print("FAIL: no encontre el esquema '%s' en %s" % (ESQUEMA, a.xcu))
        return 1
    bajos = 0
    omitidos = 0
    print("%-38s %-9s %-9s %6s %5s  %s" % ("Par", "Color", "Fondo", "Ratio", "Min", "Estado"))
    for desc, fg, bg, minimo in PARES:
        cf = fg if fg.startswith("#") else colores.get(fg)
        cb = bg if bg.startswith("#") else colores.get(bg)
        if not cf or not cb:
            # Un color ausente del esquema NO es neutro: cuenta como fallo (antes V70 podía dar PASS con colores perdidos)
            omitidos += 1
            print("%-38s %-9s %-9s %6s %5s  OMITIDO (falta %s en el esquema)" % (desc, cf or "?", cb or "?", "", minimo, fg if not cf else bg))
            continue
        r = contraste(cf, cb)
        estado = "OK" if r >= minimo else "Bajo"
        extra = ""
        if estado == "Bajo":
            bajos += 1
            sug = gris_minimo(cb, minimo, cf)
            if sug:
                extra = "  -> minimo %s (%.2f:1)" % (sug, contraste(sug, cb))
        print("%-38s %-9s %-9s %6.2f %5.1f  %s%s" % (desc, cf, cb, r, minimo, estado, extra))
    # T6.3: comentarios por autor. LibreOffice pinta el fondo con el color del autor oscurecido 80 por canal (arriba,
    # texto del documento) y 40 (abajo, nombre y fecha en blanco); la linea de anclaje va con el color tal cual.
    # Es un modelo conservador: en la captura real (w6, herramientas\medir_comentarios.ps1) el fondo del texto es aun
    # mas oscuro y todas las lineas dieron 8,65:1 o mas. La prueba que vale es la captura.
    for n in range(1, 10):
        a = colores.get("Author%d" % n)
        if not a:
            omitidos += 1
            print("%-38s %-9s %-9s %6s %5s  OMITIDO (usa el color de fabrica)" % ("Comentarios del autor %d" % n, "?", "", "", ""))
            continue
        for desc, cf, cb, minimo in (("Autor %d: texto" % n, colores.get("FontColor", "#FFFFFF"), oscurecer(a, 80), 4.5),
                                     ("Autor %d: nombre y fecha" % n, "#FFFFFF", oscurecer(a, 40), 4.5),
                                     ("Autor %d: linea de anclaje" % n, a, colores.get("DocColor", "#000000"), 3.0)):
            r = contraste(cf, cb)
            estado = "OK" if r >= minimo else "Bajo"
            bajos += estado == "Bajo"
            print("%-38s %-9s %-9s %6.2f %5.1f  %s" % (desc, cf, cb, r, minimo, estado))
    print("Pares bajos: %d | Omitidos: %d" % (bajos, omitidos))
    return bajos + omitidos


if __name__ == "__main__":
    sys.exit(main())
