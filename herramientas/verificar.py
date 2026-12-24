# Comprobaciones del Apendice C del plan (V01-V80). Python de LibreOffice:
#   D:\LibreOffice\program\python.exe herramientas\verificar.py [--perfil clon|real] [--pipe lopruebas]
#                                                              [--gate datos\gate.json] [--reusar]
# Imprime "PASS/FAIL/OMITIDO/AVISO  ID  descripcion". Codigo de salida = numero de FAIL.
# Arranca su propio soffice sin ventana con el perfil indicado y lo cierra al final (--reusar: usa uno ya abierto).
# Con --perfil real se niega a correr si LibreOffice esta abierto (R1, R4).
# Las respuestas del Gate 0 se leen de datos\gate.json, por ejemplo:
#   {"G1": true, "G2": true, "G3": true, "G4": true, "G5": true, "G6": "a", "G7": ["a", "b"],
#    "G8": true, "G9": true, "G10": false}
# Sin ese archivo, las comprobaciones que dependen del Gate salen OMITIDO.
import argparse, csv, glob, hashlib, json, os, re, subprocess, sys, zipfile
import xml.dom.minidom
import uno
from com.sun.star.awt import KeyEvent
from com.sun.star.lang import Locale

AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
import lo  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

MODULO = "com.sun.star.text.TextDocument"
MENU_ID = "vnd.openoffice.org:CustomMenuEscritura"
BARRA_URL = "private:resource/toolbar/custom_toolbar_escritura"
BOVEDA_PRUEBA = r"D:\temp\lo-pruebas\boveda"
PE = Locale("es", "PE", "")
# El corrector de LinguServiceManager expone isValid/spell de XSpellChecker1 (idioma como LANGID short):
# pasarle un Locale da "CannotConvertException: Type 17 is not supported" (trampa 17 del plan).
LANG_PE = 0x280A
S, C, A = 1, 2, 4
# F3.1: identidad desde la fuente unica (sin hex ni nombres de esquema repetidos aqui).
with open(os.path.join(PROYECTO, "mejoras", "aquarius_theme.json"), encoding="utf-8") as _f_tema:
    TEMA_AQ = json.load(_f_tema)
ESQUEMA_AQ = TEMA_AQ["scheme_name"]
PLANTILLA_AQ = TEMA_AQ["template_filename"]
ATAJOS = [  # tabla de T4.8 + atajos literarios v3 (D, A, E) + contador (C, F2.2)
    ("V37", "F", S | C | A, "ModoConcentracion"),
    ("V38", "S", S | C | A, "SprintDeEscritura"),
    ("V39", "M", S | C | A, "ExportarAObsidian"),
    ("V40", "O", S | C | A, "AbrirNotaDeObsidian"),
    ("V41", "P", S | C | A, "ExportarPDFParaImprimir"),
    ("V42", "T", S | C | A, "AlternarTema"),
    ("V43", "H", S | C | A, "AyudaEscritura"),
    ("V44", "SUBTRACT", C | A, "InsertarRaya"),
    ("V46", "D", S | C | A, "NormalizarTipografia"),
    ("V47", "A", S | C | A, "AnalizarProsa"),
    ("V48", "E", S | C | A, "InsertarSeparadorEscena"),
    ("V49", "C", S | C | A, "AlternarContador"),
    ("V54", "A", C | A, "AbrirPaletaComandos"),
    ("V55", "G", S | C | A, "SincronizarGoogleDocs"),
]
# F3.3: el menu Escritura es un ARBOL (ui_manifest.json: menubar_arbol). V45 aplana ese arbol
# (sin el duplicado historico de AlternarContador: viene una sola vez, en Document~o) y exige
# conteo exacto, ruta y etiqueta por macro; las G7 (si_g7) son condicionales: 0 o 1 solo en
# Plant~illas. MENU_MACROS queda como las 27 incondicionales derivadas del arbol.
def _aplanar_menubar_arbol(nodos, ruta=()):
    hojas = []
    for n in nodos or []:
        if n.get("separador"):
            continue
        if "submenu" in n:
            hojas.extend(_aplanar_menubar_arbol(n.get("items", []), ruta + (n["submenu"],)))
        elif "macro" in n:
            hojas.append((n["macro"], n.get("label", ""), ruta, bool(n.get("si_g7"))))
    return hojas


with open(os.path.join(PROYECTO, "mejoras", "ui_manifest.json"), encoding="utf-8") as _f_man:
    _MANIFEST = json.load(_f_man)
MENU_ARBOL_PLANO = _aplanar_menubar_arbol(_MANIFEST.get("menubar_arbol"))
MENU_CONDICIONALES = [(m, lb, r) for (m, lb, r, g) in MENU_ARBOL_PLANO if g]
MENU_MACROS = [m for (m, _lb, _r, g) in MENU_ARBOL_PLANO if not g]
MENU_SUBS_ESPERADOS = [(n["submenu"], n.get("label", ""))
                       for n in _MANIFEST.get("menubar_arbol", []) if "submenu" in n]
