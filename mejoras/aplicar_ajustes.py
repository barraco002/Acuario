# T1.1: ajustes de calidad de vida (Fase 1 del plan). Python de LibreOffice:
#   D:\LibreOffice\program\python.exe mejoras\aplicar_ajustes.py --perfil clon|real [--gate datos\gate.json]
#   D:\LibreOffice\program\python.exe mejoras\aplicar_ajustes.py --perfil real --revertir
# Idempotente. Arranca su propio soffice sin ventana con el perfil indicado y lo cierra.
# Con --perfil real se niega a correr si LibreOffice esta abierto (R1, R4).
# G1 (autoguardado del propio archivo) y G2 (comillas « ») solo se aplican si datos\gate.json dice que si.
# --revertir deja cada propiedad en su valor por defecto del esquema (los que da herramientas\esquema.py).
import argparse, json, os, sys
import uno

AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
sys.path.insert(0, os.path.join(PROYECTO, "herramientas"))
import lo  # noqa: E402

# (ruta, propiedad, valor, pregunta del Gate o None, valor por defecto del esquema)
AJUSTES = [
    ("/org.openoffice.Office.Recovery/AutoSave", "Enabled", True, None, True),
    ("/org.openoffice.Office.Recovery/AutoSave", "TimeIntervall", 2, None, 10),
    ("/org.openoffice.Office.Recovery/AutoSave", "UserAutoSaveEnabled", True, "G1", False),
    ("/org.openoffice.Office.Common/Save/Document", "CreateBackup", True, None, True),
    ("/org.openoffice.Office.Common/Save/Document", "WarnAlienFormat", False, None, True),
    ("/org.openoffice.Office.Common/Undo", "Steps", 500, None, 100),
    ("/org.openoffice.Office.Common/History", "PickListSize", 50, None, 25),
    ("/org.openoffice.Office.Common/Misc", "ShowTipOfTheDay", False, None, True),
    ("/org.openoffice.Office.Common/Misc", "ShowDonation", False, None, True),
    ("/org.openoffice.Office.Common/Misc", "MacroRecorderMode", True, None, False),
    ("/org.openoffice.Office.Common/Filter/PDF/Export", "ViewPDFAfterExport", True, None, False),
    ("/org.openoffice.Office.Writer/Content/Display", "TextBoundaries", False, None, True),
    ("/org.openoffice.Office.Writer/Content/Display", "ShowOutlineContentVisibilityButton", True, None, False),
    ("/org.openoffice.Office.Writer/Layout/Window", "SmoothScroll", True, None, False),
    # Ronda QoL visual: reglas ocultas al abrir (Ctrl+Shift+R las vuelve a mostrar en la sesion)
    ("/org.openoffice.Office.Writer/Layout/Window", "ShowRulers", False, None, True),
    ("/org.openoffice.Office.Writer/Layout/Window", "HorizontalRuler", False, None, True),
    ("/org.openoffice.Office.Writer/Layout/Window", "VerticalRuler", False, None, False),
    # Tesis UNFV: exportar el resaltado de Writer a Word (.docx) como resaltador w:highlight y no como sombreado w:shd
    ("/org.openoffice.Office.Common/Filter/Microsoft/Export", "CharBackgroundToHighlighting", True, None, False),
    ("/org.openoffice.Office.Common/AutoCorrect", "ReplaceDoubleQuote", True, "G2", True),
    # De fabrica estas dos valen vacio (None = comillas del idioma), no 0: visto al revertir el 2026-12-05.
    ("/org.openoffice.Office.Common/AutoCorrect", "DoubleQuoteAtStart", 171, "G2", None),
    ("/org.openoffice.Office.Common/AutoCorrect", "DoubleQuoteAtEnd", 187, "G2", None),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", default="clon")
    ap.add_argument("--pipe", default="loajustes")
    ap.add_argument("--gate", default=os.path.join(PROYECTO, "datos", "gate.json"))
    ap.add_argument("--revertir", action="store_true")
    a = ap.parse_args()
    gate = {}
    if os.path.exists(a.gate):
        with open(a.gate, encoding="utf-8-sig") as f:
            gate = json.load(f)

    with lo.Sesion(a.perfil, a.pipe) as ctx:
        nodos = {}
        for ruta, prop, valor, preg, defecto in AJUSTES:
            if a.revertir:
                objetivo = defecto
            elif preg and preg not in gate:
                print("PENDIENTE %-36s (falta la respuesta %s)" % (prop, preg))
                continue
            elif preg and not gate[preg]:
                objetivo = defecto   # el usuario dijo que no: valor de fabrica
            else:
                objetivo = valor
            nodo = nodos.get(ruta) or nodos.setdefault(ruta, lo.config(ctx, ruta, escribir=True))
            actual = nodo.getByName(prop)
            if actual == objetivo:
                print("IGUAL     %-36s = %r" % (prop, objetivo))
                continue
            nodo.replaceByName(prop, objetivo)
            print("CAMBIO    %-36s %r -> %r" % (prop, actual, objetivo))
        for nodo in nodos.values():
            nodo.commitChanges()
    print("Listo (%s)." % ("valores de fabrica" if a.revertir else "ajustes aplicados"))


if __name__ == "__main__":
    main()
