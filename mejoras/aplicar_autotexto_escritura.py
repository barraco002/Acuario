# -*- coding: utf-8 -*-
r"""Autotextos de escritura (finsep / notasesc / findoc) en el grupo mytexts, con registro para --quitar.

Los grupos de autotexto de LibreOffice son fijos (standard/mytexts/...): no hay API para crear un
grupo nuevo desde UNO, asi que las entradas viven en mytexts junto a las legales, con nombres
inconfundibles y poda por registro al revertir.

Python de LibreOffice:
  D:\LibreOffice\program\python.exe mejoras\aplicar_autotexto_escritura.py [--perfil clon|real] [--quitar]
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "herramientas"))
import lo  # noqa: E402
import uno  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)

ENTRADAS = [
    ("finsep", "Cerrar escena", "* * *", "Separador de escena"),
    ("notasesc", "Nota de escena", "Nota: ", "Nota de escena"),
    ("findoc", "Cierre del documento", "FIN", None),
]


def grupo_mytexts(ctx):
    atc = lo.servicio(ctx, "com.sun.star.text.AutoTextContainer")
    nombres = [n for n in atc.ElementNames if n.startswith("mytexts")]
    if not nombres:
        raise SystemExit("No hay grupo de autotexto «mytexts» en este perfil (¿perfil nuevo?): ábrelo una vez en Writer y vuelve a intentarlo.")
    return atc.getByName(nombres[0])


def _asegurar_estilo(doc, para, nombre, padre):
    if para.hasByName(nombre):
        return para.getByName(nombre)
    s = doc.createInstance("com.sun.star.style.ParagraphStyle")
    para.insertByName(nombre, s)
    s.ParentStyle = padre
    return s


def aplicar(ctx, registro, quitar=False):
    grupo = grupo_mytexts(ctx)
    previas = registro.get("entradas", [])
    if quitar:
        quitadas = []
        for a in previas:
            if grupo.hasByName(a):
                grupo.removeByName(a)
                quitadas.append(a)
        print("autotexto escritura: quitadas %s" % ", ".join(quitadas))
        registro["entradas"] = []
        return quitadas, []
    doc = lo.abrir_oculto(ctx, "private:factory/swriter")
    hechas, choques = [], []
    try:
        para = doc.StyleFamilies.getByName("ParagraphStyles")
        if not para.hasByName("Separador de escena"):
            sep = _asegurar_estilo(doc, para, "Separador de escena", "Standard")
            sep.ParaAdjust = 3  # CENTER
            sep.ParaFirstLineIndent = 0
            sep.ParaTopMargin = 400
            sep.ParaBottomMargin = 400
            sep.FollowStyle = "Text body"
        if not para.hasByName("Nota de escena"):
            nota = _asegurar_estilo(doc, para, "Nota de escena", "Text body")
            nota.CharColor = 0x9C9C9C
            nota.CharPosture = uno.Enum("com.sun.star.awt.FontSlant", "ITALIC")
            nota.ParaLeftMargin = 600
            nota.ParaBottomMargin = 200
            nota.FollowStyle = "Text body"
        t = doc.Text
        for abrev, titulo, texto, estilo in ENTRADAS:
            if grupo.hasByName(abrev):
                if abrev in previas:
                    grupo.removeByName(abrev)  # nuestra: se reemplaza por la version actual
                else:
                    choques.append(abrev)      # de otro origen: no se pisa
                    continue
            t.setString(texto)
            if estilo and para.hasByName(estilo):
                t.createEnumeration().nextElement().ParaStyleName = estilo
            if abrev == "findoc":
                curf = t.createTextCursor()
                curf.gotoStart(False)
                curf.gotoEnd(True)
                curf.CharWeight = 150.0
                curf.ParaAdjust = 3  # CENTER
            rango = t.createTextCursor()
            rango.gotoStart(False)
            rango.gotoEnd(True)
            grupo.insertNewByName(abrev, titulo, rango)
            hechas.append(abrev)
    finally:
        doc.close(True)
    registro["entradas"] = sorted(set(previas) | set(hechas))
    print("autotexto escritura: %s en %s%s" % (", ".join(hechas) or "(sin cambios)", grupo.getName(),
          "; NO se pisaron (ya existían): " + ", ".join(choques) if choques else ""))
    return hechas, choques


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", default="clon")
    ap.add_argument("--pipe", default="loautoesc")
    ap.add_argument("--registro", help="JSON con lo agregado (por defecto datos\\aplicado-autotexto-escritura-<perfil>.json)")
    ap.add_argument("--quitar", action="store_true")
    a = ap.parse_args()
    if a.perfil == "real" and lo.soffice_abierto():
        raise SystemExit("LibreOffice está abierto: pide al usuario que lo cierre (R1).")
    ruta_reg = a.registro or os.path.join(PROYECTO, "datos", "aplicado-autotexto-escritura-%s.json"
                                          % (a.perfil if a.perfil in ("clon", "real") else "otro"))
    os.makedirs(os.path.dirname(ruta_reg), exist_ok=True)
    registro = json.load(open(ruta_reg, encoding="utf-8")) if os.path.exists(ruta_reg) else {}
    with lo.Sesion(a.perfil, a.pipe) as ctx:
        aplicar(ctx, registro, quitar=a.quitar)
        with open(ruta_reg, "w", encoding="utf-8") as f:
            json.dump(registro, f, ensure_ascii=False, indent=1)
    print("registro:", ruta_reg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
