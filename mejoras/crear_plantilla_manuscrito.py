# -*- coding: utf-8 -*-
# Plantilla "Manuscrito literario" para Writer (T3.3 del plan, G7a). Python de LibreOffice:
#   D:\LibreOffice\program\python.exe mejoras\crear_plantilla_manuscrito.py [salida.ott] [--perfil clon|real]
#                                     [--pipe P] [--reusar] [--pdf prueba.pdf]
# Formato estándar de manuscrito literario (tipo William Shunn adaptado al español):
#   - A4, márgenes de 2,54 cm, Times New Roman 12 pt, doble espacio, sangría de primera línea de 1,27 cm;
#   - Control de viudas y huérfanas (2 líneas) y títulos unidos al párrafo siguiente;
#   - Encabezado arriba a la derecha desde la pág. 2 (o todas, estilo editorial): "Apellido / TÍTULO / N.°";
#   - Primera página sin encabezado numerado (First Page / Header distinto): datos de contacto arriba a la izquierda
#     y conteo aproximado de palabras a la derecha con tabulador derecho; título centrado a media página;
#   - Estilo "Separador de escena" con "#" centrado (estándar de manuscrito editorial) y "FIN" centrado al cierre.
import argparse, os, sys
import uno
from com.sun.star.lang import Locale
from com.sun.star.style import TabStop

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "herramientas"))
import lo  # noqa: E402

NOMBRE = "Manuscrito literario.ott"
FUENTE = "Times New Roman"
CM = lambda c: int(round(c * 1000))
LEFT, RIGHT, CENTER = 0, 1, 3
PARRAFO = 0
ITALIC = uno.Enum("com.sun.star.awt.FontSlant", "ITALIC")
TAB_RIGHT = uno.Enum("com.sun.star.style.TabAlign", "RIGHT")


def quitar_colores(doc):
    fam = doc.StyleFamilies
    grupos = (
        ("ParagraphStyles", ["Standard", "Heading", "Text body", "Title", "Subtitle", "Header"]
         + ["Heading %d" % n for n in range(1, 11)]),
        ("CharacterStyles", ["Strong Emphasis", "Emphasis", "Internet link", "Visited Internet Link"]),
    )
    for familia, nombres in grupos:
        estilos = fam.getByName(familia)
        for n in nombres:
            if estilos.hasByName(n):
                try:
                    estilos.getByName(n).setPropertyToDefault("CharColor")
                except Exception:
                    pass


def quitar_estilos_ajenos(doc, conservar=()):
    """Elimina los estilos propios de Dark Castle heredados de la plantilla por defecto del perfil
    («Nota de escena» en gris, «Diálogo», etc.); en una plantilla clara dejarian caras Segoe UI y
    un gris de 2,75:1 sobre blanco. `conservar` = nombres que este generador si crea."""
    para = doc.StyleFamilies.getByName("ParagraphStyles")
    for nombre in ("Nota de escena", "Diálogo", "Separador de escena", "Primer párrafo de escena"):
        if nombre in conservar:
            continue
        if para.hasByName(nombre):
            try:
                para.removeByName(nombre)
            except Exception:
                pass


def fijar_fuente(estilo):
    for prop in ("CharFontName", "CharFontNameAsian", "CharFontNameComplex"):
        estilo.setPropertyValue(prop, FUENTE)


def doble(estilo):
    ls = estilo.ParaLineSpacing
    ls.Mode = 0
    ls.Height = 200
    estilo.ParaLineSpacing = ls


def simple(estilo):
    ls = estilo.ParaLineSpacing
    ls.Mode = 0
    ls.Height = 115
    estilo.ParaLineSpacing = ls


def estilo_nuevo(doc, para, nombre, padre="Standard"):
    if para.hasByName(nombre):
        return para.getByName(nombre)
    s = doc.createInstance("com.sun.star.style.ParagraphStyle")
    para.insertByName(nombre, s)
    s.ParentStyle = padre
    return s


