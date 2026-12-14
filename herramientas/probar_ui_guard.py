# -*- coding: utf-8 -*-
"""A37 (simulacro de actualizacion -> reparar-ui) y A38 (guarda con Writer abierto).
Se corre con el Python de LibreOffice ANTES de abrir ninguna sesion salvo la de A38:
  D:\\LibreOffice\\program\\python.exe herramientas\\probar_ui_guard.py
"""
import copy
import hashlib
import os
import shutil
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(PROYECTO, "mejoras"))
import lo  # noqa: E402
import ui_guard  # noqa: E402
import xml.etree.ElementTree as ET  # noqa: E402

fallos = 0


def res(ok, tid, desc, detalle=""):
    global fallos
    if not ok:
        fallos += 1
    print("%s  %s  %s  -> %s" % ("PASS" if ok else "FAIL", tid, desc, detalle), flush=True)


PYTHON_UI = r"D:\LibreOffice\program\python.exe" if os.path.exists(r"D:\LibreOffice\program\python.exe") else sys.executable


def correr_ui(*args):
    p = subprocess.run([PYTHON_UI, os.path.join(PROYECTO, "mejoras", "ui_guard.py")] + list(args),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout + p.stderr)


def huella(ruta):
    # Con soffice abierto, LO bloquea el XCU en rafagas al volcar su configuracion;
    # reintentar la lectura unos segundos (solo lectura: no cambia lo que se compara).
    ultimo = None
    for _ in range(20):
        try:
            with open(ruta, "rb") as f:
                return hashlib.sha256(f.read()).hexdigest()
        except PermissionError as e:
            ultimo = e
            time.sleep(0.5)
    raise ultimo


def probar_generador_standardbar():
    """F2.2c: el XML del generador del manifiesto queda fijado por su hash (era, byte a byte,
    el mismo que producia el generador duplicado retirado en F2.2: 1218 bytes, sha256 261d1847...)."""
    xml = ui_guard.generar_standardbar_xml(ui_guard.cargar_manifest())
    h = hashlib.sha256(xml.encode("utf-8")).hexdigest()
    res(h == "261d1847550d83320b7bf96a8c16c740d3abccc0b6c3e36d5897b1213bf6511e" and len(xml.encode("utf-8")) == 1218,
        "F2.2c", "generar_standardbar_xml(manifiesto) da los 1218 bytes historicos (equivalencia con el generador retirado)",
        "sha256=%s len=%d" % (h, len(xml.encode("utf-8"))))


