# Sonda v36: ¿dónde se pierde la referencia a nota al pie [^1] en el puente Obsidian?
# Importa una nota mínima en el CLON y lista las porciones con enlace; luego exporta con el filtro crudo.
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lo, uno

TMP = r"D:\temp\lo-pruebas\avanzadas-tmp"
nota = os.path.join(TMP, "sonda_ref.md")
with open(nota, "w", encoding="utf-8", newline="\n") as f:
    f.write("Texto con nota[^1] y otra[^b].\n\n[^1]: Uno.\n\n[^b]: Dos.\n")
# Variantes crudas (sin preprocesar) para ver qué forma de enlace sobrevive al importador Markdown de LO
crudo_in = os.path.join(TMP, "sonda_ref_variantes.md")
with open(crudo_in, "w", encoding="utf-8", newline="\n") as f:
    f.write("A [\\^1](https://obsidian.local/fr/MQ) B\n\n"
            "C [ref:1](https://obsidian.local/fr/MQ) D\n\n"
            "E [^1](<https://obsidian.local/fr/MQ>) F\n\n"
            "G [ ˆ1](https://obsidian.local/fr/MQ) H\n")


def py_user(ctx, fn, *args):
    prov = lo.servicio(ctx, "com.sun.star.script.provider.MasterScriptProviderFactory").createScriptProvider("")
    uri = "vnd.sun.star.script:motor_escritura.py$%s?language=Python&location=user" % fn
    return prov.getScript(uri).invoke(tuple(args), (), ())[0]


with lo.Sesion("clon", "sondaref") as ctx:
    doc = py_user(ctx, "abrir_markdown_obsidian", nota, True, TMP)
    try:
        en = doc.Text.createEnumeration()
        while en.hasMoreElements():
            p = en.nextElement()
            pe = p.createEnumeration()
            while pe.hasMoreElements():
                por = pe.nextElement()
                url = getattr(por, "HyperLinkURL", "")
                print("%-60r url=%r esc=%r" % (por.getString(), url, getattr(por, "CharEscapement", None)))
            print("--")
        crudo = os.path.join(TMP, "sonda_ref_crudo.md")
        doc.storeToURL(uno.systemPathToFileUrl(crudo), (lo.pv("FilterName", "Markdown"),))
        print("EXPORT CRUDO:\n" + open(crudo, encoding="utf-8").read())
    finally:
        doc.close(True)
    print("===== VARIANTES =====")
    dv = lo.abrir_oculto(ctx, uno.systemPathToFileUrl(crudo_in), lo.pv("FilterName", "Markdown"))
    try:
        en = dv.Text.createEnumeration()
        while en.hasMoreElements():
            p = en.nextElement()
            pe = p.createEnumeration()
            while pe.hasMoreElements():
                por = pe.nextElement()
                print("%-30r url=%r" % (por.getString(), getattr(por, "HyperLinkURL", "")))
            print("--")
        crudo2 = os.path.join(TMP, "sonda_ref_variantes_out.md")
        dv.storeToURL(uno.systemPathToFileUrl(crudo2), (lo.pv("FilterName", "Markdown"),))
        print("EXPORT VARIANTES:\n" + open(crudo2, encoding="utf-8").read())
    finally:
        dv.close(True)
