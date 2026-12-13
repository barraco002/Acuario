# -*- coding: utf-8 -*-
# Crea un .odt de muestra desde una plantilla. Python de LibreOffice:
#   D:\LibreOffice\program\python.exe herramientas\crear_muestra.py <plantilla.ott> <salida.odt>
#                                     [--perfil clon] [--pipe P] [--reusar]
# Arranca su propio soffice sin ventana (lo.Sesion); con --reusar usa uno abierto en --pipe.
# Si la plantilla tiene el estilo "Separador de escena" (T3.2), agrega al final una escena separada con * * *.
import argparse, os, sys
import uno

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lo  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plantilla")
    ap.add_argument("salida")
    ap.add_argument("--perfil", default="clon")
    ap.add_argument("--pipe", default="lomuestra")
    ap.add_argument("--reusar", action="store_true")
    a = ap.parse_args()
    with lo.Sesion(a.perfil, a.pipe, reusar=a.reusar) as ctx:
        doc = lo.abrir_oculto(ctx, os.path.abspath(a.plantilla), lo.pv("AsTemplate", True))
        t = doc.Text
        c = t.createTextCursor()

        def par(estilo, texto, partes=None):
            c.ParaStyleName = estilo
            if partes:
                for s, cs in partes:
                    c.CharStyleName = cs or "Standard"
                    t.insertString(c, s, False)
                c.CharStyleName = "Standard"
            else:
                t.insertString(c, texto, False)
            t.insertControlCharacter(c, 0, False)

        par("Heading 1", "Biblia")
        par("Text body", "Belenger se refugia en casa de su primo, solo para encontrar con horror en el sotano varios cadaveres con signos de tortura. Apenas es el amanecer y Belenger debe esperar hasta la noche para recuperar el cadaver.")
        par("Text body", "La linea de la que habla sobre Haerin es especialmente perturbadora y debe ser dejada a asuncion del lector.")
        par("Heading 2", "Penas de corazón")
        par("Heading 2", "Heartaches")
        par("Text body", None, [("Penas de corazón", "Strong Emphasis"), (" — ", None), ("Heartaches", "Emphasis")])
        par("Text body", None, [("Heartaches, heartaches", "Emphasis")])
        par("Text body", "Penas de corazón, penas de corazón")
        if doc.StyleFamilies.getByName("ParagraphStyles").hasByName("Separador de escena"):
            par("Separador de escena", "* * *")
            par("Text body", "Esa noche, nadie volvió a hablar del sótano.")
        doc.storeToURL(uno.systemPathToFileUrl(os.path.abspath(a.salida)),
                       (lo.pv("FilterName", "writer8"), lo.pv("Overwrite", True)))
        doc.close(True)
    print("ok")


if __name__ == "__main__":
    main()
