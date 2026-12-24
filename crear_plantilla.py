# -*- coding: utf-8 -*-
# Crea la plantilla de Writer del tema elegido. F3.1: los colores de estilos viven SOLO en
# mejoras\aquarius_theme.json ("template_styles" de cada tema). Python de LibreOffice:
#   D:\LibreOffice\program\python.exe crear_plantilla.py [salida.ott] [--perfil clon|real] [--pipe P] [--reusar]
#                                                         [--fijar-por-defecto] [--tema aquarius|dark-castle]
# --tema por defecto = dark-castle (comportamiento historico; Dark Castle.ott es la reversion legacy).
# --tema aquarius genera AQUARIUS.ott con la variante A. Sin salida: <perfil>\user\template\<del tema>.ott.
# Arranca su propio soffice sin ventana (lo.Sesion).
# --fijar-por-defecto: la deja como plantilla por defecto de Writer EN ESE PERFIL. En el clon sirve para que no
#   apunte al archivo del perfil real (trampa 19).
# T3.2 (2026-12-05): agrega el estilo de parrafo "Separador de escena" (centrado, 0,4 cm arriba y abajo, sin
# sangria, siguiente estilo "Cuerpo de texto") para escribir * * * entre escenas. Lo demas no cambia.
import argparse, json, os, sys
import uno

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "herramientas"))
import lo  # noqa: E402

# Los hex de estilos se leen de la fuente unica; aqui no se repite ninguno.
_RUTA_TEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mejoras", "aquarius_theme.json")
with open(_RUTA_TEMA, encoding="utf-8") as _f:
    _TEMA_JSON = json.load(_f)
FUENTE = "Segoe UI"
CENTER = 3
FABRICA_WRITER = "com.sun.star.text.TextDocument"


def _dec(hexcol):
    return int(hexcol.lstrip("#"), 16)