def preparar_estilos(doc):
    quitar_colores(doc)
    quitar_estilos_ajenos(doc, conservar=("Separador de escena", "Primer párrafo de escena"))
    para = doc.StyleFamilies.getByName("ParagraphStyles")

    base = para.getByName("Standard")
    fijar_fuente(base)
    base.CharHeight = 12
    base.CharLocale = Locale("es", "PE", "")
    doble(base)
    base.ParaTopMargin = 0
    base.ParaBottomMargin = 0
    base.ParaOrphans = 2
    base.ParaWidows = 2

    cuerpo = para.getByName("Text body")
    cuerpo.ParaFirstLineIndent = CM(1.27)
    cuerpo.ParaTopMargin = 0
    cuerpo.ParaBottomMargin = 0
    cuerpo.ParaAdjust = LEFT
    cuerpo.ParaOrphans = 2
    cuerpo.ParaWidows = 2
    doble(cuerpo)

    sin_sangria = estilo_nuevo(doc, para, "Primer párrafo de escena", "Text body")
    sin_sangria.ParaFirstLineIndent = 0
    sin_sangria.FollowStyle = "Text body"
    doble(sin_sangria)

    contacto = estilo_nuevo(doc, para, "Contacto manuscrito", "Standard")
    contacto.ParaFirstLineIndent = 0
    simple(contacto)
    ts = TabStop()
    ts.Position = CM(21.0 - 2.54 * 2)  # borde derecho util (15,92 cm)
    ts.Alignment = TAB_RIGHT
    ts.DecimalChar = ","
    ts.FillChar = " "
    contacto.ParaTabStops = (ts,)

    titulo = para.getByName("Title")
    fijar_fuente(titulo)
    titulo.CharHeight = 14
    titulo.CharWeight = 150.0
    titulo.ParaAdjust = CENTER
    titulo.ParaFirstLineIndent = 0
    titulo.ParaTopMargin = CM(3.0)
    titulo.ParaBottomMargin = CM(0.4)
    titulo.ParaKeepTogether = True
    doble(titulo)

    autor_est = estilo_nuevo(doc, para, "Autor manuscrito", "Standard")
    autor_est.ParaAdjust = CENTER
    autor_est.ParaFirstLineIndent = 0
    autor_est.ParaBottomMargin = CM(1.2)
    doble(autor_est)

    fijar_fuente(para.getByName("Heading"))
    for n in range(1, 4):
        h = para.getByName("Heading %d" % n)
        fijar_fuente(h)
        h.CharHeight = 12
        h.CharWeight = 150.0
        h.CharPosture = uno.Enum("com.sun.star.awt.FontSlant", "NONE")
        h.ParaAdjust = CENTER if n == 1 else LEFT
        h.ParaFirstLineIndent = 0
        h.ParaTopMargin = CM(0.8) if n == 1 else CM(0.4)
        h.ParaBottomMargin = CM(0.4)
        h.ParaKeepTogether = True
        doble(h)
    # Niveles 4 a 6 (no usados en el manuscrito): planos y a 12 pt, sin la cursiva de fabrica
    for n in range(4, 7):
        h = para.getByName("Heading %d" % n)
        h.CharPosture = uno.Enum("com.sun.star.awt.FontSlant", "NONE")
        h.CharHeight = 12
        h.CharWeight = 150.0

    sep = estilo_nuevo(doc, para, "Separador de escena", "Standard")
    sep.ParaAdjust = CENTER
    sep.ParaFirstLineIndent = 0
    sep.ParaTopMargin = 0
    sep.ParaBottomMargin = 0
    sep.FollowStyle = "Primer párrafo de escena"
    doble(sep)

    cierre = estilo_nuevo(doc, para, "Cierre manuscrito", "Standard")
    cierre.ParaAdjust = CENTER
    cierre.ParaFirstLineIndent = 0
    cierre.CharWeight = 150.0
    cierre.ParaTopMargin = CM(0.8)
    doble(cierre)

    # Página A4 con márgenes de 2,54 cm y encabezado a la derecha "Apellido / TÍTULO / N.°"
    pagina = doc.StyleFamilies.getByName("PageStyles").getByName("Standard")
    pagina.Width, pagina.Height = 21000, 29700
    for lado in ("LeftMargin", "RightMargin", "TopMargin", "BottomMargin"):
        pagina.setPropertyValue(lado, CM(2.54))
    pagina.HeaderIsOn = True
    pagina.HeaderIsShared = True  # mismo encabezado en páginas pares e impares
    try:
        pagina.FirstIsShared = False  # primera página limpia (estándar Shunn: contacto y conteo arriba)
    except Exception:
        pass
    pagina.HeaderBodyDistance = CM(0.5)

    # HeaderText es el encabezado de las páginas 2+; HeaderTextFirst (si existe) queda vacío
    cab = pagina.HeaderText
    cab.setString("")
    cur = cab.createTextCursor()
    cur.ParaStyleName = "Header"
    fijar_fuente(para.getByName("Header"))
    para.getByName("Header").CharHeight = 12
    cur.ParaAdjust = RIGHT

    for txt, ph, hint in (("", "Apellido", "Tu apellido para el encabezado"),
                          (" / ", "TÍTULO BREVE", "Palabra clave del título en mayúsculas")):
        if txt:
            cab.insertString(cur, txt, False)
        f = doc.createInstance("com.sun.star.text.TextField.JumpEdit")
        f.PlaceHolder = ph
        f.PlaceHolderType = 0
        f.Hint = hint
        cab.insertTextContent(cur, f, False)
    cab.insertString(cur, " / ", False)
    campo = doc.createInstance("com.sun.star.text.TextField.PageNumber")
    campo.NumberingType = 4  # ARABIC
    campo.SubType = uno.Enum("com.sun.star.text.PageNumberType", "CURRENT")
    cab.insertTextContent(cur, campo, False)


