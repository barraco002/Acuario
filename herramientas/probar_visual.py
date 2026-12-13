# T6.2: pone una GUI del clon en cada estado de la revision visual, sin teclado ni foco (trampa 20).
# La GUI se abre con --accept=pipe,name=lovisual sobre muestra-visual.odt; PowerShell captura con
# Save-LOScreenshot entre pasos. Todo ocurre en UNA ventana: cada aplicacion se carga en el mismo marco.
#   python probar_visual.py seleccion|cambios|marcas|navegador|calc|impress|draw|math|inicio|cerrar
import sys, time

sys.path.insert(0, __file__.rsplit("\\", 1)[0])
import uno  # noqa: E402
import lo  # noqa: E402
from com.sun.star.table import CellAddress  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ctx = lo.conectar("lovisual", 90)
import os  # noqa: E402
# trampa 23: que la pipe no la atienda otra instancia. revision_visual.ps1 -Perfil pone LO_PERFIL_VISUAL.
lo.comprobar_perfil(ctx, os.environ.get("LO_PERFIL_VISUAL", "file:///D:/temp/lo-pruebas/perfil-escritura"))
esc = lo.escritorio(ctx)
disp = lo.servicio(ctx, "com.sun.star.frame.DispatchHelper")


def marco():
    for c in esc.Components:
        try:
            return c.CurrentController.Frame, c
        except Exception:
            pass
    return esc.getFrames().getByIndex(0), None


def cargar(url):
    m, doc = marco()
    if doc is not None:
        try:
            doc.setModified(False)
        except Exception:
            pass
    return m.loadComponentFromURL(url, "_self", 0, ())


def orden(cmd, args=()):
    m, _ = marco()
    disp.executeDispatch(m, cmd, "", 0, tuple(args))


paso = sys.argv[1]
_, doc = marco()
if paso == "seleccion":
    vc = doc.CurrentController.ViewCursor
    pars = [p for p in doc.Text.createEnumeration()]
    vc.gotoRange(pars[1].Start, False)
    vc.gotoRange(pars[2].End, True)
    print("seleccionados los parrafos 2 y 3")
elif paso == "cambios":
    doc.CurrentController.ViewCursor.collapseToEnd()
    doc.RecordChanges = True
    pars = [p for p in doc.Text.createEnumeration()]
    pars[1].getEnd().setString(" Texto agregado con el control de cambios.")
    c = doc.Text.createTextCursorByRange(pars[2].Start)
    c.goRight(9, True)  # "La linea "
    c.setString("")
    nota = doc.createInstance("com.sun.star.text.textfield.Annotation")
    nota.Author = "Revisora"
    nota.Content = "Comentario de prueba: ¿se lee bien sobre negro?"
    doc.Text.insertTextContent(pars[0].getEnd(), nota, False)
    print("cambios registrados y comentario insertado")
elif paso == "marcas":
    orden(".uno:ControlCodes")
    print("marcas de formato activadas")
elif paso == "navegador":
    orden(".uno:ControlCodes")  # quita las marcas para ver el navegador limpio
    orden(".uno:SidebarDeck.NavigatorDeck")
    print("navegador en el panel lateral")
elif paso == "calc":
    hoja_doc = cargar("private:factory/scalc")
    hoja = hoja_doc.Sheets.getByIndex(0)
    hoja.getCellRangeByName("A1").setString("Texto")
    hoja.getCellRangeByName("B1").setValue(42)
    hoja.getCellRangeByName("C1").setFormula("=B1*2")
    hoja.getCellRangeByName("D1").setFormula("=1/0")
    hoja.getCellRangeByName("A3").setString("Celda con comentario")
    a = CellAddress(); a.Sheet, a.Column, a.Row = 0, 0, 2
    hoja.Annotations.insertNew(a, "Comentario de Calc")
    hoja.getCellRangeByName("A3").Annotation.IsVisible = True
    hoja_doc.CurrentController.select(hoja.getCellRangeByName("B1:C2"))
    print("Calc listo")
elif paso == "autores":
    # T6.3: un comentario por cada uno de 9 autores, para ver los 9 colores de autor sobre negro
    pars = [p for p in doc.Text.createEnumeration()]
    for i in range(9):
        nota = doc.createInstance("com.sun.star.text.textfield.Annotation")
        nota.Author = "Autor %d" % (i + 1)
        nota.Content = "Comentario del autor %d" % (i + 1)
        doc.Text.insertTextContent(pars[min(i, len(pars) - 1)].getEnd(), nota, False)
    print("9 comentarios de 9 autores")
elif paso == "impress":
    # La GUI se abre ya con Impress (cargar otra aplicacion en el mismo marco tumbo soffice: trampa 23)
    pres = doc
    pagina = pres.DrawPages.getByIndex(0)
    textos = []
    for i in range(pagina.Count):
        forma = pagina.getByIndex(i)
        if forma.supportsService("com.sun.star.drawing.Text"):
            forma.setString("Diapositiva de prueba" if not textos else "Texto del subtítulo")
            textos.append(i)
    fondo = None
    try:
        fondo = hex(pagina.Background.FillColor) if pagina.Background else "sin fondo propio (usa el maestro)"
    except Exception as e:
        fondo = "no se pudo leer (%s)" % e
    print("Impress listo; formas con texto:", len(textos), "| fondo:", fondo)
elif paso == "draw":
    dib = doc
    from com.sun.star.awt import Point, Size
    r = dib.createInstance("com.sun.star.drawing.RectangleShape")
    dib.DrawPages.getByIndex(0).add(r)
    p = Point(); p.X, p.Y = 3000, 3000
    s = Size(); s.Width, s.Height = 9000, 4000
    r.Position, r.Size = p, s
    r.setString("Rectángulo con texto")
    print("Draw listo")
elif paso == "math":
    f = doc
    f.Formula = "a^2 + b^2 = c^2 newline sum from {i=1} to n i = {n(n+1)} over 2"
    print("Math listo")
elif paso == "texto":
    # probar_teclado.ps1: lo que llego al documento, caracter por caracter
    s = doc.Text.getString()
    print("texto:", repr(s), "| codigos:", " ".join("U+%04X" % ord(c) for c in s))
elif paso == "barras":
    # probar_teclado.ps1: barras visibles (el modo concentracion las oculta)
    lm = doc.CurrentController.Frame.LayoutManager
    print("barras visibles:", sum(1 for e in lm.getElements() if "toolbar" in e.ResourceURL and lm.isElementVisible(e.ResourceURL)))
elif paso == "dialogo":
    # Bloquea hasta que el dialogo modal se cierre: revision_visual.ps1 lo captura y le manda WM_CLOSE (= Cancelar)
    orden(sys.argv[2])
    print("dialogo cerrado:", sys.argv[2])
elif paso == "inicio":
    cargar("private:factory/StartModule")
    print("Centro de inicio")
elif paso == "cerrar":
    # Cierra cada documento antes de terminar: terminar con una vista de Draw o Math abierta tumbo soffice (trampa 23)
    for c in list(esc.Components):
        try:
            c.setModified(False)
            c.close(True)
        except Exception:
            pass
    time.sleep(2)
    lo.terminar(ctx)
    print("cerrado por UNO")