def probar_estados_ventana():
    """F2.2b: los fallos de estados de ventana se reunen con nombre y se elevan (fakes, sin GUI)."""
    try:
        import instalar_escritura as ie
    except Exception as e:
        res(False, "F2.2b", "importar instalar_escritura para la prueba unitaria", "%s" % e)
        return

    class NodoFalso:
        def __init__(self, fallar_en=()):
            self.escritas = {}
            self.fallar_en = set(fallar_en)

        def setPropertyValue(self, prop, valor):
            if prop in self.fallar_en:
                raise RuntimeError("fallo simulado en " + prop)
            self.escritas[prop] = valor

    class EstadosFalso:
        def __init__(self, nodos=None, fallar_has=(), fallar_insert=(), fallar_commit=False, fallar_get=()):
            self.nodos = dict(nodos or {})
            self.fallar_has = set(fallar_has)
            self.fallar_insert = set(fallar_insert)
            self.fallar_commit = fallar_commit
            self.fallar_get = set(fallar_get)
            self.commit_hechos = 0

        def hasByName(self, url):
            if url in self.fallar_has:
                raise RuntimeError("hasByName simulado " + url)
            return url in self.nodos

        def createInstance(self):
            return NodoFalso()

        def insertByName(self, url, nodo):
            if url in self.fallar_insert:
                raise RuntimeError("insert simulado " + url)
            self.nodos[url] = nodo

        def getByName(self, url):
            if url in self.fallar_get:
                raise RuntimeError("getByName simulado " + url)
            return self.nodos[url]

        def commitChanges(self):
            self.commit_hechos += 1
            if self.fallar_commit:
                raise RuntimeError("commit simulado")

    deseados = (("u/uno", (("Visible", True), ("Docked", True))),
                ("u/dos", (("Visible", False),),))
    aplicar = getattr(ie, "_aplicar_estados", None)
    exigir = getattr(ie, "exigir_estados_aplicados", None)
    if aplicar is None or exigir is None:
        res(False, "F2.2b", "instalar_escritura expone _aplicar_estados/exigir_estados_aplicados",
            "faltan los helpers que reunen y elevan fallos (F2.2)")
        return

    est = EstadosFalso()
    n, fallos = aplicar(est, deseados, crear_si_falta=True)
    res(n == 3 and not fallos and est.commit_hechos == 1,
        "F2.2b", "sin fallos: crea nodos, escribe las 3 propiedades y confirma una vez",
        "n=%r fallos=%r commits=%r" % (n, fallos, est.commit_hechos))

    est2 = EstadosFalso({"u/uno": NodoFalso(fallar_en=("Docked",)), "u/dos": NodoFalso()})
    n2, fallos2 = aplicar(est2, deseados, crear_si_falta=True)
    bien2 = (n2 == 2 and len(fallos2) == 1 and "u/uno.Docked" in fallos2[0]
             and est2.nodos["u/dos"].escritas.get("Visible") is False)
    try:
        exigir(fallos2, "instalar")
        eleva = False
    except SystemExit as e:
        eleva = "u/uno.Docked" in str(e)
    res(bien2 and eleva,
        "F2.2b", "un setPropertyValue fallido se reune con nombre, no detiene lo demas y exigir eleva SystemExit",
        "n=%r fallos=%r eleva=%r" % (n2, fallos2, eleva))

    est3 = EstadosFalso({"u/dos": NodoFalso()}, fallar_has=("u/uno",), fallar_commit=True)
    n3, fallos3 = aplicar(est3, deseados, crear_si_falta=True)
    res(n3 == 1 and len(fallos3) == 2 and any("hasByName" in f for f in fallos3)
        and any("commitChanges" in f for f in fallos3),
        "F2.2b", "fallos de hasByName y de commitChanges tambien se reunen con nombre",
        "n=%r fallos=%r" % (n3, fallos3))

    est4 = EstadosFalso({}, fallar_insert=("u/dos",))
    n4, fallos4 = aplicar(est4, deseados, crear_si_falta=True)
    res(n4 == 2 and len(fallos4) == 1 and "u/dos" in fallos4[0] and "insertByName" in fallos4[0],
        "F2.2b", "un insertByName fallido se reune con nombre y lo demas se escribe",
        "n=%r fallos=%r" % (n4, fallos4))

    est5 = EstadosFalso({"u/uno": NodoFalso()})
    n5, fallos5 = aplicar(est5, deseados, crear_si_falta=False)
    res(n5 == 2 and not fallos5,
        "F2.2b", "restaurar fabrica (crear_si_falta=False): nodo ausente se salta sin fallo (rige el valor de fabrica)",
        "n=%r fallos=%r" % (n5, fallos5))

    # DEUDA A3: fake getByName que lanza (rama sin cubrir en F2.2b original).
    est6 = EstadosFalso({"u/uno": NodoFalso(), "u/dos": NodoFalso()}, fallar_get=("u/uno",))
    n6, fallos6 = aplicar(est6, deseados, crear_si_falta=True)
    res(n6 == 1 and len(fallos6) == 1 and "u/uno" in fallos6[0] and "getByName" in fallos6[0]
        and est6.commit_hechos == 1 and est6.nodos["u/dos"].escritas.get("Visible") is False,
        "F2.2b-get", "getByName fallido se reune con nombre, no detiene lo demas y el commit se intenta",
        "n=%r fallos=%r commits=%r" % (n6, fallos6, est6.commit_hechos))

    # DEUDA A1: cfg.store() debe persistir el exito parcial ANTES de que exigir eleve.
    store_y_exigir = getattr(ie, "_store_y_exigir", None)
    if store_y_exigir is None:
        res(False, "F2.2b-store",
            "instalar_escritura expone _store_y_exigir (store antes de exigir)",
            "falta el helper DEUDA-A1")
    else:
        class CfgFalso:
            def __init__(self):
                self.stores = 0

            def store(self):
                self.stores += 1

        cfg_f = CfgFalso()
        eleva_f = False
        try:
            store_y_exigir(cfg_f, ["u/uno.Docked: fallo simulado"], "instalar barra podada")
        except SystemExit as e:
            eleva_f = "u/uno.Docked" in str(e)
        cfg_ok = CfgFalso()
        try:
            store_y_exigir(cfg_ok, [], "instalar barra podada")
            eleva_ok = False
        except SystemExit:
            eleva_ok = True
        res(cfg_f.stores == 1 and eleva_f and cfg_ok.stores == 1 and not eleva_ok,
            "F2.2b-store", "store() persiste lo parcial antes de exigir: eleva con fallos tras almacenar; sin fallos almacena y no eleva",
            "stores_fallo=%r eleva=%r stores_ok=%r eleva_ok=%r" % (cfg_f.stores, eleva_f, cfg_ok.stores, eleva_ok))

        # DEUDA A1 (restaurar): la restauracion de fabrica tambien persiste via cfg aunque eleve.
        restaurar = getattr(ie, "restaurar_estados_ventana", None)
        orig_config = ie.lo.config
        cfg_r = CfgFalso()
        eleva_r = False
        try:
            ie.lo.config = lambda ctx_, ruta, escribir=False: EstadosFalso(
                {"private:resource/toolbar/standardbar": NodoFalso(fallar_en=("Visible",))},
                fallar_commit=False)
            try:
                restaurar(None, cfg_r)
            except TypeError:
                # firma antigua sin cfg: se anota como ausente (RED hasta el fix)
                restaurar(None)
        except SystemExit as e:
            eleva_r = "standardbar" in str(e)
        finally:
            ie.lo.config = orig_config
        res(cfg_r.stores == 1 and eleva_r,
            "F2.2b-store-rest", "restaurar_estados_ventana(ctx, cfg): cfg.store() en finally aunque exigir eleve",
            "stores=%r eleva=%r" % (cfg_r.stores, eleva_r))

    # DEUDA A4: borrar_standardbar no traga el fallo al borrar el XML (el .pack sigue oportunista).
    import tempfile as _tf
    man_sb = ui_guard.cargar_manifest()
    ruta_sb = man_sb["standardbar_rel"].replace("/", os.sep)
    tmp_sb = _tf.mkdtemp(prefix="deuda-borrar-sb-")
    try:
        destino_sb = os.path.join(tmp_sb, ruta_sb)
        os.makedirs(os.path.dirname(destino_sb), exist_ok=True)
        with open(destino_sb, "w", encoding="utf-8") as f:
            f.write("barra podada de prueba")
        ie.borrar_standardbar(tmp_sb)
        borrado_ok = not os.path.exists(destino_sb)
        # ahora la ruta es un directorio: os.remove debe fallar y eso NO se traga
        os.makedirs(destino_sb)
        eleva_sb = ""
        try:
            ie.borrar_standardbar(tmp_sb)
        except Exception as e:
            eleva_sb = "%s: %s" % (type(e).__name__, e)
        res(borrado_ok and bool(eleva_sb) and ruta_sb.split("/")[-1] in eleva_sb,
            "F2.2b-borrar", "borrar_standardbar: borra el XML si puede y eleva nombrando la ruta si no (no traga)",
            "borrado_ok=%s eleva=%r" % (borrado_ok, eleva_sb[:160]))
    finally:
        shutil.rmtree(tmp_sb, ignore_errors=True)