def escribir_contenido(doc):
    t = doc.Text
    t.setString("")
    c = t.createTextCursor()

    def marcador(texto, pista):
        f = doc.createInstance("com.sun.star.text.TextField.JumpEdit")
        f.PlaceHolder = texto
        f.PlaceHolderType = 0
        f.Hint = pista
        t.insertTextContent(c, f, False)

    def parrafo(estilo, partes=(), ultimo=False):
        c.ParaStyleName = estilo
        for parte in partes:
            if parte[0] == "campo":
                marcador(parte[1], parte[2])
            else:
                t.insertString(c, parte[0], False)
        if not ultimo:
            t.insertControlCharacter(c, PARRAFO, False)

    # Bloque superior de primera página: contacto a la izquierda y conteo de palabras a la derecha
    parrafo("Contacto manuscrito", [
        ("campo", "Nombre legal del autor", "Tu nombre real para contacto editorial"),
        ("\tAprox. ",),
        ("campo", "3.500", "Redondea el conteo de palabras a la centena más cercana"),
        (" palabras",),
    ])
    parrafo("Contacto manuscrito", [("campo", "Correo electrónico o teléfono", "Datos de contacto")])
    parrafo("Contacto manuscrito", [("campo", "Ciudad, Perú", "Ciudad y país de residencia")])

    # Título centrado hacia media página y seudónimo/firma literaria
    parrafo("Title", [("campo", "Título del relato o novela", "Título de la obra")])
    parrafo("Autor manuscrito", [("por ",), ("campo", "Nombre o seudónimo", "Cómo firmas la obra")])

    # Escena inicial, separador editorial "#" y segunda escena + cierre "FIN"
    parrafo("Primer párrafo de escena", [(
        "—Empieza aquí tu relato —dijo la voz desde el umbral—. El primer párrafo tras el título o tras un "
        "separador de escena va sin sangría; los siguientes llevan sangría automática de 1,27 cm a doble espacio.",
    )])
    parrafo("Text body", [(
        "Este segundo párrafo ya usa «Cuerpo de texto» con sangría de primera línea. Si necesitas dividir escenas "
        "para envío a concursos o editoriales, el estilo «Separador de escena» centra el signo # (o * * *).",
    )])
    parrafo("Separador de escena", [("#",)])
    parrafo("Primer párrafo de escena", [(
        "Aquí comienza la siguiente escena. Al terminar el manuscrito, conserva la marca centrada de cierre debajo.",
    )])
    parrafo("Cierre manuscrito", [("FIN",)], ultimo=True)


def rellenar_y_exportar_pdf(ctx, url_ott, ruta_pdf):
    prueba = lo.abrir_oculto(ctx, url_ott, lo.pv("AsTemplate", True))
    try:
        # Agregar suficiente texto para comprobar tambien el encabezado de la pagina 2
        cur = prueba.Text.createTextCursorByRange(prueba.Text.getEnd())
        for _ in range(14):
            prueba.Text.insertControlCharacter(cur, PARRAFO, False)
            cur.ParaStyleName = "Text body"
            prueba.Text.insertString(
                cur,
                "Párrafo adicional de verificación para forzar el salto natural a la segunda página del manuscrito "
                "literario y comprobar que el encabezado con apellido, título y numeración aparece correctamente.",
                False,
            )
        campos = prueba.TextFields.createEnumeration()
        jumps = []
        while campos.hasMoreElements():
            f = campos.nextElement()
            if f.supportsService("com.sun.star.text.TextField.JumpEdit"):
                jumps.append(f)
        for f in jumps:
            rango = f.getAnchor()
            rango.getText().insertString(rango, f.PlaceHolder, True)
        prueba.storeToURL(
            uno.systemPathToFileUrl(os.path.abspath(ruta_pdf)),
            (lo.pv("FilterName", "writer_pdf_Export"), lo.pv("Overwrite", True)),
        )
    finally:
        prueba.close(True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("salida", nargs="?")
    ap.add_argument("--perfil", default="clon")
    ap.add_argument("--pipe", default="loplantillas")
    ap.add_argument("--reusar", action="store_true")
    ap.add_argument("--pdf", help="crea un documento de prueba desde la plantilla y lo exporta a este PDF")
    a = ap.parse_args()
    salida = a.salida or os.path.join(lo.carpeta_user(a.perfil), "template", NOMBRE)
    os.makedirs(os.path.dirname(os.path.abspath(salida)), exist_ok=True)
    url = uno.systemPathToFileUrl(os.path.abspath(salida))

    with lo.Sesion(a.perfil, a.pipe, reusar=a.reusar) as ctx:
        doc = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            preparar_estilos(doc)
            escribir_contenido(doc)
            doc.storeToURL(url, (lo.pv("FilterName", "writer8_template"), lo.pv("Overwrite", True)))
        finally:
            doc.close(True)
        print("plantilla Manuscrito literario creada:", salida)
        if a.pdf:
            rellenar_y_exportar_pdf(ctx, url, a.pdf)
            print("PDF de prueba:", a.pdf)


if __name__ == "__main__":
    main()
