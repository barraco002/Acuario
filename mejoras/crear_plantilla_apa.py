# -*- coding: utf-8 -*-
# Plantilla "Trabajo académico APA 7" para Writer (T3.1 del plan). Python de LibreOffice:
#   D:\LibreOffice\program\python.exe mejoras\crear_plantilla_apa.py [salida.ott] [--perfil clon|real]
#                                     [--pipe P] [--reusar] [--pdf prueba.pdf]
# Sin salida, la guarda en <perfil>\user\template\Trabajo académico APA 7.ott ("Mis plantillas").
# Arranca su propio soffice sin ventana sobre el perfil (lo.Sesion); con --reusar usa uno abierto en --pipe.
# --pdf: además crea un documento DESDE la plantilla y lo exporta a PDF (para verificar_pdf.py --apa).
#
# Formato: A4, márgenes de 2,54 cm, Times New Roman 12, doble espacio, sangría de 1,27 cm, niveles de título
# APA, número de página arriba a la derecha en todas las páginas, estilos "Referencias APA" (sangría francesa),
# "Cita en bloque APA" y "Portada APA". Contenido: portada de estudiante con marcadores (campos JumpEdit),
# página 2 con el título como Título 1 y un párrafo de cuerpo, y página de Referencias con dos ejemplos.
import argparse, os, sys
import uno
from com.sun.star.lang import Locale

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "herramientas"))
import lo  # noqa: E402

NOMBRE = "Trabajo académico APA 7.ott"
FUENTE = "Times New Roman"
CM = lambda c: int(round(c * 1000))  # 1/100 mm
LEFT, RIGHT, CENTER = 0, 1, 3        # ParagraphAdjust
PARRAFO = 0                          # ControlCharacter.PARAGRAPH_BREAK
SALTO_PAGINA = uno.Enum("com.sun.star.style.BreakType", "PAGE_BEFORE")
SIN_SALTO = uno.Enum("com.sun.star.style.BreakType", "NONE")
ITALIC = uno.Enum("com.sun.star.awt.FontSlant", "ITALIC")

CUERPO = ("Escribe aquí el texto del trabajo. Este párrafo usa el estilo «Cuerpo de texto»: Times New Roman 12, "
          "doble espacio y sangría de 1,27 cm en la primera línea, como pide APA 7. Para una cita de 40 palabras "
          "o más usa el estilo «Cita en bloque APA»; para la lista final de fuentes, «Referencias APA».")
REFERENCIAS = [
    [("Apellido, A. A., y Apellido, B. B. (2024). ", None), ("Título del libro: Subtítulo del libro", "Emphasis"),
     (" (2.ª ed.). Editorial. https://doi.org/10.0000/0000000000", None)],
    [("Apellido, C. C. (2023). Título del artículo de la revista. ", None),
     ("Nombre de la Revista, 12", "Emphasis"), ("(3), 45-67. https://doi.org/10.0000/0000000000", None)],
]


def quitar_colores(doc):
    """Si el perfil tiene una plantilla por defecto (Dark Castle), el documento nuevo hereda sus colores.
    Se devuelven a su valor por defecto para que todo salga negro al imprimir."""
    fam = doc.StyleFamilies
    grupos = (("ParagraphStyles", ["Standard", "Heading", "Text body", "Title", "Subtitle"] +
               ["Heading %d" % n for n in range(1, 11)]),
              ("CharacterStyles", ["Strong Emphasis", "Emphasis", "Internet link", "Visited Internet Link"]))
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


def fuente(estilo):
    for prop in ("CharFontName", "CharFontNameAsian", "CharFontNameComplex"):
        estilo.setPropertyValue(prop, FUENTE)


def estilo_nuevo(doc, para, nombre, padre="Standard"):
    if para.hasByName(nombre):
        return para.getByName(nombre)
    s = doc.createInstance("com.sun.star.style.ParagraphStyle")
    para.insertByName(nombre, s)
    s.ParentStyle = padre
    return s


def doble(estilo):
    # Doble espacio explícito: en LO 26 "Cuerpo de texto" trae su propio interlineado de 115 %.
    ls = estilo.ParaLineSpacing; ls.Mode = 0; ls.Height = 200; estilo.ParaLineSpacing = ls