# Fase 1 (T1.1): (id, ruta, propiedad, valor esperado, pregunta del Gate o None)
AJUSTES = [
    ("V10", "/org.openoffice.Office.Recovery/AutoSave", "Enabled", True, None),
    ("V11", "/org.openoffice.Office.Recovery/AutoSave", "TimeIntervall", 2, None),
    ("V12", "/org.openoffice.Office.Recovery/AutoSave", "UserAutoSaveEnabled", True, "G1"),
    ("V13", "/org.openoffice.Office.Common/Save/Document", "CreateBackup", True, None),
    ("V14", "/org.openoffice.Office.Common/Save/Document", "WarnAlienFormat", False, None),
    ("V15", "/org.openoffice.Office.Common/Undo", "Steps", 500, None),
    ("V16", "/org.openoffice.Office.Common/History", "PickListSize", 50, None),
    ("V17", "/org.openoffice.Office.Common/Misc", "ShowTipOfTheDay", False, None),
    ("V18", "/org.openoffice.Office.Common/Misc", "ShowDonation", False, None),
    ("V19", "/org.openoffice.Office.Common/Misc", "MacroRecorderMode", True, None),
    ("V20", "/org.openoffice.Office.Common/Filter/PDF/Export", "ViewPDFAfterExport", True, None),
    ("V21", "/org.openoffice.Office.Writer/Content/Display", "TextBoundaries", False, None),
    ("V22", "/org.openoffice.Office.Writer/Content/Display", "ShowOutlineContentVisibilityButton", True, None),
    ("V26", "/org.openoffice.Office.Writer/Layout/Window", "SmoothScroll", True, None),
    ("V28", "/org.openoffice.Office.Writer/Layout/Window", "ShowRulers", False, None),
    ("V89", "/org.openoffice.Office.Writer/Layout/Window", "HorizontalRuler", False, None),
    ("V27", "/org.openoffice.Office.Common/Filter/Microsoft/Export", "CharBackgroundToHighlighting", True, None),
    ("V23", "/org.openoffice.Office.Common/AutoCorrect", "ReplaceDoubleQuote", True, "G2"),
    ("V24", "/org.openoffice.Office.Common/AutoCorrect", "DoubleQuoteAtStart", 171, "G2"),
    ("V25", "/org.openoffice.Office.Common/AutoCorrect", "DoubleQuoteAtEnd", 187, "G2"),
]
PLANTILLAS = [  # (id, archivo en user\template, condicion del Gate)
    ("V50", "Trabajo académico APA 7.ott", None),
    ("V52", "Manuscrito literario.ott", ("G7", "a")),
    ("V53", "Escrito judicial.ott", ("G7", "b")),
]

resultados = []


def res(estado, ident, desc, detalle=""):
    resultados.append(estado)
    print("%-8s %-4s %s%s" % (estado, ident, desc, ("  -> " + str(detalle)) if detalle else ""))


def ok(cond, ident, desc, detalle=""):
    res("PASS" if cond else "FAIL", ident, desc, "" if cond else detalle)


def leer_csv(nombre):
    ruta = os.path.join(PROYECTO, "listas", nombre)
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def gate_dice(gate, clave, opcion=None):
    """True/False segun la respuesta; None si no hay respuesta."""
    if clave not in gate:
        return None
    v = gate[clave]
    if opcion is None:
        return bool(v)
    return opcion in (v if isinstance(v, (list, tuple)) else [v])


def es_valida(sp, palabra):
    try:
        return sp.isValid(palabra, LANG_PE, ())
    except Exception:
        return sp.isValid(palabra, PE, ())


def comando(mgr, k):
    try:
        return mgr.getCommandByKeyEvent(k)
    except Exception:
        return ""


def _paleta_mal_desde_xcu(texto_xcu, esquema, paleta):
    """DEUDA A7 (V91): lista de discrepancias esquema-vs-JSON en el XCU. Acepta las DOS
    formas de serializacion de LibreOffice (enfoque A29 de probar_avanzadas): forma nodo
    (un <node> del esquema con un hijo por color) y forma item-por-propiedad ya
    reserializada (ColorScheme['<esquema>']/<prop> en items sueltos). Verifica ademas que
    el item ColorSchemes tenga exactamente un nodo del esquema. Devuelve [] si todo cuadra."""
    mal = []
    # OJO: tras abrir una plantilla, LO registra un nodo del esquema en el repositorio
    # "Mis plantillas"; el conteo valido es solo el item ColorSchemes del esquema.
    n_nodos = len(re.findall(r'ColorSchemes"><node oor:name="%s"' % re.escape(esquema), texto_xcu))
    # Forma item-por-propiedad pura (sin nodo): valida si el esquema aparece en ese formato
    # y cada valor cuadra (abajo); contar "nodos=0" ahi seria un falso FAIL de formato.
    n_items_esq = len(re.findall(r"ColorScheme\['%s'\]/" % re.escape(esquema), texto_xcu))
    if n_nodos != 1 and not (n_nodos == 0 and n_items_esq > 0):
        mal.append("nodos=%d" % n_nodos)
    mb = re.search(r'ColorSchemes"><node oor:name="%s"[^>]*>(.*?)</node>\s*</item>' % re.escape(esquema), texto_xcu, re.S)
    bloque = mb.group(1) if mb else ""

    def _segmento(clave):
        mm = re.search(r'oor:name="%s"[^>]*>(.*?)</node>' % re.escape(clave), bloque, re.S)
        if mm:
            return mm.group(1)
        mm = re.search(r"ColorScheme\['%s'\]/%s\"[^>]*>(.{0,600})" % (re.escape(esquema), re.escape(clave)), texto_xcu, re.S)
        return mm.group(1) if mm else ""

    for nombre, hexv in paleta.items():
        mm = re.search(r'oor:name="Color"[^>]*><value>(\d+)</value>', _segmento(nombre))
        valor = int(mm.group(1)) if mm else None
        if valor != int(hexv.lstrip("#"), 16):
            mal.append("%s=%r" % (nombre, valor))
    return mal


def _plantilla_activa(ws):
    """Seccion de plantilla del tema activo (Obsidian trae la suya); si no tiene, la de AQUARIUS."""
    return TEMA_AQ["obsidian"] if ws.get("theme") == "obsidian" else TEMA_AQ


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", default="clon", help="clon, real o una URL file:/// de UserInstallation")
    ap.add_argument("--pipe", default="lopruebas")
    ap.add_argument("--gate", default=os.path.join(PROYECTO, "datos", "gate.json"))
    ap.add_argument("--reusar", action="store_true", help="conectarse a un soffice ya abierto en --pipe")
    a = ap.parse_args()
    gate = {}
    if os.path.exists(a.gate):
        with open(a.gate, encoding="utf-8-sig") as f:
            gate = json.load(f)
    user = lo.carpeta_user(a.perfil)
    xcu = os.path.join(user, "registrymodifications.xcu")
    print("Perfil: %s (%s) | Gate: %s" % (a.perfil, user, a.gate if gate else "sin respuestas"))

    try:
        xml.dom.minidom.parse(xcu)
        res("PASS", "V02", "registrymodifications.xcu es XML valido")
    except Exception as e:
        res("FAIL", "V02", "registrymodifications.xcu es XML valido", e)

    with lo.Sesion(a.perfil, a.pipe, a.reusar) as ctx:
        verificar(ctx, a, gate, user, xcu)

    n = {e: resultados.count(e) for e in ("PASS", "FAIL", "OMITIDO", "AVISO")}
    print("Resumen: %(PASS)d PASS, %(FAIL)d FAIL, %(OMITIDO)d OMITIDO, %(AVISO)d AVISO" % n)
    return n["FAIL"]


