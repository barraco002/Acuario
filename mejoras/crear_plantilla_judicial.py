# -*- coding: utf-8 -*-
# Plantilla "Escrito judicial" peruano para Writer (T3.4 del plan, G7b). Python de LibreOffice:
#   D:\LibreOffice\program\python.exe mejoras\crear_plantilla_judicial.py [salida.ott] [--perfil clon|real]
#                                     [--pipe P] [--reusar] [--pdf prueba.pdf]
# Estructura forense habitual ante el Poder Judicial del Perú (CPC art. 130 / SINOE):
#   1. Bloque superior derecho: EXPEDIENTE N.°, ESPECIALISTA, CUADERNO, ESCRITO N.° y SUMILLA en negrita;
#   2. Destinatario: SEÑOR JUEZ DEL … JUZGADO …;
#   3. Apersonamiento / identificación (nombre, DNI, domicilio real, domicilio procesal y Casilla Electrónica SINOE);
#   4. I. PETITORIO ("Que, …") · II. FUNDAMENTOS DE HECHO · III. FUNDAMENTOS DE DERECHO · IV. MEDIOS PROBATORIOS;
#   5. V. ANEXOS (1-A, 1-B, 1-C…);
#   6. POR TANTO: "A usted, señor Juez, pido…";
#   7. OTROSÍ DIGO:;
#   8. Lugar y fecha + bloque de firma de la parte y del abogado con registro CAL.
import argparse, os, sys
import uno
from com.sun.star.lang import Locale

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "herramientas"))
import lo  # noqa: E402

NOMBRE = "Escrito judicial.ott"
FUENTE = "Times New Roman"
CM = lambda c: int(round(c * 1000))
LEFT, RIGHT, CENTER, BLOCK = 0, 1, 3, 2  # ParagraphAdjust: BLOCK = 2 (justificado)
PARRAFO = 0