def _construir_menubar_anidado(ruta, man):
    """F3.3: escribe un menubar.xml minimo con el arbol Escritura del manifiesto (menubar_arbol)."""
    NSM = ui_guard.NS_MENU

    def construir(nodos, pop):
        for n in nodos:
            if n.get("separador"):
                ET.SubElement(pop, ui_guard.q(NSM, "menuseparator"))
            elif "submenu" in n:
                sub = ET.SubElement(pop, ui_guard.q(NSM, "menu"))
                sub.set(ui_guard.q(NSM, "id"), n["submenu"])
                sub.set(ui_guard.q(NSM, "label"), n["label"])
                construir(n["items"], ET.SubElement(sub, ui_guard.q(NSM, "menupopup")))
            else:
                it = ET.SubElement(pop, ui_guard.q(NSM, "menuitem"))
                it.set(ui_guard.q(NSM, "id"), ui_guard._href_macro(n["macro"]))
                it.set(ui_guard.q(NSM, "label"), n["label"])

    raiz = ET.Element(ui_guard.q(NSM, "menubar"))
    menu = ET.SubElement(raiz, ui_guard.q(NSM, "menu"))
    menu.set(ui_guard.q(NSM, "id"), man["menubar_id"])
    menu.set(ui_guard.q(NSM, "label"), "E~scritura")
    construir(man["menubar_arbol"], ET.SubElement(menu, ui_guard.q(NSM, "menupopup")))
    ui_guard._serializar_atomico(ruta, ET.ElementTree(raiz))