def preparar_estilos(doc):
    quitar_colores(doc)
    quitar_estilos_ajenos(doc)
    para = doc.StyleFamilies.getByName("ParagraphStyles")
    base = para.getByName("Standard")
    fuente(base)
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

    fuente(para.getByName("Heading"))
    doble(para.getByName("Heading"))
    para.getByName("Heading").ParaTopMargin = 0
    para.getByName("Heading").ParaBottomMargin = 0
    para.getByName("Heading").ParaKeepTogether = True
    # Niveles APA 7: 1 centrado negrita; 2 izq. negrita; 3 izq. negrita cursiva; 4 sangrado negrita;
    # 5 sangrado negrita cursiva.
    for n in range(1, 6):
        h = para.getByName("Heading %d" % n)
        h.CharHeight = 12
        h.CharWeight = 150.0
        h.ParaTopMargin = 0
        h.ParaBottomMargin = 0
        h.ParaAdjust = CENTER if n == 1 else LEFT
        h.ParaKeepTogether = True
        doble(h)
        # Postura explicita siempre: si no, los niveles sin cursiva heredan la de fabrica.
        # Desvio: los niveles 4/5 van en bloque (sangrado), no «run-in» como pide APA 7.
        h.CharPosture = ITALIC if n in (3, 5) else uno.Enum("com.sun.star.awt.FontSlant", "NONE")
        if n in (4, 5):
            h.ParaLeftMargin = CM(1.27)
    # Sin nivel 6 (APA 7 solo define 5): se deja plano por si el usuario lo llega a usar
    h6 = para.getByName("Heading 6")
    h6.CharPosture = uno.Enum("com.sun.star.awt.FontSlant", "NONE")
    h6.CharWeight = 150.0

    titulo = para.getByName("Title")
    fuente(titulo)
    titulo.CharHeight = 12
    titulo.CharWeight = 150.0
    titulo.ParaAdjust = CENTER
    titulo.ParaTopMargin = 0
    titulo.ParaBottomMargin = 0
    doble(titulo)

    portada = estilo_nuevo(doc, para, "Portada APA")
    portada.ParaAdjust = CENTER
    portada.ParaFirstLineIndent = 0

    ref = estilo_nuevo(doc, para, "Referencias APA")
    ref.ParaLeftMargin = CM(1.27)
    ref.ParaFirstLineIndent = -CM(1.27)

    cita = estilo_nuevo(doc, para, "Cita en bloque APA")
    cita.ParaLeftMargin = CM(1.27)
    cita.ParaFirstLineIndent = 0
    for estilo in (portada, ref, cita):
        doble(estilo)

    # Página A4, márgenes de 2,54 cm y número de página arriba a la derecha (en todas las páginas)
    pagina = doc.StyleFamilies.getByName("PageStyles").getByName("Standard")
    pagina.Width, pagina.Height = 21000, 29700
    for lado in ("LeftMargin", "RightMargin", "TopMargin", "BottomMargin"):
        pagina.setPropertyValue(lado, CM(2.54))
    pagina.HeaderIsOn = True
    pagina.HeaderBodyDistance = CM(0.5)
    cab = pagina.HeaderText
    cab.setString("")
    cur = cab.createTextCursor()
    cur.ParaStyleName = "Header"
    cur.ParaAdjust = RIGHT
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
        f.PlaceHolderType = 0  # PlaceholderType.TEXT
        f.Hint = pista
        t.insertTextContent(c, f, False)

    def parrafo(estilo, partes=(), salto=False, ultimo=False):
        c.ParaStyleName = estilo
        c.BreakType = SALTO_PAGINA if salto else SIN_SALTO
        for parte in partes:
            if parte[0] == "campo":
                marcador(parte[1], parte[2])
            else:
                texto, estilo_car = parte
                c.CharStyleName = estilo_car or "Standard"
                t.insertString(c, texto, False)
                c.CharStyleName = "Standard"
        if not ultimo:
            t.insertControlCharacter(c, PARRAFO, False)

    # Portada de estudiante APA 7: título a 3-4 líneas del margen, centrado y en negrita
    for _ in range(3):
        parrafo("Portada APA")
    parrafo("Title", [("campo", "Título del trabajo", "Escribe el título del trabajo")])
    parrafo("Portada APA")
    parrafo("Portada APA", [("campo", "Nombres y apellidos del autor", "Tu nombre completo")])
    parrafo("Portada APA", [("Universidad Nacional Federico Villarreal", None)])
    parrafo("Portada APA", [("campo", "Facultad o escuela profesional", "Por ejemplo: Facultad de Derecho y Ciencia Política")])
    parrafo("Portada APA", [("campo", "Curso", "Nombre y código del curso")])
    parrafo("Portada APA", [("campo", "Nombre del docente", "Docente del curso")])
    parrafo("Portada APA", [("campo", "Fecha de entrega", "Por ejemplo: 5 de diciembre de 2026")])
    # Página 2: el título otra vez como Título 1 y el cuerpo
    parrafo("Heading 1", [("campo", "Título del trabajo", "Repite el título del trabajo")], salto=True)
    parrafo("Text body", [(CUERPO, None)])
    # Página final: Referencias
    parrafo("Heading 1", [("Referencias", None)], salto=True)
    for i, ref in enumerate(REFERENCIAS):
        parrafo("Referencias APA", ref, ultimo=(i == len(REFERENCIAS) - 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("salida", nargs="?")
    ap.add_argument("--perfil", default="clon")
    ap.add_argument("--pipe", default="loplantillas")
    ap.add_argument("--reusar", action="store_true")
    ap.add_argument("--pdf", help="crea un documento desde la plantilla y lo exporta a este PDF")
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
        print("plantilla APA creada:", salida)
        if a.pdf:
            prueba = lo.abrir_oculto(ctx, url, lo.pv("AsTemplate", True))
            try:
                # Los marcadores no salen en el PDF: se rellenan como lo haría el usuario (texto en su lugar)
                campos = prueba.TextFields.createEnumeration()
                jumps = []
                while campos.hasMoreElements():
                    f = campos.nextElement()
                    if f.supportsService("com.sun.star.text.TextField.JumpEdit"):
                        jumps.append(f)
                for f in jumps:
                    rango = f.getAnchor()
                    rango.getText().insertString(rango, f.PlaceHolder, True)
                prueba.storeToURL(uno.systemPathToFileUrl(os.path.abspath(a.pdf)),
                                  (lo.pv("FilterName", "writer_pdf_Export"), lo.pv("Overwrite", True)))
            finally:
                prueba.close(True)
            print("PDF de prueba:", a.pdf)


if __name__ == "__main__":
    main()