def quitar_colores(doc):
    fam = doc.StyleFamilies
    grupos = (
        ("ParagraphStyles", ["Standard", "Heading", "Text body", "Title", "Subtitle", "Footer"]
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


def espaciado_15(estilo):
    ls = estilo.ParaLineSpacing
    ls.Mode = 0
    ls.Height = 150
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
    quitar_estilos_ajenos(doc)
    para = doc.StyleFamilies.getByName("ParagraphStyles")

    base = para.getByName("Standard")
    fijar_fuente(base)
    base.CharHeight = 12
    base.CharLocale = Locale("es", "PE", "")
    espaciado_15(base)
    base.ParaTopMargin = 0
    base.ParaBottomMargin = CM(0.2)
    base.ParaOrphans = 2
    base.ParaWidows = 2

    cuerpo = para.getByName("Text body")
    cuerpo.ParaAdjust = BLOCK
    cuerpo.ParaFirstLineIndent = CM(1.25)
    cuerpo.ParaBottomMargin = CM(0.25)
    cuerpo.ParaOrphans = 2
    cuerpo.ParaWidows = 2
    espaciado_15(cuerpo)

    sumilla = estilo_nuevo(doc, para, "Sumilla judicial", "Standard")
    sumilla.ParaLeftMargin = CM(7.5)   # mitad derecha de la hoja (formato forense peruano)
    sumilla.ParaFirstLineIndent = 0
    sumilla.ParaAdjust = LEFT
    sumilla.ParaBottomMargin = CM(0.1)
    simple(sumilla)

    sumilla_final = estilo_nuevo(doc, para, "Sumilla negrita", "Sumilla judicial")
    sumilla_final.CharWeight = 150.0
    sumilla_final.ParaAdjust = RIGHT
    sumilla_final.ParaTopMargin = CM(0.15)
    sumilla_final.ParaBottomMargin = CM(0.5)
    simple(sumilla_final)

    juez = estilo_nuevo(doc, para, "Destinatario judicial", "Standard")
    juez.CharWeight = 150.0
    juez.ParaAdjust = LEFT
    juez.ParaFirstLineIndent = 0
    juez.ParaTopMargin = CM(0.3)
    juez.ParaBottomMargin = CM(0.35)
    juez.ParaKeepTogether = True
    espaciado_15(juez)

    fijar_fuente(para.getByName("Heading"))
    seccion = para.getByName("Heading 1")
    fijar_fuente(seccion)
    seccion.CharHeight = 12
    seccion.CharWeight = 150.0
    seccion.ParaAdjust = LEFT
    seccion.ParaFirstLineIndent = 0
    seccion.ParaTopMargin = CM(0.35)
    seccion.ParaBottomMargin = CM(0.15)
    seccion.ParaKeepTogether = True
    espaciado_15(seccion)

    # Niveles 2 a 6: planos, a 12 pt y sin la mezcla de fabrica (cursivas, 18 pt, Title 28 pt)
    for n in range(2, 7):
        h = para.getByName("Heading %d" % n)
        h.CharPosture = uno.Enum("com.sun.star.awt.FontSlant", "NONE")
        h.CharHeight = 12
        h.CharWeight = 150.0
        h.ParaAdjust = LEFT
        h.ParaFirstLineIndent = 0
        espaciado_15(h)

    anexo = estilo_nuevo(doc, para, "Anexo judicial", "Text body")
    anexo.ParaLeftMargin = CM(1.25)
    anexo.ParaFirstLineIndent = -CM(1.25)
    anexo.ParaBottomMargin = CM(0.15)
    espaciado_15(anexo)

    firma = estilo_nuevo(doc, para, "Firma judicial", "Standard")
    firma.ParaAdjust = CENTER
    firma.ParaFirstLineIndent = 0
    firma.ParaTopMargin = CM(1.4)
    firma.ParaBottomMargin = CM(0.1)
    simple(firma)

    # Página A4: margen izquierdo forense amplio (3,0 cm para cosido/expediente) y 2,5 cm en los demás lados (CPC art. 130)
    pagina = doc.StyleFamilies.getByName("PageStyles").getByName("Standard")
    pagina.Width, pagina.Height = 21000, 29700
    pagina.LeftMargin = CM(3.0)
    pagina.RightMargin = CM(2.5)
    pagina.TopMargin = CM(2.5)
    pagina.BottomMargin = CM(2.5)
    pagina.FooterIsOn = True
    pagina.FooterBodyDistance = CM(0.5)
    pie = pagina.FooterText
    pie.setString("")
    cur = pie.createTextCursor()
    cur.ParaStyleName = "Footer"
    fijar_fuente(para.getByName("Footer"))
    para.getByName("Footer").CharHeight = 10
    cur.ParaAdjust = RIGHT
    pie.insertString(cur, "Página ", False)
    num = doc.createInstance("com.sun.star.text.TextField.PageNumber")
    num.NumberingType = 4
    num.SubType = uno.Enum("com.sun.star.text.PageNumberType", "CURRENT")
    pie.insertTextContent(cur, num, False)
    pie.insertString(cur, " de ", False)
    tot = doc.createInstance("com.sun.star.text.TextField.PageCount")
    tot.NumberingType = 4
    pie.insertTextContent(cur, tot, False)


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
                texto = parte[0]
                negrita = len(parte) > 1 and parte[1] == "B"
                c.CharWeight = 150.0 if negrita else 100.0
                t.insertString(c, texto, False)
                c.CharWeight = 100.0
        if not ultimo:
            t.insertControlCharacter(c, PARRAFO, False)

    # 1. Bloque de expediente y sumilla
    parrafo("Sumilla judicial", [("EXPEDIENTE N.°\u00a0: ", "B"), ("campo", "00000-2026-0-1801-JR-CI-01", "Número de expediente")])
    parrafo("Sumilla judicial", [("ESPECIALISTA\u00a0\u00a0: ", "B"), ("campo", "Apellidos y nombres del especialista", "Especialista legal")])
    parrafo("Sumilla judicial", [("CUADERNO\u00a0\u00a0\u00a0\u00a0\u00a0\u00a0: ", "B"), ("campo", "Principal", "Principal / Cautelar / Incidente")])
    parrafo("Sumilla judicial", [("ESCRITO N.°\u00a0\u00a0\u00a0: ", "B"), ("campo", "01", "Número correlativo del escrito")])
    parrafo("Sumilla negrita", [("SUMILLA: ", "B"), ("campo", "Demanda de desalojo / Apersonamiento / Absuelve traslado", "Síntesis del pedido")])

    # 2. Destinatario
    parrafo("Destinatario judicial", [
        ("SEÑOR JUEZ DEL ", "B"),
        ("campo", "PRIMER JUZGADO ESPECIALIZADO EN LO CIVIL DE LIMA", "Denominación completa del juzgado o sala"),
        (":", "B"),
    ])

    # 3. Identificación de la parte
    parrafo("Text body", [
        ("campo", "NOMBRES Y APELLIDOS DEL RECURRENTE", "Nombre completo o razón social"),
        (", identificado con DNI N.°\u00a0",),
        ("campo", "00000000", "Número de DNI o RUC"),
        (", con domicilio real en ",),
        ("campo", "Av. / Jr. …, distrito de …, provincia y departamento de Lima", "Domicilio real"),
        (", señalando domicilio procesal en ",),
        ("campo", "Casilla física o estudio jurídico", "Domicilio procesal dentro del radio urbano"),
        (" y ",),
        ("Casilla Electrónica SINOE N.°\u00a0", "B"),
        ("campo", "00000", "Casilla electrónica del Poder Judicial"),
        ("; a usted atentamente digo:",),
    ])

    # 4. Cuerpo estructurado
    parrafo("Heading 1", [("I. PETITORIO", "B")])
    parrafo("Text body", [
        ("Que, acudo a su Despacho con la finalidad de solicitar ",),
        ("campo", "indicar con precisión y claridad la pretensión o pedido procesal", "Objeto concreto del escrito"),
        (", en atención a los fundamentos de hecho y de derecho que paso a exponer.",),
    ])

    parrafo("Heading 1", [("II. FUNDAMENTOS DE HECHO", "B")])
    parrafo("Text body", [
        ("1. ", "B"),
        ("campo", "Exponer cronológicamente el primer hecho relevante con referencia documental.", "Primer fundamento fáctico"),
    ])
    parrafo("Text body", [
        ("2. ", "B"),
        ("campo", "Exponer el segundo hecho relevante.", "Segundo fundamento fáctico"),
    ])

    parrafo("Heading 1", [("III. FUNDAMENTOS DE DERECHO", "B")])
    parrafo("Text body", [
        ("Amparo el presente escrito en lo dispuesto por ",),
        ("campo", "el artículo … del Código Civil y los artículos 424 y 425 del Código Procesal Civil", "Base normativa y jurisprudencial aplicable"),
        (".",),
    ])

    parrafo("Heading 1", [("IV. MEDIOS PROBATORIOS", "B")])
    parrafo("Text body", [
        ("1. ", "B"),
        ("campo", "Documento o mérito probatorio ofrecido y finalidad que acredita.", "Medio probatorio 1"),
    ])

    parrafo("Heading 1", [("V. ANEXOS", "B")])
    parrafo("Anexo judicial", [("1-A ", "B"), ("campo", "Documento que se adjunta (copia legible).", "Descripción del anexo 1-A (borrar si no aplica)")])
    parrafo("Anexo judicial", [("1-B ", "B"), ("campo", "Documento sustentatorio principal.", "Descripción del anexo 1-B")])
    parrafo("Anexo judicial", [("1-C ", "B"), ("campo", "Arancel judicial por ofrecimiento de pruebas y cédulas de notificación.", "Tasas judiciales")])

    # 5. Por tanto y Otrosí
    parrafo("Heading 1", [("POR TANTO:", "B")])
    parrafo("Text body", [
        ("A usted, señor Juez, pido tener por presentado este escrito y proveer conforme a ley.",),
    ])

    parrafo("Heading 1", [("OTROSÍ DIGO:", "B")])
    parrafo("Text body", [
        ("campo", "Texto del otrosí que corresponda (p. ej., delegación de representación o precisión de domicilio procesal). Borrar este párrafo si no hay otrosí.", "Contenido del OTROSÍ DIGO"),
    ])

    # 6. Lugar, fecha y firma con colegiatura
    parrafo("Text body", [
        ("campo", "Lima, … de … de …", "Lugar y fecha de presentación"),
    ])
    parrafo("Firma judicial", [
        ("____________________________________\n",),
        ("campo", "Abogado patrocinante — CAL N.° 00000", "Nombre del abogado y número de colegiatura"),
        ("\n\n____________________________________\n",),
        ("campo", "Firma del recurrente — DNI N.° 00000000", "Nombre y DNI de la parte"),
    ], ultimo=True)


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
        print("plantilla Escrito judicial creada:", salida)
        if a.pdf:
            prueba = lo.abrir_oculto(ctx, url, lo.pv("AsTemplate", True))
            try:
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
                    uno.systemPathToFileUrl(os.path.abspath(a.pdf)),
                    (lo.pv("FilterName", "writer_pdf_Export"), lo.pv("Overwrite", True)),
                )
            finally:
                prueba.close(True)
            print("PDF de prueba:", a.pdf)


if __name__ == "__main__":
    main()
