# -*- coding: utf-8 -*-
# T5.1: comprobacion base de idioma (es-PE): ortografia, sinonimos, silabeo e idioma por defecto. Python de LO:
#   D:\LibreOffice\program\python.exe herramientas\idioma_base.py [--perfil clon] [--pipe loidioma]
# Imprime PASS/FAIL por comprobacion; codigo de salida = numero de FAIL. Solo lee.
import argparse, os, sys
import uno
from com.sun.star.lang import Locale

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lo  # noqa: E402

PE = Locale("es", "PE", "")
LANG_PE = 0x280A  # el corrector pide LANGID (trampa 17)
fallos = 0


def res(ok, ident, desc, detalle=""):
    global fallos
    fallos += 0 if ok else 1
    print("%-5s %-6s %s%s" % ("PASS" if ok else "FAIL", ident, desc, ("  -> %s" % detalle) if detalle else ""))


def con_idioma(fn, *args):
    """Llama primero con Locale y, si el servicio no lo acepta, con el LANGID."""
    try:
        return fn(args[0], PE, *args[1:])
    except Exception:
        return fn(args[0], LANG_PE, *args[1:])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", default="clon")
    ap.add_argument("--pipe", default="loidioma")
    a = ap.parse_args()
    with lo.Sesion(a.perfil, a.pipe) as ctx:
        lsm = lo.servicio(ctx, "com.sun.star.linguistic2.LinguServiceManager")
        sp = lsm.getSpellChecker()
        res(sp.isValid("sótano", LANG_PE, ()), "I01", "isValid('sótano') = True")
        res(not sp.isValid("sotano", LANG_PE, ()), "I02", "isValid('sotano') = False")
        alts = sp.spell("sotano", LANG_PE, ())
        lista = list(alts.getAlternatives()) if alts else []
        res("sótano" in lista, "I03", "spell('sotano') sugiere 'sótano'", ", ".join(lista[:5]))
        sig = lsm.getThesaurus().queryMeanings("casa", PE, ())
        res(len(sig) > 0, "I04", "Sinónimos de 'casa' no vacíos",
            "%d significados; p. ej. %s" % (len(sig), ", ".join(list(sig[0].querySynonyms())[:4])) if sig else "vacío")
        hy = lsm.getHyphenator()
        posibles = con_idioma(hy.createPossibleHyphens, "habitación", ())
        texto = posibles.getPossibleHyphens() if posibles else ""
        res(texto.count("=") >= 2, "I05", "Silabeo de 'habitación'", texto or "sin resultado")
        defecto = lo.leer(ctx, "/org.openoffice.Office.Linguistic/General", "DefaultLocale")
        doc = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            loc = doc.StyleFamilies.getByName("ParagraphStyles").getByName("Standard").CharLocale
            idioma_doc = "%s-%s" % (loc.Language, loc.Country)
        finally:
            doc.close(True)
        res(idioma_doc == "es-PE" or defecto == "es-PE", "I06", "Idioma por defecto de los documentos = Español (Perú)",
            "DefaultLocale=%r; documento nuevo=%s" % (defecto, idioma_doc))
    print("FAIL: %d" % fallos)
    return fallos


if __name__ == "__main__":
    sys.exit(main())