def aplicar_estilos(doc, estilos, fuente=FUENTE):
    h1 = _dec(estilos["Heading1"])
    h26 = _dec(estilos["Heading2_6"])
    enfasis = _dec(estilos["Emphasis"])
    enlaces = _dec(estilos["InternetLink"])
    nota_col = _dec(estilos["NotaDeEscena"])
    fam = doc.StyleFamilies
    para = fam.getByName("ParagraphStyles")
    chars = fam.getByName("CharacterStyles")

    base = para.getByName("Standard")
    for prop in ("CharFontName", "CharFontNameAsian", "CharFontNameComplex"):
        base.setPropertyValue(prop, fuente)
    base.CharHeight = 12
    ls = base.ParaLineSpacing; ls.Mode = 0; ls.Height = 150; base.ParaLineSpacing = ls  # interlineado 1,5 como Obsidian
    base.ParaOrphans = 2
    base.ParaWidows = 2

    cuerpo = para.getByName("Text body")
    cuerpo.ParaBottomMargin = 300  # 3 mm entre parrafos
    cuerpo.ParaOrphans = 2
    cuerpo.ParaWidows = 2
    # Interlineado 1,5 EXPLICITO en el cuerpo: «Text body» trae 115 % propio que anula el de Standard
    ls_c = cuerpo.ParaLineSpacing; ls_c.Mode = 0; ls_c.Height = 150; cuerpo.ParaLineSpacing = ls_c

    heading = para.getByName("Heading")
    for prop in ("CharFontName", "CharFontNameAsian", "CharFontNameComplex"):
        heading.setPropertyValue(prop, fuente)
    heading.ParaKeepTogether = True

    tamanos = {1: 22, 2: 18, 3: 16, 4: 14, 5: 13, 6: 12}
    for n in range(1, 7):
        h = para.getByName("Heading %d" % n)
        h.CharColor = h1 if n == 1 else h26
        h.CharWeight = 150.0  # negrita
        h.CharHeight = tamanos[n]
        h.ParaKeepTogether = True

    para.getByName("Title").CharColor = _dec(estilos["Title"])

    # DEUDA C21: enfasis/enlaces ya no son vars muertas: mandan en sus estilos.
    for nombre, italica, color_dec in (("Strong Emphasis", False, _dec(estilos["StrongEmphasis"])),
                                       ("Emphasis", True, enfasis)):
        c = chars.getByName(nombre)
        c.CharColor = color_dec
        if italica:
            c.CharPosture = uno.Enum("com.sun.star.awt.FontSlant", "ITALIC")
        else:
            c.CharWeight = 150.0
    for nombre, color_dec in (("Internet link", enlaces),
                              ("Visited Internet Link", _dec(estilos["VisitedInternetLink"]))):
        chars.getByName(nombre).CharColor = color_dec

    # T3.2: separador de escena
    if para.hasByName("Separador de escena"):
        sep = para.getByName("Separador de escena")
    else:
        sep = doc.createInstance("com.sun.star.style.ParagraphStyle")
        para.insertByName("Separador de escena", sep)
    sep.ParentStyle = "Standard"
    sep.ParaAdjust = CENTER
    sep.ParaFirstLineIndent = 0
    sep.ParaTopMargin = 400     # 0,4 cm
    sep.ParaBottomMargin = 400
    sep.FollowStyle = "Text body"

    # Estilos literarios extra para narrativa (dialogo fluido y notas/sinopsis de escena)
    if para.hasByName("Diálogo"):
        dlg = para.getByName("Diálogo")
    else:
        dlg = doc.createInstance("com.sun.star.style.ParagraphStyle")
        para.insertByName("Diálogo", dlg)
    dlg.ParentStyle = "Text body"
    dlg.ParaFirstLineIndent = 800   # 0,8 cm sangria literaria
    dlg.ParaBottomMargin = 120      # 1,2 mm entre parlamentos
    dlg.FollowStyle = "Diálogo"

    if para.hasByName("Nota de escena"):
        nota = para.getByName("Nota de escena")
    else:
        nota = doc.createInstance("com.sun.star.style.ParagraphStyle")
        para.insertByName("Nota de escena", nota)
    nota.ParentStyle = "Text body"
    nota.CharColor = nota_col
    nota.CharPosture = uno.Enum("com.sun.star.awt.FontSlant", "ITALIC")
    nota.ParaLeftMargin = 600
    nota.ParaBottomMargin = 200
    nota.FollowStyle = "Text body"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("salida", nargs="?")
    ap.add_argument("--perfil", default="clon")
    ap.add_argument("--pipe", default="loplantillas")
    ap.add_argument("--reusar", action="store_true")
    ap.add_argument("--fijar-por-defecto", action="store_true")
    ap.add_argument("--tema", default="dark-castle", choices=["aquarius", "dark-castle", "obsidian"],
                    help="tema del JSON (defecto: dark-castle, comportamiento historico)")
    a = ap.parse_args()
    seccion = _TEMA_JSON if a.tema == "aquarius" else _TEMA_JSON[a.tema.replace("-", "_")]
    salida = os.path.abspath(a.salida or os.path.join(lo.carpeta_user(a.perfil), "template", seccion["template_filename"]))
    url = uno.systemPathToFileUrl(salida)
    with lo.Sesion(a.perfil, a.pipe, reusar=a.reusar) as ctx:
        doc = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            aplicar_estilos(doc, seccion["template_styles"], seccion.get("fuente", FUENTE))
            doc.storeToURL(url, (lo.pv("FilterName", "writer8_template"), lo.pv("Overwrite", True)))
        finally:
            doc.close(True)
        print("plantilla creada:", salida)
        if a.fijar_por_defecto:
            raiz = lo.config(ctx, "/org.openoffice.Setup/Office/Factories", escribir=True)
            raiz.getByName(FABRICA_WRITER).replaceByName("ooSetupFactoryTemplateFile", url)
            raiz.commitChanges()
            print("plantilla por defecto de Writer en el perfil %s: %s" % (a.perfil, url))


if __name__ == "__main__":
    main()
