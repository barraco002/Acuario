# T4.9 (interfaz): pasos sueltos sobre una GUI del clon abierta con --accept=pipe,name=loescgui.
# Sin teclado ni foco (trampa 20): llama a las macros por UNO y PowerShell captura con ventana.ps1 entre pasos.
#   python probar_escritura_gui.py estado|concentrar|ciclo|tema-claro|tema-oscuro|raya|cerrar
# F3.4 E-04 huerfano (dos lanzamientos): huerfano-cerrar|huerfano-recuperar
import sys, time

sys.path.insert(0, __file__.rsplit("\\", 1)[0])
import lo  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ctx = lo.conectar("loescgui", 90)
doc = None
for c in lo.escritorio(ctx).Components:
    if "muestra-gui" in (c.getURL() or ""):
        doc = c
if doc is None:
    raise SystemExit("no encontre muestra-gui.odt")


def visibles():
    lm = doc.CurrentController.Frame.LayoutManager
    return sorted(e.ResourceURL.split("/")[-1] for e in lm.getElements() if lm.isElementVisible(e.ResourceURL))


def estado_vals():
    """Valores comparables del estado actual (los mismos que imprime estado())."""
    vs = doc.CurrentController.ViewSettings
    lm = doc.CurrentController.Frame.LayoutManager
    def _vis(u):
        try:
            return lm.isElementVisible(u)
        except Exception:
            return None
    return {
        "menu": _vis("private:resource/menubar/menubar"),
        "standardbar": _vis("private:resource/toolbar/standardbar"),
        "statusbar": _vis("private:resource/statusbar/statusbar"),
        "reglas": vs.ShowRulers,
        "scroll": vs.ShowHoriScrollBar,
        "hidews": vs.HideWhitespace,
        "spell": lo.leer(ctx, "/org.openoffice.Office.Linguistic/SpellChecking", "IsSpellAuto"),
    }


def estado():
    v = estado_vals()
    print("visibles:", ", ".join(visibles()) or "(ninguno)",
          "| menu:", v["menu"],
          "| standardbar:", v["standardbar"],
          "| statusbar:", v["statusbar"],
          "| reglas:", v["reglas"],
          "| barra horizontal:", v["scroll"],
          "| HideWhitespace:", v["hidews"],
          "| spell (IsSpellAuto):", v["spell"],
          "| snapshot activa:", lo.ejecutar_macro(ctx, "ValorEstadoConc", ("activa",)))


def valor(clave):
    return lo.ejecutar_macro(ctx, "ValorEstadoConc", (clave,))


def snapshot():
    return {k: valor(k) for k in ("version", "activa", "statusbar", "sidebar", "rulers", "spell", "scroll", "hidews")}


paso = sys.argv[1]
if paso == "estado":
    estado()
elif paso == "concentrar":
    print("ConcentracionEn ->", lo.ejecutar_macro(ctx, "ConcentracionEn", (doc,)))
    time.sleep(1)
    estado()
elif paso == "ciclo":
    # E-04 visible: entrar y salir de concentracion imprimiendo el estado completo en cada paso.
    print("-- antes --")
    estado()
    print("entrar ->", lo.ejecutar_macro(ctx, "ConcentracionEn", (doc,)))
    time.sleep(1)
    print("-- en concentracion --")
    estado()
    print("salir ->", lo.ejecutar_macro(ctx, "ConcentracionEn", (doc,)))
    time.sleep(1)
    print("-- modo normal --")
    estado()
elif paso in ("tema-claro", "tema-oscuro"):
    lo.ejecutar_macro(ctx, "CambiarTema", (paso == "tema-oscuro",))
    time.sleep(2)
    print("tema:", lo.leer(ctx, "/org.openoffice.Office.UI/ColorScheme", "CurrentColorScheme"))
elif paso == "raya":
    vc = doc.CurrentController.ViewCursor
    vc.gotoEnd(False)
    antes = doc.Text.String.count("—")
    lo.ejecutar_macro(ctx, "InsertarRayaEn", (doc,))
    print("rayas antes:", antes, "despues:", doc.Text.String.count("—"))
elif paso == "huerfano-cerrar":
    # Fase 1 E-04: baseline -> entrar en concentracion -> cerrar el documento y terminar por UNO
    # SIN pasar por la salida de concentracion: el snapshot queda huerfano en disco.
    # Requiere un lanzamiento nuevo y despues huerfano-recuperar en ese lanzamiento.
    print("-- baseline --")
    estado()
    print("snapshot previo:", snapshot())
    r_entrar = lo.ejecutar_macro(ctx, "ConcentracionEn", (doc,))
    print("entrar ->", r_entrar)
    assert r_entrar is True, "la primera entrada desde baseline debe activar la concentracion"
    time.sleep(1)
    print("-- en concentracion --")
    estado()
    snap = snapshot()
    print("snapshot en disco:", snap)
    assert snap["version"] == 2, "snapshot v2 exigido; leido: %r" % (snap["version"],)
    assert snap["activa"] == 1, "sin snapshot activo no hay huerfano que probar"
    doc.setModified(False)
    doc.close(True)   # cierra el documento, NO sale de concentracion (eso dejaria el snapshot huerfano)
    lo.terminar(ctx)
    print("cerrado por UNO sin salir de concentracion; snapshot huerfano conservado en disco")