def _buscar_item(pop, macro, ruta=()):
    """(pop_padre, ruta, elemento) de la primera ocurrencia de macro bajo pop, o None."""
    href = ui_guard._href_macro(macro)
    for h in pop:
        if h.tag == ui_guard.q(ui_guard.NS_MENU, "menuitem") and h.get(ui_guard.q(ui_guard.NS_MENU, "id")) == href:
            return pop, ruta, h
        if h.tag == ui_guard.q(ui_guard.NS_MENU, "menu"):
            subpop = h.find(ui_guard.q(ui_guard.NS_MENU, "menupopup"))
            if subpop is not None:
                hallado = _buscar_item(subpop, macro, ruta + (h.get(ui_guard.q(ui_guard.NS_MENU, "id")),))
                if hallado:
                    return hallado
    return None


def probar_menu_anidado():
    """F3.3: ui_guard sobre el arbol anidado (sin LibreOffice): correcto=0; borrada anidada
    -> DRIFT y reparar reinserta EN su submenu -> 0; mal ubicada o duplicada -> DRIFT
    persistente tras reparar (reparar nunca mueve ni duplica)."""
    import tempfile
    man = ui_guard.cargar_manifest()
    tmp = tempfile.mkdtemp(prefix="f33-menu-")
    try:
        # 1) arbol correcto -> OK
        ruta = os.path.join(tmp, "menubar-ok.xml")
        _construir_menubar_anidado(ruta, man)
        try:
            est, det = ui_guard._estado_menubar(ruta, man)
            res(est == "OK", "F3.3-menu-ok", "arbol anidado correcto: _estado_menubar = OK", "%s: %s" % (est, det))
        except Exception as e:
            res(False, "F3.3-menu-ok", "arbol anidado correcto: _estado_menubar = OK", repr(e)[:200])

        # 2) macro anidada borrada -> DRIFT; reparar la reinserta en su submenu -> OK
        ruta2 = os.path.join(tmp, "menubar-borrada.xml")
        _construir_menubar_anidado(ruta2, man)
        raiz2 = ET.parse(ruta2).getroot()
        pop2 = ui_guard._popup_escritura(raiz2, man)
        hallado2 = _buscar_item(pop2, "InsertarSeparadorEscena")
        if hallado2:
            hallado2[0].remove(hallado2[2])
            ui_guard._serializar_atomico(ruta2, ET.ElementTree(raiz2))
        try:
            est2a, det2a = ui_guard._estado_menubar(ruta2, man)
            msg2 = ui_guard._reparar_menubar(ruta2, man)
            est2b, det2b = ui_guard._estado_menubar(ruta2, man)
            raiz2b = ET.parse(ruta2).getroot()
            hallado2b = _buscar_item(ui_guard._popup_escritura(raiz2b, man), "InsertarSeparadorEscena")
            en_sub = bool(hallado2b) and hallado2b[1] == ("vnd.openoffice.org:CustomSubmenuEscrituraDocumento",)
            res(est2a == "DRIFT" and est2b == "OK" and en_sub, "F3.3-menu-borrada",
                "borrada anidada -> DRIFT; reparar la reinserta EN Document~o -> OK",
                "antes=%s (%s) reparar=%r despues=%s (%s) en_submenu=%s" % (est2a, det2a, msg2, est2b, det2b, en_sub))
        except Exception as e:
            res(False, "F3.3-menu-borrada", "borrada anidada -> DRIFT; reparar reinserta en su submenu -> OK", repr(e)[:200])

        # 3) macro mal ubicada (en raiz en vez de su submenu) -> DRIFT persistente tras reparar
        ruta3 = os.path.join(tmp, "menubar-mal.xml")
        _construir_menubar_anidado(ruta3, man)
        raiz3 = ET.parse(ruta3).getroot()
        pop3 = ui_guard._popup_escritura(raiz3, man)
        hallado3 = _buscar_item(pop3, "VerificarRepararUI")
        if hallado3:
            hallado3[0].remove(hallado3[2])
            pop3.append(hallado3[2])
            ui_guard._serializar_atomico(ruta3, ET.ElementTree(raiz3))
        try:
            est3a, _d3a = ui_guard._estado_menubar(ruta3, man)
            ui_guard._reparar_menubar(ruta3, man)
            est3b, det3b = ui_guard._estado_menubar(ruta3, man)
            res(est3a == "DRIFT" and est3b == "DRIFT", "F3.3-menu-malubicada",
                "mal ubicada (VerificarRepararUI en raiz) -> DRIFT persistente tras reparar (no la mueve)",
                "antes=%s despues=%s (%s)" % (est3a, est3b, det3b))
        except Exception as e:
            res(False, "F3.3-menu-malubicada", "mal ubicada -> DRIFT persistente tras reparar", repr(e)[:200])

        # 4) macro duplicada -> DRIFT persistente tras reparar
        ruta4 = os.path.join(tmp, "menubar-dup.xml")
        _construir_menubar_anidado(ruta4, man)
        raiz4 = ET.parse(ruta4).getroot()
        pop4 = ui_guard._popup_escritura(raiz4, man)
        hallado4 = _buscar_item(pop4, "LeerEnVoz")
        if hallado4:
            clon4 = ET.Element(hallado4[2].tag, hallado4[2].attrib)
            hallado4[0].append(clon4)
            ui_guard._serializar_atomico(ruta4, ET.ElementTree(raiz4))
        try:
            est4a, _d4a = ui_guard._estado_menubar(ruta4, man)
            ui_guard._reparar_menubar(ruta4, man)
            est4b, det4b = ui_guard._estado_menubar(ruta4, man)
            res(est4a == "DRIFT" and est4b == "DRIFT", "F3.3-menu-duplicada",
                "duplicada (LeerEnVoz x2) -> DRIFT persistente tras reparar (no borra duplicados)",
                "antes=%s despues=%s (%s)" % (est4a, est4b, det4b))
        except Exception as e:
            res(False, "F3.3-menu-duplicada", "duplicada -> DRIFT persistente tras reparar", repr(e)[:200])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    probar_generador_standardbar()
    probar_estados_ventana()
    probar_menu_anidado()
    user_clon = lo.carpeta_user("clon")
    xcu_clon = os.path.join(user_clon, "registrymodifications.xcu")

    # ---------------- A38: guarda con soffice abierto sobre el perfil destino ----------------
    with lo.Sesion("clon", "lopruebaguard") as ctx:
        antes = huella(xcu_clon)
        codigo, salida = correr_ui("reparar-ui", "--perfil", "clon")
        despues = huella(xcu_clon)
        res(codigo != 0 and codigo == 3 and antes == despues and "ABORTADO" in salida,
            "A38", "Con Writer abierto, reparar-ui aborta (exit 3) sin tocar el XCU",
            "exit=%r xcu_intacto=%s" % (codigo, antes == despues))

    # ---------------- A37: simulacro de actualizacion sobre sandbox ----------------
    sandbox_root = r"D:\temp\lo-pruebas\sandbox-a37"
    sandbox_user = os.path.join(sandbox_root, "user")
    if os.path.exists(sandbox_root):
        shutil.rmtree(sandbox_root)
    shutil.copytree(user_clon, sandbox_user)
    # 1) Probar primero modo opcional 'aquarius' (barra podada + sifr_dark_svg + textobjectbar oculto)
    ui_guard.escribir_estado_workspace(sandbox_user, {
        "version": 2, "workspace": "aquarius", "theme": "aquarius_abismo",
        "show_rulers": False, "show_statusbar": True, "show_hud": True,
    })
    fabrica = r"D:\LibreOffice\share\config\soffice.cfg\modules\swriter\toolbar\standardbar.xml"
    if os.path.exists(fabrica):
        shutil.copy2(fabrica, os.path.join(sandbox_user, "config", "soffice.cfg", "modules", "swriter", "toolbar", "standardbar.xml"))
    man_malo = copy.deepcopy(ui_guard.cargar_manifest())
    for e in man_malo["xcu_leaf"]:
        if e["name"] == "SymbolStyle":
            e["value"] = "colibre_dark"
        if e["name"] == "ShowRulers":
            e["value"] = "true"
    for h in man_malo["xcu_scheme"]["hijos"]:
        if h["node"] == "DocColor":
            h["value"] = "0"
    for s in man_malo["xcu_states"]:
        if s["resource"].endswith("standardbar"):
            s["props"] = {"Visible": "false", "Docked": "true"}
        elif s["resource"].endswith("textobjectbar"):
            s["props"] = {"Visible": "true", "ContextSensitive": "true"}
        elif s["resource"].endswith("sidebar/sidebar"):
            s["props"] = {"Visible": "true"}
    xcu_sbx = os.path.join(sandbox_user, "registrymodifications.xcu")
    root_malo = ET.parse(xcu_sbx).getroot()
    ui_guard._aplicar_xcu(root_malo, man_malo)
    ui_guard._escribir_xcu_atomico(xcu_sbx, root_malo)

    codigo2, salida2 = correr_ui("verificar-ui", "--perfil", sandbox_user)
    n_drift = salida2.count("DRIFT")
    res(codigo2 == 2 and n_drift >= 5, "A37",
        "Tras la pisada (aquarius), verificar-ui devuelve exit 2 y lista las derivas",
        "exit=%r drifts=%d" % (codigo2, n_drift))

    codigo0, salida0 = correr_ui("reparar-ui", "--perfil", sandbox_user)
    codigoV, salidaV = correr_ui("verificar-ui", "--perfil", sandbox_user)
    res(codigo0 == 0 and codigoV == 0, "A37",
        "reparar-ui (aquarius) restaura la UI y la verificacion final da 0 derivas",
        "reparar=%r verificar=%r" % (codigo0, codigoV))

    with lo.Sesion("file:///D:/temp/lo-pruebas/sandbox-a37", "lopruebag37") as ctx:
        esquema = lo.leer(ctx, "/org.openoffice.Office.UI/ColorScheme", "CurrentColorScheme")
        estilo = lo.leer(ctx, "/org.openoffice.Office.Common/Misc", "SymbolStyle")
        est = lo.config(ctx, "/org.openoffice.Office.UI.WriterWindowState/UIElements/States")
        txt_v = est.getByName("private:resource/toolbar/textobjectbar").getByName("Visible")
        txt_cs = est.getByName("private:resource/toolbar/textobjectbar").getByName("ContextSensitive")
        doc = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            rulers = doc.CurrentController.ViewSettings.ShowRulers
        finally:
            doc.close(True)
        res(esquema == "Aquarius Abismo" and estilo == "sifr_dark_svg" and txt_v is False and txt_cs is False and rulers is False,
            "A37", "Sandbox aquarius abre en Writer con Aquarius Abismo + Sifr Dark + formato oculto y sin reglas",
            "esquema=%r estilo=%r txtV=%r txtCS=%r rulers=%r" % (esquema, estilo, txt_v, txt_cs, rulers))
    codigoP, _ = correr_ui("verificar-ui", "--perfil", sandbox_user)
    res(codigoP == 0, "A37", "Tras la sesion de Writer (aquarius), verificar-ui sigue en 0",
        "exit=%r" % codigoP)

    # 2) Probar espacio por defecto 'word' (Ribbon Tabbed, no destructivo, retira barra podada Aquarius)
    cod_w, out_w = correr_ui("cambiar-espacio", "--perfil", sandbox_user, "--espacio", "word", "--tema", "word_gris_oscuro")
    std_sbx = os.path.join(sandbox_user, man_malo["standardbar_rel"].replace("/", os.sep))
    with lo.Sesion("file:///D:/temp/lo-pruebas/sandbox-a37", "lopruebag37w") as ctx:
        esquema_w = lo.leer(ctx, "/org.openoffice.Office.UI/ColorScheme", "CurrentColorScheme")
        estilo_w = lo.leer(ctx, "/org.openoffice.Office.Common/Misc", "SymbolStyle")
        aw_w = lo.leer(ctx, "/org.openoffice.Office.UI.ToolbarMode", "ActiveWriter")
        wa_w = lo.config(ctx, "/org.openoffice.Office.UI.ToolbarMode/Applications/Writer").getByName("Active")
        res(cod_w == 0 and not os.path.exists(std_sbx)
            and esquema_w == "Aquarius Word Gris Oscuro" and estilo_w == "colibre_dark_svg"
            and aw_w == "notebookbar.ui" and wa_w == "notebookbar.ui",
            "A37-word", "Modo word (default): Ribbon notebookbar.ui, colibre_dark_svg, barra podada retirada",
            "cod=%r std_existe=%s esq=%r icon=%r aw=%r wa=%r" % (cod_w, os.path.exists(std_sbx), esquema_w, estilo_w, aw_w, wa_w))

    # F2.2a: segundo reparar-ui sobre el sandbox ya limpio = no-op: sin respaldo nuevo,
    # sin reescribir XCU/standardbar/menubar y sin retirar el .pack centinela.
    man_sbx = ui_guard.cargar_manifest()
    rutas_sbx = ("registrymodifications.xcu",
                 man_sbx["menubar_rel"].replace("/", os.sep))
    pack_sbx = os.path.join(sandbox_user, "pack", man_sbx["standardbar_rel"].replace("/", os.sep))
    os.makedirs(os.path.dirname(pack_sbx), exist_ok=True)
    with open(pack_sbx, "w", encoding="utf-8") as f:
        f.write("centinela-f22a")
    dir_resp = ui_guard.dir_respaldos(sandbox_user)
    respaldos_antes = set(os.listdir(dir_resp)) if os.path.isdir(dir_resp) else set()
    huellas_antes = {r: huella(os.path.join(sandbox_user, r)) for r in rutas_sbx}
    codigoN, salidaN = correr_ui("reparar-ui", "--perfil", sandbox_user)
    respaldos_despues = set(os.listdir(dir_resp)) if os.path.isdir(dir_resp) else set()
    huellas_despues = {r: huella(os.path.join(sandbox_user, r)) for r in rutas_sbx}
    res(codigoN == 0 and respaldos_despues == respaldos_antes and huellas_despues == huellas_antes
        and os.path.exists(pack_sbx) and "sin reparar" in salidaN,
        "F2.2a", "Segundo reparar-ui en sandbox limpio es no-op: exit 0, sin respaldo nuevo, hashes iguales y .pack intacto",
        "exit=%r respaldos_nuevos=%r hashes_iguales=%s pack_intacto=%s" % (
            codigoN, sorted(respaldos_despues - respaldos_antes), huellas_despues == huellas_antes,
            os.path.exists(pack_sbx)))

    print("Resumen ui_guard: %d FAIL" % fallos)
    return fallos


if __name__ == "__main__":
    sys.exit(main())
