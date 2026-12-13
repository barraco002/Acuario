# T4.9: pruebas de logica de la biblioteca Escritura v2 que verificar.py no cubre. Python de LibreOffice:
#   D:\LibreOffice\program\python.exe herramientas\probar_escritura.py --perfil file:///D:/temp/lo-pruebas/perfil-escritura
#       [--pipe loesc3] [--boveda D:\temp\lo-pruebas\boveda-escritura] [--datos D:\temp\lo-pruebas\datos-escritura]
# --boveda y --datos deben ser los mismos que se pasaron al instalador. Nunca la boveda real (R9).
# Deja dos PDF en D:\temp\lo-pruebas\docs-escritura para verificar_pdf.py --negro:
#   muestra (para imprimir).pdf (debe dar PASS) y muestra (control).pdf (con colores: debe dar FAIL).
# Codigo de salida = numero de FAIL.
import argparse, datetime, glob, os, re, shutil, sys
import uno

AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
import lo  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

DOCS = r"D:\temp\lo-pruebas\docs-escritura"
fallos = 0


def res(cond, ident, desc, detalle=""):
    global fallos
    fallos += 0 if cond else 1
    print("%-5s %-4s %s%s" % ("PASS" if cond else "FAIL", ident, desc, "" if cond else "  -> " + str(detalle)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", required=True)
    ap.add_argument("--pipe", default="loesc3")
    ap.add_argument("--boveda", default=r"D:\temp\lo-pruebas\boveda-escritura")
    ap.add_argument("--datos", default=r"D:\temp\lo-pruebas\datos-escritura")
    a = ap.parse_args()
    if os.path.normcase(os.path.abspath(a.boveda)).startswith(os.path.normcase(r"D:\OBsid")):
        raise SystemExit("R9: no se prueba contra la boveda real")
    os.makedirs(DOCS, exist_ok=True)
    m = lambda nombre, *args: lo.ejecutar_macro(ctx, nombre, args)  # noqa: E731

    with lo.Sesion(a.perfil, a.pipe) as ctx:
        # E01-E05 nombres
        casos = [("", "Sin título"), ("con", "con-"), ("Capítulo 1: el fin. ", "Capítulo 1- el fin"),
                 ("x" * 200, "x" * 150), ("a\tb", "a-b"), ('¿"Qué"? <no>|', "¿-Qué-- -no--")]
        malos = [(e, m("SanearNombre", e), s) for e, s in casos if m("SanearNombre", e) != s]
        res(not malos, "E01", "SanearNombre: vacio, nombres reservados, puntos finales, 150 max, tab, comillas", malos)
        res(m("SinExtension", r"D:\carpeta.x\nota") == r"D:\carpeta.x\nota", "E02",
            "SinExtension no corta en una carpeta con punto", m("SinExtension", r"D:\carpeta.x\nota"))
        res(m("NombreArchivo", r"D:\a b\c.d\nota final.md") == "nota final.md", "E03", "NombreArchivo",
            m("NombreArchivo", r"D:\a b\c.d\nota final.md"))
        ayuda = m("TextoAyuda")
        res("Ctrl+Alt+Shift+F" in ayuda and "Ctrl+G" in ayuda and "—" in ayuda, "E04", "TextoAyuda tiene los atajos",
            ayuda[:80])
        res(m("TemaOscuroActivo") is True, "E05", "TemaOscuroActivo() = True con Dark Castle", m("TemaOscuroActivo"))

        # E10-E11 registro de sprints (UTF-8, encabezado una sola vez, ; en el titulo)
        csv = os.path.join(a.datos, "registro-sprints.csv")
        if os.path.exists(csv):
            os.remove(csv)
        inicio = 46000.5  # una fecha de Basic (dias desde 1899-12-30) = 2025-12-09 12:00
        r1 = m("RegistrarSprint", a.datos, inicio, 25.0, 500, "Capítulo; uno")
        r2 = m("RegistrarSprint", a.datos, inicio, 10.0, -3, "Ñandú")
        texto = open(csv, encoding="utf-8").read() if os.path.exists(csv) else ""
        filas = texto.splitlines()
        esperado = ["fecha;hora_inicio;minutos;palabras;palabras_por_minuto;documento",
                    "2025-12-09;12:00;25.0;500;20;Capítulo, uno",
                    "2025-12-09;12:00;10.0;-3;0;Ñandú"]
        res(r1 == "" and r2 == "" and filas == esperado, "E10", "RegistrarSprint escribe UTF-8 con encabezado unico",
            "r1=%r r2=%r filas=%r" % (r1, r2, filas))
        crudo = open(csv, "rb").read() if os.path.exists(csv) else b""
        res(not crudo.startswith(b"\xef\xbb\xbf") and crudo.count(b"\r\n") == 3, "E11",
            "registro-sprints.csv sin BOM y con CRLF", repr(crudo[:20]))

        # E20-E21 respaldo de notas
        nota = os.path.join(a.boveda, "Nota de prueba.md")
        with open(nota, "w", encoding="utf-8") as f:
            f.write("# Prueba\n\nTexto con tildes: áéíóú ñ «»\n")
        carpeta = os.path.join(a.datos, "respaldos-notas")
        antes = set(glob.glob(os.path.join(carpeta, "*.md")))
        r = m("RespaldarNota", nota, carpeta)
        nuevos = sorted(set(glob.glob(os.path.join(carpeta, "*.md"))) - antes)
        ok_nombre = len(nuevos) == 1 and re.search(r"Nota de prueba-\d{8}-\d{6}\.md$", nuevos[0])
        res(r == "" and ok_nombre and open(nuevos[0], "rb").read() == open(nota, "rb").read(), "E20",
            "RespaldarNota copia la nota a respaldos-notas\\<nombre>-<marca>.md", "r=%r nuevos=%r" % (r, nuevos))
        doc = lo.abrir_oculto(ctx, nota, lo.pv("FilterName", "Markdown"))
        nuevo = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            res(m("VieneDeLaBoveda", doc) is True and m("VieneDeLaBoveda", nuevo) is False, "E21",
                "VieneDeLaBoveda: si para una nota de la boveda, no para un documento nuevo",
                (m("VieneDeLaBoveda", doc), m("VieneDeLaBoveda", nuevo)))
        finally:
            doc.close(True)
            nuevo.close(True)

        # E30-E31 PDF para imprimir: el original no cambia; deja los PDF para verificar_pdf.py
        muestra = os.path.join(DOCS, "muestra.odt")
        shutil.copyfile(os.path.join(PROYECTO, "Muestra Dark Castle.odt"), muestra)
        pdf = os.path.join(DOCS, "muestra (para imprimir).pdf")
        control = os.path.join(DOCS, "muestra (control).pdf")
        for p in (pdf, control):
            if os.path.exists(p):
                os.remove(p)
        doc = lo.abrir_oculto(ctx, muestra)
        try:
            doc.Text.getEnd().setString(" (cambio sin guardar)")
            url, modificado = doc.getURL(), doc.isModified()
            r = m("ExportarPDFImpresion", doc, pdf)
            res(r == "" and os.path.exists(pdf), "E30", "ExportarPDFImpresion crea el PDF", "r=%r" % (r,))
            h1 = doc.StyleFamilies.getByName("ParagraphStyles").getByName("Heading 1").CharColor
            res(doc.getURL() == url and doc.isModified() == modificado and h1 != -1, "E31",
                "El original no cambia: misma URL, sigue modificado y Heading 1 conserva su color",
                "url=%s modificado=%s h1=%r" % (doc.getURL() == url, doc.isModified(), h1))
            doc.storeToURL(uno.systemPathToFileUrl(control), (lo.pv("FilterName", "writer_pdf_Export"),
                                                              lo.pv("FilterData", uno.Any("[]com.sun.star.beans.PropertyValue",
                                                                    (lo.pv("ViewPDFAfterExport", False),)))))
        finally:
            doc.close(True)
        restos = glob.glob(os.path.join(os.environ.get("TEMP", ""), "lo-impresion-*.odt"))
        res(not restos, "E32", "No quedan copias temporales lo-impresion-*.odt en TEMP", restos[:3])

        # E40 cambio de tema por configuracion (lo visual se prueba en la GUI)
        m("CambiarTema", False)
        claro = (lo.leer(ctx, "/org.openoffice.Office.UI/ColorScheme", "CurrentColorScheme"),
                 lo.leer(ctx, "/org.openoffice.Office.Common/Appearance", "ApplicationAppearance"),
                 lo.leer(ctx, "/org.openoffice.Office.Common/Appearance", "UseOnlyWhiteDocBackground"),
                 lo.leer(ctx, "/org.openoffice.Office.Common/Misc", "SymbolStyle"))
        m("CambiarTema", True)
        oscuro = (lo.leer(ctx, "/org.openoffice.Office.UI/ColorScheme", "CurrentColorScheme"),
                  lo.leer(ctx, "/org.openoffice.Office.Common/Appearance", "ApplicationAppearance"),
                  lo.leer(ctx, "/org.openoffice.Office.Common/Appearance", "UseOnlyWhiteDocBackground"),
                  lo.leer(ctx, "/org.openoffice.Office.Common/Misc", "SymbolStyle"))
        res(claro == ("COLOR_SCHEME_LIBREOFFICE_LIGHT", 1, True, "colibre")
            and oscuro == ("Dark Castle", 2, False, "colibre_dark"), "E40",
            "CambiarTema(False) pone el tema claro y CambiarTema(True) vuelve a Dark Castle",
            "claro=%r oscuro=%r" % (claro, oscuro))

        # E50 instalador idempotente (correr esta prueba despues de instalar dos veces)
        cfg = lo.servicio(ctx, "com.sun.star.ui.ModuleUIConfigurationManagerSupplier").getUIConfigurationManager(
            "com.sun.star.text.TextDocument")
        barra = cfg.getSettings("private:resource/menubar/menubar", False)
        n = sum(1 for i in range(barra.getCount())
                if {p.Name: p.Value for p in barra.getByIndex(i)}.get("CommandURL") == "vnd.openoffice.org:CustomMenuEscritura")
        res(n == 1, "E50", "El menu Escritura aparece una sola vez", n)

    print("Resumen: %d FAIL" % fallos)
    return fallos


if __name__ == "__main__":
    sys.exit(main())