def verificar(ctx, a, gate, user, xcu):
    sys.path.insert(0, os.path.join(PROYECTO, "mejoras"))
    import ui_guard as _ug_v  # noqa: E402
    import estudio_temas as _et_v  # noqa: E402
    _ws_v = _ug_v.cargar_estado_workspace(user)
    _tema_v = _et_v.resolver_tema(_ws_v.get("theme", "word_gris_oscuro"))
    _ws_activo = _ws_v.get("workspace", "word")

    # V01 version: 26.8.x es la build comprobada en esta maquina (F2.2); otra version = AVISO
    ver = lo.leer(ctx, "/org.openoffice.Setup/Product", "ooSetupVersionAboutBox")
    es_268 = bool(re.match(r"^26\.8(\.|$)", ver or ""))
    res("PASS" if es_268 else "AVISO", "V01", "LibreOffice %s" % ver,
        "" if es_268 else "version distinta de la build comprobada (26.8.x): vuelve a resolver las rutas con esquema.py")

    # V03 tema y espacio de trabajo
    if _ws_v.get("_implicito"):
        esperado = [
            ("/org.openoffice.Office.UI/ColorScheme", "CurrentColorScheme", ESQUEMA_AQ),
            ("/org.openoffice.Office.Common/Appearance", "LibreOfficeTheme", 1),
            ("/org.openoffice.Office.Common/Appearance", "ApplicationAppearance", 2),
            ("/org.openoffice.Office.Common/Appearance", "UseOnlyWhiteDocBackground", False),
            ("/org.openoffice.Office.Common/Misc", "SymbolStyle", "sifr_dark_svg"),
        ]
        _desc_v03 = "Tema %s activo (esquema, apariencia, iconos)" % ESQUEMA_AQ
    else:
        esperado = [
            ("/org.openoffice.Office.UI/ColorScheme", "CurrentColorScheme", _tema_v["scheme_name"]),
            ("/org.openoffice.Office.Common/Appearance", "LibreOfficeTheme", int(_tema_v.get("libreoffice_theme", 1))),
            ("/org.openoffice.Office.Common/Appearance", "ApplicationAppearance", int(_tema_v.get("application_appearance", 2))),
            ("/org.openoffice.Office.Common/Appearance", "UseOnlyWhiteDocBackground", bool(_tema_v.get("use_only_white_doc", False))),
            ("/org.openoffice.Office.Common/Misc", "SymbolStyle", _tema_v.get("symbol_style", "colibre_dark_svg")),
        ]
        if _ws_activo == "word":
            esperado.append(("/org.openoffice.Office.UI.ToolbarMode", "ActiveWriter", "notebookbar.ui"))
            esperado.append(("/org.openoffice.Office.UI.ToolbarMode/Applications/Writer", "Active", "notebookbar.ui"))
        elif _ws_activo == "word_compacto":
            esperado.append(("/org.openoffice.Office.UI.ToolbarMode", "ActiveWriter", "notebookbar_compact.ui"))
            esperado.append(("/org.openoffice.Office.UI.ToolbarMode/Applications/Writer", "Active", "notebookbar_compact.ui"))
        _desc_v03 = "Espacio %s + tema %s activos (esquema, apariencia, iconos, ToolbarMode)" % (_ws_activo, _tema_v["scheme_name"])
    malos = []
    for ruta, prop, valor in esperado:
        v = lo.leer(ctx, ruta, prop)
        if v != valor:
            malos.append("%s=%r (esp=%r)" % (prop, v, valor))
    ok(not malos, "V03", _desc_v03, ", ".join(malos))

    # V04 plantilla por defecto
    fab = lo.config(ctx, "/org.openoffice.Setup/Office/Factories").getByName(MODULO)
    url_plantilla = fab.getByName("ooSetupFactoryTemplateFile")
    ruta_plantilla = uno.fileUrlToSystemPath(url_plantilla) if url_plantilla.startswith("file:") else ""
    ok(ruta_plantilla.endswith(_plantilla_activa(_ws_v)["template_filename"]) and os.path.exists(ruta_plantilla), "V04",
       "Plantilla por defecto de Writer = %s y existe" % PLANTILLA_AQ, url_plantilla or "(vacia)")

    # V10-V25 ajustes de la Fase 1
    for ident, ruta, prop, valor, preg in AJUSTES:
        desc = "%s/%s = %r" % (ruta.split("/")[-1], prop, valor)
        if preg:
            dice = gate_dice(gate, preg)
            if dice is None:
                res("OMITIDO", ident, desc, "falta la respuesta %s" % preg)
                continue
            if not dice:
                if preg == "G1":  # sin autoguardado del archivo: debe seguir apagado
                    valor, desc = False, "%s = False (G1 = no)" % prop
                else:
                    res("OMITIDO", ident, desc, "%s = no" % preg)
                    continue
        v = lo.leer(ctx, ruta, prop)
        ok(v == valor, ident, desc, "actual: %r" % (v,))

    # V30-V36 biblioteca Escritura
    libs = lo.servicio(ctx, "com.sun.star.script.ApplicationScriptLibraryContainer")
    hay = libs.hasByName("Escritura")
    ok(hay, "V30", "Biblioteca Escritura en Mis macros", "no esta instalada")
    fuente = ""
    if hay:
        libs.loadLibrary("Escritura")
        lib = libs.getByName("Escritura")
        if lib.hasByName("Escritura"):
            fuente = lib.getByName("Escritura")

    def tiene(nombre):
        return re.search(r"(?im)^\s*(function|sub)\s+%s\b" % nombre, fuente) is not None

    def logica(ident, funcion, desc, prueba):
        if not hay:
            res("OMITIDO", ident, desc, "sin biblioteca")
        elif not tiene(funcion):
            res("FAIL", ident, desc, "falta %s en Escritura.bas" % funcion)
        else:
            try:
                cond, detalle = prueba()
                ok(cond, ident, desc, detalle)
            except Exception as e:
                res("FAIL", ident, desc, "error: %s" % e)

    def p_sanear():
        r = lo.ejecutar_macro(ctx, "SanearNombre", ("a/b:c?",))
        return r == "a-b-c-", "dio %r" % (r,)

    def p_sinext():
        r = lo.ejecutar_macro(ctx, "SinExtension", ("capitulo.uno.odt",))
        return r == "capitulo.uno", "dio %r" % (r,)

    def p_palabras():
        doc = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            doc.Text.setString("uno dos tres cuatro cinco")
            r = lo.ejecutar_macro(ctx, "PalabrasDe", (doc,))
            return r == doc.WordCount == 5, "PalabrasDe=%r WordCount=%r" % (r, doc.WordCount)
        finally:
            doc.close(True)

    def p_exportar():
        # Carpeta propia: la boveda de prueba la usa la Fase 2 y no debe ver este archivo temporal.
        carpeta = r"D:\temp\lo-pruebas\verificar-tmp"
        os.makedirs(carpeta, exist_ok=True)
        ruta = os.path.join(carpeta, "_verificar-exportar.md")
        if os.path.exists(ruta):
            os.remove(ruta)
        doc = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            doc.Text.setString("Texto de prueba de verificar.py")
            r = lo.ejecutar_macro(ctx, "ExportarMarkdown", (doc, ruta))
            creado = os.path.exists(ruta)
            return r == "" and creado, "devolvio %r, archivo creado: %s" % (r, creado)
        finally:
            doc.close(True)
            if os.path.exists(ruta):
                os.remove(ruta)

    def p_colores():
        # F3.1: QuitarColoresTema (Basic) aun solo conoce la paleta legacy; esta prueba sigue
        # sobre Dark Castle.ott (conservada para reversion). La adaptacion a AQUARIUS es F3.2.
        _ruta_dc = os.path.join(user, "template", "Dark Castle.ott")
        _url_dc = uno.systemPathToFileUrl(_ruta_dc) if os.path.exists(_ruta_dc) else url_plantilla
        doc = lo.abrir_oculto(ctx, _url_dc, lo.pv("AsTemplate", True))
        try:
            h1 = doc.StyleFamilies.getByName("ParagraphStyles").getByName("Heading 1")
            antes = h1.CharColor
            lo.ejecutar_macro(ctx, "QuitarColoresTema", (doc,))
            fuerte = doc.StyleFamilies.getByName("CharacterStyles").getByName("Strong Emphasis").CharColor
            return antes != -1 and h1.CharColor == -1 and fuerte == -1, \
                "Heading 1 antes=%r despues=%r, Strong Emphasis=%r" % (antes, h1.CharColor, fuerte)
        finally:
            doc.close(True)

    def p_marca():
        r = lo.ejecutar_macro(ctx, "MarcaDeTiempo")
        return bool(re.match(r"^\d{8}-\d{6}$", r or "")), "dio %r" % (r,)

    def p_fuente():
        doc = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            t = doc.Text
            cur = t.createTextCursor()
            t.insertString(cur, "Texto normal. ", False)
            cur.CharFontName = "Courier New"
            cur.CharHeight = 17
            t.insertString(cur, "con formato directo.", False)
            fam = doc.StyleFamilies.getByName("ParagraphStyles")
            if not fam.hasByName("Codigo verificar"):
                est = doc.createInstance("com.sun.star.style.ParagraphStyle")
                fam.insertByName("Codigo verificar", est)
                est.CharFontName = "Courier New"
            doc.setModified(False)
            n = lo.ejecutar_macro(ctx, "CambiarFuenteCuerpoEn", (doc, "Georgia"))
            bien = all(fam.getByName(x).CharFontName == "Georgia" for x in ("Standard", "Text body", "Heading 1"))
            directo_ok = False
            enum_d = t.createEnumeration()
            while enum_d.hasMoreElements():
                for run in enum_d.nextElement().createEnumeration():
                    if "formato directo" in run.getString():
                        directo_ok = run.CharFontName == "Courier New"
            propio_ok = fam.getByName("Codigo verificar").CharFontName == "Courier New"
            return n >= 1 and bien and directo_ok and propio_ok and doc.isModified(), \
                "estilos=%r Georgia=%s directo=%s propio=%s modificado=%s" % (n, bien, directo_ok, propio_ok, doc.isModified())
        finally:
            doc.close(True)

    logica("V31", "SanearNombre", "SanearNombre('a/b:c?') = 'a-b-c-'", p_sanear)
    logica("V32", "SinExtension", "SinExtension('capitulo.uno.odt') = 'capitulo.uno'", p_sinext)
    logica("V33", "PalabrasDe", "PalabrasDe(doc) = doc.WordCount", p_palabras)
    logica("V34", "ExportarMarkdown", "ExportarMarkdown crea el .md en la boveda de prueba", p_exportar)
    logica("V35", "QuitarColoresTema", "QuitarColoresTema deja titulos y enfasis en automatico", p_colores)
    logica("V36", "MarcaDeTiempo", "MarcaDeTiempo() con formato AAAAMMDD-HHMMSS", p_marca)
    logica("V82", "CambiarFuenteCuerpoEn", "Elegir tipografia cambia los estilos y marca el documento modificado", p_fuente)

    # V37-V44 atajos
    cfg = lo.servicio(ctx, "com.sun.star.ui.ModuleUIConfigurationManagerSupplier").getUIConfigurationManager(MODULO)
    atajos = cfg.getShortCutManager()
    globales = lo.servicio(ctx, "com.sun.star.ui.GlobalAcceleratorConfiguration")
    for ident, tecla, mods, macro in ATAJOS:
        k = KeyEvent()
        k.KeyCode = uno.getConstantByName("com.sun.star.awt.Key." + tecla)
        k.Modifiers = mods
        w, g = comando(atajos, k), comando(globales, k)
        nombre = ("Ctrl+Alt+Shift+" if mods & S else "Ctrl+Alt+") + ("-" if tecla == "SUBTRACT" else tecla)
        ok(w == lo.url_macro(macro) and g in ("", lo.url_macro(macro)), ident,
           "%s -> %s" % (nombre, macro), "writer=%r global=%r" % (w, g))

    # V45 menu (y barra si G8)
    barra_menu = cfg.getSettings("private:resource/menubar/menubar", False)
    sub = None
    for i in range(barra_menu.getCount()):
        props = {p.Name: p.Value for p in barra_menu.getByIndex(i)}
        if props.get("CommandURL") == MENU_ID:
            sub = props.get("ItemDescriptorContainer")
    detalle = []
    if sub is None:
        detalle.append("no existe el menu Escritura")
    else:
        # F3.3: recorrido recursivo UNO del arbol Escritura (hojas + cabeceras de submenu).
        hojas45, cabeceras45 = [], []

        def _caminar45(cont, ruta45):
            for i45 in range(cont.getCount()):
                p45 = {p.Name: p.Value for p in cont.getByIndex(i45)}
                url45, lab45 = p45.get("CommandURL") or "", p45.get("Label") or ""
                cont_hijo = p45.get("ItemDescriptorContainer")
                if cont_hijo is not None and url45 != MENU_ID:
                    cabeceras45.append((ruta45, url45, lab45))
                    _caminar45(cont_hijo, ruta45 + (url45,))
                elif url45:
                    hojas45.append((ruta45, url45, lab45))

        _caminar45(sub, ())
        if not MENU_ARBOL_PLANO:
            detalle.append("ui_manifest.json sin menubar_arbol (F3.3): nada que contrastar")
        if len(MENU_MACROS) != len(set(MENU_MACROS)):
            detalle.append("menubar_arbol con macros duplicadas en el manifiesto")
        for macro45, label45, ruta45, _g45 in MENU_ARBOL_PLANO:
            url45 = lo.url_macro(macro45)
            occ45 = [(r, lb) for (r, u, lb) in hojas45 if u == url45]
            if _g45:  # condicional G7: ausente OK; si esta, exactamente una vez y en su ruta
                if len(occ45) > 1:
                    detalle.append("%s repetida %d veces" % (macro45, len(occ45)))
                elif occ45 and (occ45[0][0] != ruta45 or occ45[0][1] != label45):
                    detalle.append("%s (condicional G7) mal ubicada o con otra etiqueta: ruta=%r label=%r"
                                   % (macro45, occ45[0][0], occ45[0][1]))
                continue
            if len(occ45) != 1:
                detalle.append("%s aparece %d veces (esperada exactamente 1)" % (macro45, len(occ45)))
            elif occ45[0][0] != ruta45:
                detalle.append("%s en ruta %r (esperada %r)" % (macro45, occ45[0][0], ruta45))
            elif occ45[0][1] != label45:
                detalle.append("%s con etiqueta %r (esperada %r)" % (macro45, occ45[0][1], label45))
        for sub_id45, sub_lab45 in MENU_SUBS_ESPERADOS:
            occ45 = [(r, lb) for (r, u, lb) in cabeceras45 if u == sub_id45]
            if len(occ45) != 1:
                detalle.append("submenu %s aparece %d veces (esperado 1)" % (sub_id45, len(occ45)))
            elif occ45[0][0] != () or occ45[0][1] != sub_lab45:
                detalle.append("submenu %s mal ubicado o con otra etiqueta: ruta=%r label=%r"
                               % (sub_id45, occ45[0][0], occ45[0][1]))
        # ~ unico por nivel (hojas + cabeceras del mismo popup)
        def _mnemo45(lb):
            i45 = lb.find("~")
            return lb[i45 + 1].lower() if 0 <= i45 < len(lb) - 1 else None

        _por_nivel45 = {}
        for (r45, _u45, lb45) in hojas45 + cabeceras45:
            mn45 = _mnemo45(lb45)
            if mn45:
                _por_nivel45.setdefault(r45, []).append(mn45)
        for r45, mns45 in _por_nivel45.items():
            repet45 = sorted({x for x in mns45 if mns45.count(x) > 1})
            if repet45:
                detalle.append("mnemotecnicos ~ duplicados en nivel %r: %s" % (r45, ", ".join(repet45)))
    if _ws_activo == "aquarius" and gate_dice(gate, "G8"):
        _ruta_std45 = os.path.join(user, "config", "soffice.cfg", "modules", "swriter", "toolbar", "standardbar.xml")
        if not os.path.exists(_ruta_std45):
            detalle.append("falta la barra estandar podada (G8)")
        else:
            _xml45 = open(_ruta_std45, encoding="utf-8", errors="replace").read()
            _faltan45 = [m for m in ("ModoConcentracion", "SprintDeEscritura", "NormalizarTipografia", "AnalizarProsa")
                         if ("Escritura.Escritura." + m) not in _xml45]
            if _faltan45:
                detalle.append("la barra estandar podada no trae: " + ", ".join(_faltan45))
    elif _ws_activo != "aquarius":
        _ruta_std45 = os.path.join(user, "config", "soffice.cfg", "modules", "swriter", "toolbar", "standardbar.xml")
        if _ug_v.es_standardbar_podada(_ruta_std45, _MANIFEST):
            detalle.append("barra podada de Aquarius presente en espacio %s" % _ws_activo)
    ok(not detalle, "V45", "Menu Escritura completo%s" % (" y barra estandar podada" if (_ws_activo == "aquarius" and gate_dice(gate, "G8")) else " (espacio %s)" % _ws_activo),
       "; ".join(detalle))

    # V81 el motor Python instalado es exactamente el fuente del proyecto: el motor real en
    # Scripts\python\pythonpath, el puente con su nombre de siempre y el modulo de ganchos de arranque
    _sp81 = os.path.join(user, "Scripts", "python")
    ruta_motor = os.path.join(_sp81, "pythonpath", "motor_escritura.py")
    _pares81 = (
        (ruta_motor, os.path.join(PROYECTO, "mejoras", "motor_escritura.py")),
        (os.path.join(_sp81, "motor_escritura.py"), os.path.join(PROYECTO, "mejoras", "motor_escritura_puente.py")),
        (os.path.join(_sp81, "aquarius_eventos.py"), os.path.join(PROYECTO, "mejoras", "aquarius_eventos.py")),
    )
    try:
        huella = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
        _mal81 = [os.path.relpath(i, _sp81) for i, f in _pares81 if not os.path.exists(i) or huella(i) != huella(f)]
        ok(not _mal81, "V81", "Motor (pythonpath), puente motor_escritura.py y aquarius_eventos.py coinciden con el fuente",
           "difieren o faltan: %s" % ", ".join(_mal81))
    except Exception as e:
        res("FAIL", "V81", "Motor (pythonpath), puente motor_escritura.py y aquarius_eventos.py coinciden con el fuente", e)

    # V95 cache .pyc vigente: LibreOffice no escribe .pyc (dont_write_bytecode), asi que el
    # instalador lo deja compilado; uno viejo o ausente no rompe nada pero hace lento el arranque
    try:
        import importlib.util as _iu95
        _mal95 = []
        for _py95 in [ruta_motor] + [os.path.join(_sp81, x) for x in
                                     ("gdocs_sync.py", "ui_guard.py", "herramientas_prosa.py", "estudio_temas.py")]:
            _pyc95 = _iu95.cache_from_source(_py95)
            if not os.path.exists(_pyc95):
                _mal95.append("%s sin .pyc" % os.path.basename(_py95))
                continue
            with open(_pyc95, "rb") as _f95:
                _cab95 = _f95.read(16)
            _flags95 = int.from_bytes(_cab95[4:8], "little")
            with open(_py95, "rb") as _f95:
                _hash95 = _iu95.source_hash(_f95.read())
            if _cab95[:4] != _iu95.MAGIC_NUMBER or _flags95 != 3 or _cab95[8:16] != _hash95:
                _mal95.append("%s .pyc viejo o de otra version" % os.path.basename(_py95))
        ok(not _mal95, "V95", "Caché .pyc del motor y sus módulos al día (hash del fuente)", "; ".join(_mal95))
    except Exception as e:
        res("FAIL", "V95", "Caché .pyc del motor y sus módulos al día (hash del fuente)", e)

    # V83 la biblioteca Basic instalada trae las piezas nuevas (tipografia desde el motor, validador, ayuda en dos partes)
    ok("lista_tipografias" in fuente and tiene("SoloDigitos") and tiene("NombresTipografiasEn")
       and tiene("TextoAyudaEscritura") and tiene("TextoAyudaNativos"),
       "V83", "Escritura.bas instalada: lista_tipografias, SoloDigitos, ayuda en dos partes",
       "falta alguna pieza nueva (biblioteca vieja o sin instalar)")

    # V50-V53 plantillas
    carpeta = os.path.join(user, "template")
    for ident, archivo, cond in PLANTILLAS:
        if cond:
            dice = gate_dice(gate, *cond)
            if not dice:
                res("OMITIDO", ident, "Plantilla %s" % archivo,
                    "falta la respuesta G7" if dice is None else "no pedida en G7")
                continue
        ok(os.path.exists(os.path.join(carpeta, archivo)), ident, "Plantilla %s en user\\template" % archivo, "no existe")
    try:
        doc = lo.abrir_oculto(ctx, url_plantilla, lo.pv("AsTemplate", True))
        try:
            tiene_sep = doc.StyleFamilies.getByName("ParagraphStyles").hasByName("Separador de escena")
        finally:
            doc.close(True)
        ok(tiene_sep, "V51", "%s tiene el estilo 'Separador de escena' (T3.2, P2)" % PLANTILLA_AQ, "no lo tiene")
    except Exception as e:
        res("FAIL", "V51", "%s tiene el estilo 'Separador de escena'" % PLANTILLA_AQ, e)

    # V84 contenido de las .ott: interlineado del cuerpo, sin estilos ajenos de Dark Castle en las claras,
    # posturas de titulos y sin texto legal fijo ni fechas caducadas en el judicial
    def bloque_estilo(todo, nombre_estilo):
        for trozo in re.split(r'(?=<style:style )', todo):
            m = re.match(r'<style:style[^>]*style:name="([^"]*)"', trozo)
            if m and m.group(1) == nombre_estilo:
                return trozo[:2000]
        return ""

    def leer_ott(archivo):
        with zipfile.ZipFile(os.path.join(carpeta, archivo)) as z:
            return (z.read("styles.xml").decode("utf-8", "replace")
                    + z.read("content.xml").decode("utf-8", "replace"))

    try:
        todo_dc = leer_ott(PLANTILLA_AQ)
        todo_apa = leer_ott("Trabajo académico APA 7.ott")
        todo_man = leer_ott("Manuscrito literario.ott")
        todo_jud = leer_ott("Escrito judicial.ott")
        detalles84 = []
        if 'fo:line-height="150%"' not in bloque_estilo(todo_dc, "Text_20_body"):
            detalles84.append("%s: Text body sin interlineado 150%" % PLANTILLA_AQ)
        for etiqueta, todo_t in (("APA", todo_apa), ("Manuscrito", todo_man), ("Judicial", todo_jud)):
            if "Nota_20_de_20_escena" in todo_t:
                detalles84.append("%s: trae Nota de escena (gris de Dark Castle)" % etiqueta)
            if "Segoe UI" in todo_t:
                detalles84.append("%s: trae Segoe UI heredada" % etiqueta)
        if 'fo:font-style="italic"' not in bloque_estilo(todo_apa, "Heading_20_3"):
            detalles84.append("APA: Heading 3 sin cursiva")
        if 'fo:font-style="normal"' not in bloque_estilo(todo_apa, "Heading_20_4"):
            detalles84.append("APA: Heading 4 con cursiva heredada")
        for fijo in ("7 de diciembre de 2026", "Copia legible del DNI", "delego las facultades generales"):
            if fijo in todo_jud:
                detalles84.append("Judicial: texto fijo presente: %s" % fijo)
        ok(not detalles84, "V84", "Contenido .ott: interlineado 150%, sin estilos ajenos ni textos fijos",
           "; ".join(detalles84[:4]))
    except Exception as e:
        res("FAIL", "V84", "Contenido .ott: interlineado 150%, sin estilos ajenos ni textos fijos", e)

    # V85 caches .pack de las plantillas presentes (sin ellas el primer arranque las reconstruye)
    faltan_pack = []
    for _archivo in (PLANTILLA_AQ, "Dark Castle.ott", "Trabajo académico APA 7.ott", "Manuscrito literario.ott", "Escrito judicial.ott"):
        _pack = os.path.join(user, "pack", "template", os.path.splitext(_archivo)[0] + ".pack")
        if not (os.path.exists(_pack) and os.path.getsize(_pack) > 0):
            faltan_pack.append(_archivo)
    ok(not faltan_pack, "V85", "Caches .pack de las plantillas presentes (incl. %s)" % PLANTILLA_AQ, ", ".join(faltan_pack))

    # V86 autotextos de escritura (finsep/notasesc/findoc) en el grupo mytexts
    try:
        _atc86 = lo.servicio(ctx, "com.sun.star.text.AutoTextContainer")
        _nombres86 = [n for n in _atc86.ElementNames if n.startswith("mytexts")]
        _grupo86 = _atc86.getByName(_nombres86[0]) if _nombres86 else None
        _faltan86 = [x for x in ("finsep", "notasesc", "findoc") if _grupo86 is None or not _grupo86.hasByName(x)]
        ok(not _faltan86, "V86", "Autotextos de escritura (finsep/notasesc/findoc) en mytexts", ", ".join(_faltan86))
    except Exception as e:
        res("FAIL", "V86", "Autotextos de escritura (finsep/notasesc/findoc) en mytexts", e)

    # V87 overlay del contador flotante instalado identico al fuente
    try:
        _ruta_ov87 = os.path.join(user, "Scripts", "python", "contador_overlay.py")
        _fuente87 = os.path.join(PROYECTO, "mejoras", "contador_overlay.py")
        _huella87 = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
        ok(os.path.exists(_ruta_ov87) and _huella87(_ruta_ov87) == _huella87(_fuente87),
           "V87", "contador_overlay.py instalado coincide con el fuente",
           "instalado=%s" % (_ruta_ov87 if os.path.exists(_ruta_ov87) else "falta"))
    except Exception as e:
        res("FAIL", "V87", "contador_overlay.py instalado coincide con el fuente", e)

    # V90 guardian anti-actualizaciones instalado identico al fuente (ui_guard + manifiesto)
    try:
        _huella90 = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
        _ok90 = True
        _det90 = []
        for _f90 in ("gdocs_sync.py", "ui_guard.py", "ui_manifest.json", "aquarius_theme.json",
                     "herramientas_prosa.py", "estudio_temas.py", "auditor_prosa_ui.py"):
            _r90 = os.path.join(user, "Scripts", "python", _f90)
            _s90 = os.path.join(PROYECTO, "mejoras", _f90)
            if not os.path.exists(_r90) or _huella90(_r90) != _huella90(_s90):
                _ok90 = False
                _det90.append("%s difiere o falta" % _f90)
        ok(_ok90, "V90", "Modulos Powerhouse y manifiestos instalados coinciden con el fuente",
           "; ".join(_det90))
    except Exception as e:
        res("FAIL", "V90", "Modulos Powerhouse y manifiestos instalados coinciden con el fuente", e)

    # V94 ganchos de ciclo de vida y autolanzador HUD/Google Docs Sync en ApplicationEvents
    try:
        _cfg_ev94 = lo.config(ctx, "/org.openoffice.Office.Events/ApplicationEvents/Bindings")
        _esperados94 = {
            "OnViewCreated": "aquarius_eventos.py$evento_vista_creada",
            "OnFocus": "aquarius_eventos.py$evento_foco_vista",
            "OnSaveDone": "motor_escritura.py$evento_documento_guardado",
            "OnSaveAsDone": "motor_escritura.py$evento_documento_guardado",
        }
        _mal94 = []
        for _ev94, _fn94 in _esperados94.items():
            if not _cfg_ev94.hasByName(_ev94):
                _mal94.append("%s falta" % _ev94)
            else:
                _u94 = str(getattr(_cfg_ev94.getByName(_ev94), "BindingURL", "") or "")
                if _fn94 not in _u94:
                    _mal94.append("%s=%s" % (_ev94, _u94))
        ok(not _mal94, "V94", "ApplicationEvents/Bindings conectados a HUD y Google Docs Sync", "; ".join(_mal94))
    except Exception as e:
        res("FAIL", "V94", "ApplicationEvents/Bindings conectados a HUD y Google Docs Sync", e)

    # V91 (F3.1 + Powerhouse): esquema activo + esquemas rescatados AQUARIUS/Dark Castle preservados en XCU
    try:
        _x91 = open(xcu, encoding="utf-8", errors="replace").read()
        _esq_check = ESQUEMA_AQ if _ws_v.get("_implicito") else _tema_v["scheme_name"]
        _pal_check = TEMA_AQ["palette"] if _ws_v.get("_implicito") else _tema_v["palette"]
        _mal91 = _paleta_mal_desde_xcu(_x91, _esq_check, _pal_check)
        _mal_aq = _paleta_mal_desde_xcu(_x91, ESQUEMA_AQ, TEMA_AQ["palette"])
        if _mal_aq:
            _mal91.extend("rescatado:" + m for m in _mal_aq[:2])
        ok(not _mal91, "V91", "XCU: esquema activo %s == JSON y AQUARIUS preservado" % _esq_check,
           "; ".join(_mal91[:6]))
    except Exception as e:
        res("FAIL", "V91", "XCU: esquema activo == JSON y AQUARIUS preservado", e)

    # V92 (F3.1): estilos de la plantilla por defecto == template_styles del JSON
    try:
        _sec92 = _plantilla_activa(_ws_v)
        _est92 = _sec92["template_styles"]
        _dec92 = lambda h: int(h.lstrip("#"), 16)
        doc92 = lo.abrir_oculto(ctx, url_plantilla, lo.pv("AsTemplate", True))
        try:
            _para92 = doc92.StyleFamilies.getByName("ParagraphStyles")
            _chars92 = doc92.StyleFamilies.getByName("CharacterStyles")
            _bien92 = (_para92.getByName("Heading 1").CharColor == _dec92(_est92["Heading1"])
                       and _para92.getByName("Heading 2").CharColor == _dec92(_est92["Heading2_6"])
                       and _para92.getByName("Title").CharColor == _dec92(_est92["Title"])
                       and _chars92.getByName("Strong Emphasis").CharColor == _dec92(_est92["StrongEmphasis"])
                       and _chars92.getByName("Internet link").CharColor == _dec92(_est92["InternetLink"])
                       and _para92.getByName("Nota de escena").CharColor == _dec92(_est92["NotaDeEscena"])
                       and _para92.getByName("Standard").CharFontName == _sec92.get("fuente", "Segoe UI")
                       and _para92.getByName("Standard").CharHeight == 12)
        finally:
            doc92.close(True)
        ok(_bien92, "V92", "Estilos de %s == template_styles del JSON (H1/H2/enfasis/enlace/nota, Segoe UI 12)" % PLANTILLA_AQ,
           "algun estilo difiere del JSON")
    except Exception as e:
        res("FAIL", "V92", "Estilos de %s == template_styles del JSON" % PLANTILLA_AQ, e)

    # V60-V64 idioma
    lsm = lo.servicio(ctx, "com.sun.star.linguistic2.LinguServiceManager")
    sp = lsm.getSpellChecker()
    valida, invalida = es_valida(sp, "sótano"), not es_valida(sp, "sotano")
    sinon = lsm.getThesaurus().queryMeanings("casa", PE, ())
    ok(valida and invalida and len(sinon) > 0, "V60", "Ortografia es-PE y sinonimos",
       "sotano valida=%s, sotano invalida=%s, significados de casa=%d" % (valida, invalida, len(sinon)))

    if not gate_dice(gate, "G4"):
        res("OMITIDO", "V61", "Nombres propios aprobados validos", "G4 sin respuesta o no")
    else:
        malas = [f["palabra"] for f in leer_csv("nombres-propios.csv") if not es_valida(sp, f["palabra"])]
        ok(not malas, "V61", "Nombres propios aprobados validos", ", ".join(malas[:10]))

    if not gate_dice(gate, "G3"):
        res("OMITIDO", "V62", "Tildes aprobadas en la autocorreccion", "G3 sin respuesta o no")
    else:
        archivos = sorted(glob.glob(os.path.join(user, "autocorr", "acor_es*.dat")))
        pares = set()
        for archivo in archivos:
            with zipfile.ZipFile(archivo) as z:
                dl = xml.dom.minidom.parseString(z.read("DocumentList.xml"))
            for b in dl.getElementsByTagName("block-list:block"):
                pares.add((b.getAttribute("block-list:abbreviated-name"), b.getAttribute("block-list:name")))
        faltan = [f["incorrecta"] for f in leer_csv("tildes.csv") if (f["incorrecta"], f["correcta"]) not in pares]
        ok(archivos and not faltan, "V62", "Tildes aprobadas en %s" % ", ".join(os.path.basename(x) for x in archivos),
           "sin archivo acor_es*.dat" if not archivos else "faltan: " + ", ".join(faltan[:10]))

    if not gate_dice(gate, "G5"):
        res("OMITIDO", "V63", "Autotextos legales aprobados", "G5 sin respuesta o no")
    else:
        atc = lo.servicio(ctx, "com.sun.star.text.AutoTextContainer")
        grupos = [n for n in atc.ElementNames if n.startswith("mytexts")]
        grupo = atc.getByName(grupos[0]) if grupos else None
        faltan = [f["abreviatura"] for f in leer_csv("frases-legales.csv") if not (grupo and grupo.hasByName(f["abreviatura"]))]
        ok(grupo is not None and not faltan, "V63", "Autotextos legales aprobados en %s" % (grupos[:1] or "mytexts"),
           "faltan: " + ", ".join(faltan[:10]))

    g6 = gate.get("G6")
    if g6 not in ("b", "c"):
        res("OMITIDO", "V64", "LanguageTool configurado", "G6 = %s" % (g6 or "sin respuesta"))
    else:
        lt = lo.config(ctx, "/org.openoffice.Office.Linguistic/GrammarChecking/LanguageTool")
        url = {"b": "http://localhost:8081/v2", "c": "https://api.languagetool.org/v2"}[g6]
        ok(lt.getByName("BaseURL") == url and lt.getByName("IsEnabled"), "V64", "LanguageTool en %s" % url,
           "BaseURL=%r IsEnabled=%r" % (lt.getByName("BaseURL"), lt.getByName("IsEnabled")))

    # V70-V71 apariencia
    if not gate_dice(gate, "G9"):
        res("OMITIDO", "V70", "Contraste WCAG sin pares bajos", "G9 sin respuesta o no")
    else:
        r = subprocess.run(["python", os.path.join(AQUI, "contraste.py"), "--xcu", xcu],
                           capture_output=True, text=True, errors="replace")
        ok(r.returncode == 0, "V70", "Contraste WCAG sin pares bajos (contraste.py)", "pares bajos: %d" % r.returncode)
    if not gate_dice(gate, "G10"):
        res("OMITIDO", "V71", "Dialogos de LibreOffice (oscuros)", "G10 sin respuesta o no")
    else:
        v = lo.leer(ctx, "/org.openoffice.Office.Common/Misc", "UseSystemFileDialog")
        ok(v is False, "V71", "UseSystemFileDialog = False (G10)", "actual: %r" % (v,))

    # V80 evidencia de la Fase 2
    ok(os.path.exists(os.path.join(PROYECTO, "evidencias", "fidelidad-obsidian.md")), "V80",
       "evidencias\\fidelidad-obsidian.md existe", "no existe")


if __name__ == "__main__":
    sys.exit(main())