elif paso == "huerfano-recuperar":
    # Fase 2 E-04 (lanzamiento nuevo): foto del snapshot ANTES de pulsar; la primera pulsacion
    # debe recuperar SIN entrar (devuelve False), restaurar barras/vista/spell == snapshot y
    # borrar el snapshot solo si la restauracion se verifica; despues, ciclo limpio entra/sale.
    snap = snapshot()
    print("snapshot huerfano al reabrir:", snap)
    assert snap["version"] == 2, "snapshot huerfano v2 exigido; leido: %r" % (snap["version"],)
    assert snap["activa"] == 1, "no hay snapshot huerfano: ejecuta antes huerfano-cerrar"
    fallos = []

    def check(cond, msg):
        print(("CHECK OK: " if cond else "CHECK FAIL: ") + msg)
        if not cond:
            fallos.append(msg)
        return cond

    print("-- equipo recien abierto --")
    estado()
    r1 = lo.ejecutar_macro(ctx, "ConcentracionEn", (doc,))
    print("primera pulsacion ->", r1)
    assert r1 is False, "la primera pulsacion debe recuperar el huerfano SIN entrar (devuelve False)"
    time.sleep(1)
    print("-- tras recuperar (no debe haber entrado) --")
    estado()
    snap_post = snapshot()
    print("snapshot tras recuperar:", snap_post)
    assert snap_post["activa"] == -1, "snapshot solo se borra tras restauracion verificada; activa leida: %r" % (snap_post["activa"],)
    rec = estado_vals()
    print("recuperado (valores):", rec, "| standardbar LM explicito:", rec["standardbar"])
    check(rec["menu"] is True, "menubar visible por LM tras recuperar")
    check(rec["statusbar"] is True, "statusbar visible por LM tras recuperar")
    # Deuda F3.1: standardbar por LM debe ser True; si no, FAIL honesto con el valor registrado
    # (la restauracion interna acepta StdBarConfigVisible como alternativa: que el snapshot se
    # borre NO prueba standardbar LM visible, por eso se exige aqui por separado).
    check(rec["standardbar"] is True,
          "standardbar visible por LM tras recuperar (valor explicito: %r; False = FAIL deuda F3.1)" % (rec["standardbar"],))
    check(bool(rec["reglas"]) == (snap["rulers"] != 0), "reglas == snapshot (%r vs %r)" % (rec["reglas"], snap["rulers"]))
    check(bool(rec["scroll"]) == (snap["scroll"] != 0), "scroll == snapshot (%r vs %r)" % (rec["scroll"], snap["scroll"]))
    check(bool(rec["hidews"]) == (snap["hidews"] != 0), "HideWhitespace == snapshot (%r vs %r)" % (rec["hidews"], snap["hidews"]))
    check(bool(rec["spell"]) == (snap["spell"] != 0), "spell (config) == snapshot (%r vs %r)" % (rec["spell"], snap["spell"]))
    print("-- ciclo limpio: entrar --")
    r2 = lo.ejecutar_macro(ctx, "ConcentracionEn", (doc,))
    print("segunda pulsacion ->", r2)
    assert r2 is True, "la segunda pulsacion (ciclo limpio) debe ENTRAR en concentracion"
    time.sleep(1)
    estado()
    print("-- ciclo limpio: salir --")
    r3 = lo.ejecutar_macro(ctx, "ConcentracionEn", (doc,))
    print("tercera pulsacion ->", r3)
    assert r3 is False, "la tercera pulsacion (ciclo limpio) debe SALIR de concentracion"
    time.sleep(1)
    estado()
    fin = estado_vals()
    print("ciclo limpio, estado final:", fin, "| standardbar LM explicito:", fin["standardbar"])
    check(fin["menu"] is True, "menubar visible por LM tras el ciclo limpio")
    check(fin["statusbar"] is True, "statusbar visible por LM tras el ciclo limpio")
    check(fin["standardbar"] is True,
          "standardbar visible por LM tras el ciclo limpio (valor explicito: %r)" % (fin["standardbar"],))
    check(bool(fin["reglas"]) == bool(rec["reglas"]), "reglas tras ciclo == recuperado (%r vs %r)" % (fin["reglas"], rec["reglas"]))
    check(bool(fin["scroll"]) == bool(rec["scroll"]), "scroll tras ciclo == recuperado (%r vs %r)" % (fin["scroll"], rec["scroll"]))
    check(bool(fin["hidews"]) == bool(rec["hidews"]), "HideWhitespace tras ciclo == recuperado (%r vs %r)" % (fin["hidews"], rec["hidews"]))
    check(bool(fin["spell"]) == bool(rec["spell"]), "spell tras ciclo == recuperado (%r vs %r)" % (fin["spell"], rec["spell"]))
    assert lo.ejecutar_macro(ctx, "ValorEstadoConc", ("activa",)) == -1, "sin snapshot activo tras salir del ciclo limpio"
    assert not fallos, "E-04 FAIL: " + "; ".join(fallos)
    print("E-04 huerfano PASS (recuperacion + ciclo limpio, snapshot borrado solo tras verificar)")
elif paso == "cerrar":
    doc.setModified(False)
    doc.close(True)
    lo.terminar(ctx)
    print("cerrado por UNO")
