# T4.8 (v3): instala la biblioteca Basic "Escritura", el motor Python "motor_escritura.py" en user\Scripts\python,
# sus 11 atajos libres, el menu "Escritura" y (G8) la barra "Escritura".
# Python de LibreOffice:
#   D:\LibreOffice\program\python.exe mejoras\instalar_escritura.py --perfil clon|real|file:///... [--pipe loinstalar]
#       [--boveda D:\OBsid\Boveda\Escritura] [--datos D:\Claude\libreoffice-dark-castle\datos]
#       [--gate datos\gate.json] [--barra] [--forzar] [--desinstalar]
import argparse, json, os, shutil, sys
import xml.etree.ElementTree as ET
try:
    import uno
    from com.sun.star.awt import KeyEvent
except Exception:
    uno = None
    KeyEvent = None

AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(PROYECTO, "herramientas"))
try:
    import lo  # noqa: E402
except Exception:
    lo = None
# F2.2: la barra podada se genera desde ui_manifest.json via ui_guard, importado desde mejoras\
# (fuente junto a este instalador), NO desde la copia en Scripts\python del perfil: esa copia la
# escribe instalar_motor_py mas abajo, asi que importarla aqui usaria una version posiblemente
# vieja hasta ese copiado. La fuente en mejoras es la autoridad y siempre esta presente al
# ejecutar el instalador.
import ui_guard  # noqa: E402
import respaldos_aquarius  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

MODULO = "com.sun.star.text.TextDocument"
MENU_ID = "vnd.openoffice.org:CustomMenuEscritura"
MENU_URL = "private:resource/menubar/menubar"
BARRA_URL = "private:resource/toolbar/custom_toolbar_escritura"
VENTANAS = "/org.openoffice.Office.UI.WriterWindowState/UIElements/States"
MOTOR_PY = "motor_escritura.py"
S, C, A = 1, 2, 4  # Shift, Ctrl (MOD1), Alt (MOD2)

ATAJOS = [  # 8 originales de T4.8 + 3 literarios + contador + Paleta Powerhouse (Ctrl+Alt+A)
    ("ModoConcentracion", "F", S | C | A),
    ("SprintDeEscritura", "S", S | C | A),
    ("ExportarAObsidian", "M", S | C | A),
    ("AbrirNotaDeObsidian", "O", S | C | A),
    ("ExportarPDFParaImprimir", "P", S | C | A),
    ("AlternarTema", "T", S | C | A),
    ("AyudaEscritura", "H", S | C | A),
    ("InsertarRaya", "SUBTRACT", C | A),
    ("NormalizarTipografia", "D", S | C | A),
    ("AnalizarProsa", "A", S | C | A),
    ("InsertarSeparadorEscena", "E", S | C | A),
    ("AlternarContador", "C", S | C | A),
    ("AbrirPaletaComandos", "A", C | A),
    ("SincronizarGoogleDocs", "G", S | C | A),
]


def entradas_menu(g7):
    # F3.3 + Powerhouse v2: arbol agrupado (espejo de ui_manifest.json: menubar_arbol).
    plantillas = [("NuevoTrabajoAPA", "~Nuevo trabajo APA 7…")]
    if "a" in g7:
        plantillas.append(("NuevoManuscrito", "Nuevo manus~crito literario…"))
    if "b" in g7:
        plantillas.append(("NuevoEscritoJudicial", "Nuevo escrito ~judicial…"))
    return [
        ("ModoConcentracion", "~Modo concentración (Ctrl+Alt+Shift+F)"),
        ("SprintDeEscritura", "~Sprint de escritura: iniciar o terminar"),
        ("NormalizarTipografia", "Normalizar ~diálogos y tipografía RAE"),
        ("AnalizarProsa", "R~adiografía y auditoría de prosa…"),
        ("ElegirTipografia", "Elegir ti~pografía del documento…"),
        ("ExportarAObsidian", "E~xportar a Obsidian (Markdown fiel)"),
        None,
        ("_submenu", "vnd.openoffice.org:CustomSubmenuEscrituraSprints", "Sprints ~y estadísticas", [
            ("EstadisticasSprints", "Estadísticas y racha de sprints…"),
            ("ConfigurarMetaDiaria", "Configurar meta diaria de palabras…"),
            ("AbrirPanelEstadisticasCalc", "Abrir panel de estadísticas en Calc"),
        ]),
        ("_submenu", "vnd.openoffice.org:CustomSubmenuEscrituraRevision", "Re~visión", [
            ("AbrirAuditorProsa", "Abrir ~auditor de prosa…"),
            ("PulirDialogosConfigurable", "Pulir ~diálogos (— / «» / “”)"),
            ("GuardarSnapshotDoc", "Guardar ~snapshot y diff…"),
            ("LeerEnVoz", "Leer en voz alta (Play / Stop)"),
            ("CortarADescartes", "Cortar a descartes (Scrapbook)"),
            ("RestablecerTintaAutomatica", "Restablecer ~tinta automática"),
            ("RevisarTesisUNFV", "Revisar tesis UNFV (~gate del asesor)…"),
        ]),
        ("_submenu", "vnd.openoffice.org:CustomSubmenuEscrituraDocumento", "Document~o", [
            ("AlternarLienzoContinuo", "~Lienzo continuo (ocultar saltos de página)"),
            ("AlternarColumna", "Columna centrada (ancho de lectura)"),
            ("Inmersivo", "~Inmersivo (concentración + lienzo continuo)"),
            ("AlternarContador", "Contador flotante de palabras (Ctrl+Alt+Shift+C)"),
            None,
            ("InsertarSeparadorEscena", "Insertar separador de ~escena (* * *)"),
            ("InsertarRaya", "Insertar raya de diálogo —"),
        ]),
        ("_submenu", "vnd.openoffice.org:CustomSubmenuEscrituraExportar", "~Exportar", [
            ("AbrirNotaDeObsidian", "~Abrir nota de Obsidian…"),
            ("ExportarLimpioEditorial", "Exportar ~limpio (AO3 / MD / DOCX)…"),
            ("ExportarPDFParaImprimir", "PDF limpio para imprimir"),
            ("ExportarManuscrito", "PDF manuscrito para enviar"),
            ("ExportarAEPUB", "Exportar a EPU~B (Lunaria / Calibre)…"),
            None,
            ("SincronizarGoogleDocs", "~Sincronizar con Google Docs (Ctrl+Alt+Shift+G)"),
            ("AbrirGoogleDocsGestor", "Gestor de ~Google Docs…"),
        ]),
        ("_submenu", "vnd.openoffice.org:CustomSubmenuEscrituraPlantillas", "Plant~illas", plantillas),
        None,
        ("_submenu", "vnd.openoffice.org:CustomSubmenuEscrituraAquarius", "A~QUARIUS", [
            ("AbrirPaletaComandos", "~Paleta de comandos (Ctrl+Alt+A)"),
            ("AbrirEstudioVisual", "~Estudio visual y página…"),
            ("AlternarTema", "Tema claro u ~oscuro"),
            ("VerificarRepararUI", "~Verificar / Reparar UI AQUARIUS…"),
            ("AyudaEscritura", "A~yuda de Escritura"),
        ]),
    ]


BARRA = [  # (comando, etiqueta); compacta y enfocada en lo que se usa al escribir y revisar
    (".uno:Sidebar", "Panel lateral"),
    ("ModoConcentracion", "Concentración"),
    ("SprintDeEscritura", "Sprint"),
    ("NormalizarTipografia", "Pulir diálogos"),
    ("AnalizarProsa", "Prosa"),
    ("ElegirTipografia", "Tipografía"),
    ("InsertarSeparadorEscena", "* * *"),
    ("ExportarAObsidian", "A Obsidian"),
    ("ExportarPDFParaImprimir", "PDF impresión"),
    (".uno:Navigator", "Navegador"),
]


def tecla(nombre, mods):
    k = KeyEvent()
    k.KeyCode = uno.getConstantByName("com.sun.star.awt.Key." + nombre)
    k.Modifiers = mods
    return k


def comando(mgr, k):
    try:
        return mgr.getCommandByKeyEvent(k)
    except Exception:
        return ""


NUESTRAS_URLS = set()


def es_nuestro(cmd):
    if cmd.startswith("vnd.sun.star.script:Escritura.Escritura."):
        return True
    if not NUESTRAS_URLS:
        NUESTRAS_URLS.update(lo.url_macro(m) for m, _, _ in ATAJOS)
    return cmd in NUESTRAS_URLS


def item(props):
    return uno.Any("[]com.sun.star.beans.PropertyValue", tuple(lo.pv(n, v) for n, v in props))


def comando_de(nombre):
    return nombre if nombre.startswith(".uno:") else lo.url_macro(nombre)


def _insertar_entradas(contenedor, entradas, ctx, fabrica):
    """F3.3: inserta entradas_menu (anidado) en un contenedor UNO. Cada submenu usa un
    contenedor RECIEN creado por `fabrica` (el objeto de ajustes del menubar, igual que el
    contenedor raiz): el contenedor ya creado NO expone createInstanceWithContext (sonda
    F3.3 en clon: solo XIndexContainer; ServiceManager tampoco crea el servicio). Jamas se
    rellena un ItemDescriptorContainer leido del perfil, para que la reinstalacion sea
    idempotente. Tipo 1 = separador; tipo 0 = hoja o submenu."""
    for e in entradas:
        if e is None:
            props = [("Type", 1)]
        elif e[0] == "_submenu":
            hijo = fabrica.createInstanceWithContext(ctx)
            _insertar_entradas(hijo, e[3], ctx, fabrica)
            props = [("CommandURL", e[1]), ("Label", e[2]), ("Type", 0), ("ItemDescriptorContainer", hijo)]
        else:
            props = [("CommandURL", lo.url_macro(e[0])), ("Label", e[1]), ("Type", 0), ("Style", 0)]
        uno.invoke(contenedor, "insertByIndex", (contenedor.getCount(), item(props)))


def quitar_menu(barra):
    quitados = 0
    for i in range(barra.getCount() - 1, -1, -1):
        if {p.Name: p.Value for p in barra.getByIndex(i)}.get("CommandURL") == MENU_ID:
            barra.removeByIndex(i)
            quitados += 1
    return quitados


def dir_scripts_usuario(user_dir):
    return os.path.join(user_dir, "Scripts", "python")


def ruta_motor_usuario(user_dir):
    """Motor real: en Scripts/python/pythonpath para importarse con su .pyc precompilado."""
    return os.path.join(dir_scripts_usuario(user_dir), "pythonpath", MOTOR_PY)


def ruta_puente_usuario(user_dir):
    """Puente liviano que conserva las URLs motor_escritura.py$<funcion> de Basic, menus y pruebas."""
    return os.path.join(dir_scripts_usuario(user_dir), MOTOR_PY)


# Fuente del puente en mejoras (se instala con el nombre MOTOR_PY) y modulo de ganchos de arranque.
PUENTE_PY = "motor_escritura_puente.py"
EVENTOS_PY = "aquarius_eventos.py"

# Modulos que el motor importa en proceso con _importar_modulo_local: tambien llevan .pyc.
_PRECOMPILAR_EXTRAS = ("gdocs_sync.py", "ui_guard.py", "herramientas_prosa.py", "estudio_temas.py")


def precompilar_pyc(ruta_py):
    """Deja el .pyc junto a `ruta_py` (carpeta __pycache__, etiqueta del Python de LibreOffice).

    LibreOffice corre su Python con dont_write_bytecode=True: nunca crea el .pyc por su cuenta,
    pero si lo usa si existe. Se valida por hash del fuente (CHECKED_HASH), asi que es identico
    en cada instalacion (idempotente) y, si el fuente cambia sin reinstalar, Python lo ignora y
    compila en memoria como antes."""
    import importlib.util
    import py_compile
    return py_compile.compile(
        ruta_py, cfile=importlib.util.cache_from_source(ruta_py), doraise=True,
        invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)


_EXTRAS_PYTHON = (
    "contador_overlay.py",
    "gdocs_sync.py",
    "ui_guard.py",
    "ui_manifest.json",
    "aquarius_theme.json",
    "herramientas_prosa.py",
    "estudio_temas.py",
    "auditor_prosa_ui.py",
)

EVENTOS_APLICACION = (
    ("OnViewCreated", "vnd.sun.star.script:aquarius_eventos.py$evento_vista_creada?language=Python&location=user"),
    ("OnFocus", "vnd.sun.star.script:aquarius_eventos.py$evento_foco_vista?language=Python&location=user"),
    ("OnSaveDone", "vnd.sun.star.script:motor_escritura.py$evento_documento_guardado?language=Python&location=user"),
    ("OnSaveAsDone", "vnd.sun.star.script:motor_escritura.py$evento_documento_guardado?language=Python&location=user"),
)


def instalar_motor_py(user_dir, boveda_dir="", datos_dir=""):
    scripts = dir_scripts_usuario(user_dir)
    destino = ruta_motor_usuario(user_dir)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    shutil.copyfile(os.path.join(AQUI, MOTOR_PY), destino)
    # El puente reemplaza al motor completo que antes vivia en Scripts\python.
    shutil.copyfile(os.path.join(AQUI, PUENTE_PY), ruta_puente_usuario(user_dir))
    shutil.copyfile(os.path.join(AQUI, EVENTOS_PY), os.path.join(scripts, EVENTOS_PY))
    for extra in _EXTRAS_PYTHON:
        origen = os.path.join(AQUI, extra)
        if os.path.exists(origen):
            shutil.copyfile(origen, os.path.join(scripts, extra))
    # Caches de instalaciones anteriores (el motor completo en Scripts\python) ya no sirven.
    shutil.rmtree(os.path.join(scripts, "__pycache__"), ignore_errors=True)
    shutil.rmtree(os.path.join(os.path.dirname(destino), "__pycache__"), ignore_errors=True)
    for ruta_py in [destino] + [os.path.join(scripts, x) for x in _PRECOMPILAR_EXTRAS]:
        if os.path.exists(ruta_py):
            try:
                precompilar_pyc(ruta_py)
            except Exception as e_pyc:
                # Sin .pyc todo funciona igual, solo compila en memoria al cargar.
                print("AVISO no se pudo precompilar %s: %s" % (os.path.basename(ruta_py), e_pyc))
    if boveda_dir or datos_dir:
        rutas_cfg = os.path.join(scripts, "aquarius_paths.json")
        with open(rutas_cfg, "w", encoding="utf-8") as f:
            json.dump({"boveda_dir": boveda_dir, "datos_dir": datos_dir}, f, ensure_ascii=False, indent=2)
    return destino


def desinstalar_motor_py(user_dir):
    scripts = dir_scripts_usuario(user_dir)
    destino = ruta_motor_usuario(user_dir)
    pythonpath = os.path.dirname(destino)
    quitado = False
    for ruta in (destino, ruta_puente_usuario(user_dir)):
        if os.path.exists(ruta):
            os.remove(ruta)
            quitado = True
    for extra in (EVENTOS_PY, *_EXTRAS_PYTHON, "aquarius_paths.json"):
        ruta_extra = os.path.join(scripts, extra)
        if os.path.exists(ruta_extra):
            os.remove(ruta_extra)
    for pycache in (os.path.join(pythonpath, "__pycache__"), os.path.join(scripts, "__pycache__")):
        if os.path.isdir(pycache):
            shutil.rmtree(pycache, ignore_errors=True)
    # Si las carpetas pythonpath, Scripts\python y Scripts quedaron vacías, limpiarlas para que -Parcial sea exacto
    for d in (pythonpath, scripts, os.path.dirname(scripts)):
        try:
            if os.path.isdir(d) and not os.listdir(d):
                os.rmdir(d)
        except Exception:
            pass
    return quitado


def _ruta_pack_standardbar(user_dir, man):
    return os.path.join(user_dir, "pack", man["standardbar_rel"].replace("/", os.sep))


def _retirar_pack_standardbar(user_dir, man):
    # Retirar la cache .pack es oportunista (como en ui_guard.reparar): si no se puede, LibreOffice
    # releera el XML nuevo al detectar su fecha; el XML en si se escribe sin red de seguridad.
    try:
        pack = _ruta_pack_standardbar(user_dir, man)
        if os.path.exists(pack):
            os.remove(pack)
    except Exception:
        pass


def escribir_standardbar(user_dir):
    """Escribe la barra estandar podada desde el manifiesto (ui_guard) y retira su cache .pack.
    Genera exactamente los mismos bytes que reparar-ui (F2.2). Escritura ATOMICA como en
    ui_guard (DEUDA A5): tmp + fsync + validar XML + os.replace, para que un corte a mitad
    no deje un standardbar.xml truncado. Devuelve la ruta escrita."""
    man = ui_guard.cargar_manifest()
    ruta = os.path.join(user_dir, man["standardbar_rel"].replace("/", os.sep))
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + ".ui-guard-tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(ui_guard.generar_standardbar_xml(man))
        f.flush()
        os.fsync(f.fileno())
    ET.parse(tmp)  # validar antes de reemplazar (mismo patron que ui_guard.reparar)
    os.replace(tmp, ruta)
    _retirar_pack_standardbar(user_dir, man)
    return ruta


def borrar_standardbar(user_dir):
    """Quita la barra podada del perfil (vuelve la de fabrica) y su cache .pack.
    DEUDA A4: si el XML no se puede borrar se eleva nombrando la ruta (nunca se traga en
    silencio: decir «barra quitada» con el XML presente seria falso); la cache .pack sigue
    siendo oportunista (_retirar_pack_standardbar)."""
    man = ui_guard.cargar_manifest()
    ruta = os.path.join(user_dir, man["standardbar_rel"].replace("/", os.sep))
    if os.path.exists(ruta):
        try:
            os.remove(ruta)
        except OSError as e:
            raise RuntimeError("no se pudo borrar la barra podada XML %s: %s" % (ruta, e)) from e
    _retirar_pack_standardbar(user_dir, man)


# Valores de fábrica de los estados que el instalador fija con la barra podada (G8). Medidos en el
# perfil original del usuario (respaldos\perfil-20261205-0321): standardbar visible y acoplada,
# textobjectbar (Formato) visible y contextual; formattingobjectbar no figura (oculta por defecto) y
# el lateral se muestra por defecto en Writer. Los nodos de configuración no admiten volver a
# fábrica (sin XPropertyState, sonda v36), así que se escriben estos valores.
ESTADOS_FABRICA = (
    ("private:resource/toolbar/standardbar", (("Visible", True), ("Docked", True))),
    ("private:resource/toolbar/textobjectbar", (("Visible", True), ("ContextSensitive", True))),
    ("private:resource/toolbar/formattingobjectbar", (("Visible", False),)),
    ("private:resource/sidebar/sidebar", (("Visible", True),)),
)


def _aplicar_estados(estados, deseados, crear_si_falta):
    """Aplica [(url, ((prop, valor), ...)), ...] sobre el nodo de configuracion `estados`.

    Reune TODOS los fallos (hasByName/insertByName/getByName/setPropertyValue/commitChanges) como
    textos con nombre, sin detenerse en el primero, e intenta el commit final siempre. Devuelve
    (n_escritas, fallos). Con crear_si_falta=False (restaurar fabrica), un nodo ausente no es fallo:
    sin nodo propio ya rige el valor de fabrica; con True se crea el nodo antes de escribir."""
    fallos = []
    n = 0
    for url, props in deseados:
        try:
            existe = estados.hasByName(url)
        except Exception as e:
            fallos.append("%s (hasByName): %s" % (url, e))
            continue
        if not existe:
            if not crear_si_falta:
                continue
            try:
                estados.insertByName(url, estados.createInstance())
            except Exception as e:
                fallos.append("%s (insertByName): %s" % (url, e))
                continue
        try:
            nodo = estados.getByName(url)
        except Exception as e:
            fallos.append("%s (getByName): %s" % (url, e))
            continue
        for prop, valor in props:
            try:
                nodo.setPropertyValue(prop, valor)
                n += 1
            except Exception as e:
                fallos.append("%s.%s: %s" % (url, prop, e))
    try:
        estados.commitChanges()
    except Exception as e:
        fallos.append("commitChanges: %s" % e)
    return n, fallos


def exigir_estados_aplicados(fallos, contexto):
    """Eleva los fallos reunidos: sin esta llamada superada no se informa de instalacion correcta."""
    if fallos:
        raise SystemExit("No se pudieron aplicar los estados de ventana requeridos (%s): %s"
                         % (contexto, "; ".join(fallos)))


def _store_y_exigir(cfg, fallos, contexto):
    """DEUDA A1: cfg.store() PRIMERO (persiste el exito parcial: atajos, menu y estados ya
    escritos) y despues exigir. Antes, si exigir elevaba, el store del final nunca corria y
    lo ya aplicado se perdia en silencio al cerrar la sesion."""
    if cfg is not None:
        cfg.store()
    exigir_estados_aplicados(fallos, contexto)


def restaurar_estados_ventana(ctx, cfg=None):
    """Devuelve barras y lateral de Writer a su estado de fábrica (desinstalar o G8 = no). Devuelve
    cuántas propiedades escribió. F2.2: una escritura requerida que falla reune su nombre y eleva
    SystemExit al final (no se informa de una fabrica repuesta que no se escribio); un nodo ausente
    no es fallo, porque sin nodo propio ya rige el valor de fabrica.
    DEUDA A1: si se pasa cfg, se almacena (finally) aunque exigir eleve: el exito parcial persiste."""
    estados = lo.config(ctx, VENTANAS, escribir=True)
    n, fallos = _aplicar_estados(estados, ESTADOS_FABRICA, crear_si_falta=False)
    try:
        exigir_estados_aplicados(fallos, "restaurar estados de fabrica")
    finally:
        if cfg is not None:
            cfg.store()
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", default="clon")
    ap.add_argument("--pipe", default="loinstalar")
    ap.add_argument("--boveda", default=r"D:\OBsid\Boveda\Escritura")
    ap.add_argument("--datos", default=os.path.join(PROYECTO, "datos"))
    ap.add_argument("--gate", default=os.path.join(PROYECTO, "datos", "gate.json"))
    ap.add_argument("--barra", action="store_true", help="instala la barra Escritura (G8)")
    ap.add_argument("--espacio", choices=ui_guard.ESPACIOS_VALIDOS, default=None,
                    help="espacio de trabajo inicial (defecto: word)")
    ap.add_argument("--tema", default=None, help="tema inicial (defecto: word_gris_oscuro)")
    ap.add_argument("--forzar", action="store_true", help="reemplaza atajos ocupados por otros comandos")
    ap.add_argument("--desinstalar", action="store_true")
    ap.add_argument("--listar-respaldos", action="store_true",
                    help="lista los respaldos persistentes en %%LOCALAPPDATA%%\\Aquarius\\backups")
    ap.add_argument("--restaurar", default=None, metavar="OBJETIVO",
                    help="restaura 'ultimo' o un <id> de respaldo exigiendo SOFFICE_CLOSED=True")
    ap.add_argument("--backups-dir", default=None,
                    help="directorio de respaldos persistentes (override para pruebas)")
    ap.add_argument("--sin-respaldo", action="store_true",
                    help="omite el respaldo automatico previo en %%LOCALAPPDATA%%\\Aquarius\\backups")
    a = ap.parse_args()

    if a.listar_respaldos:
        lista = respaldos_aquarius.listar_respaldos(backups_dir=a.backups_dir)
        if not lista:
            print("Sin respaldos en %s" % respaldos_aquarius.dir_respaldos_persistentes(a.backups_dir))
            return 0
        print("Respaldos en %s (%d):" % (respaldos_aquarius.dir_respaldos_persistentes(a.backups_dir), len(lista)))
        for e in lista:
            est = "OK" if e.get("valido") else ("CORRUPTO: " + str(e.get("estado")))
            print("  %s | %s | LO=%s | %s/%s | %s B | %s" % (
                e.get("id"), e.get("timestamp_iso", "?"), e.get("soffice_version", "?"),
                e.get("workspace", "?"), e.get("theme", "?"), e.get("bytes", "?"), est))
        return 0

    def _resolver_user_dir(perfil_arg):
        if lo is not None:
            return lo.carpeta_user(perfil_arg)
        if perfil_arg in ("real", "clon"):
            return ui_guard.resolver_perfil(perfil_arg)
        p_norm = perfil_arg
        if p_norm.lower().startswith("file:///"):
            from urllib.parse import unquote
            p_norm = unquote(p_norm[8:]).replace("/", os.sep)
        return os.path.join(p_norm, "user") if os.path.basename(p_norm).lower() != "user" else p_norm

    if a.restaurar:
        user_dir_r = _resolver_user_dir(a.perfil)
        try:
            r_rest = respaldos_aquarius.restaurar_respaldo(
                user_dir_r, objetivo=a.restaurar, backups_dir=a.backups_dir
            )
        except Exception as exc:
            print("ERROR al restaurar: %s" % exc)
            return 2
        print("Restaurado respaldo %s en %s (%d B, sha256=%s, derivas_post=%d)" % (
            r_rest["id"], user_dir_r, r_rest["bytes"], r_rest["sha256"][:16], r_rest["derivas"]))
        return 0 if r_rest["derivas"] == 0 else 1

    if uno is None or lo is None:
        raise SystemExit("Instalar/desinstalar requiere el Python de LibreOffice (D:\\LibreOffice\\program\\python.exe).")

    gate = {}
    if os.path.exists(a.gate):
        with open(a.gate, encoding="utf-8-sig") as f:
            gate = json.load(f)
    g7 = gate.get("G7") or []
    g7 = g7 if isinstance(g7, list) else [g7]
    con_barra = a.barra or bool(gate.get("G8"))
    user_dir = lo.carpeta_user(a.perfil)
    a.boveda = os.path.normpath(a.boveda).rstrip("\\")
    a.datos = os.path.normpath(a.datos).rstrip("\\")
    if not a.desinstalar and not os.path.isdir(a.boveda):
        print("AVISO: la carpeta de la boveda no existe (%s); Abrir/Exportar Obsidian fallara hasta que exista." % a.boveda)

    # Respaldo persistente automatico antes de modificar el perfil real (o si --backups-dir fue indicado)
    if (not a.desinstalar and not a.sin_respaldo
            and (a.perfil == "real" or a.backups_dir is not None)
            and os.path.isfile(os.path.join(user_dir, "registrymodifications.xcu"))):
        man_bk = respaldos_aquarius.crear_respaldo(
            user_dir, backups_dir=a.backups_dir, etiqueta="pre-instalar-" + str(a.perfil)
        )
        print("respaldo persistente creado: %s (LO=%s, sha256=%s)" % (
            man_bk["id"], man_bk["soffice_version"], man_bk["sha256"][:16]))

    with lo.Sesion(a.perfil, a.pipe) as ctx:
        cfg = lo.servicio(ctx, "com.sun.star.ui.ModuleUIConfigurationManagerSupplier").getUIConfigurationManager(MODULO)
        atajos = cfg.getShortCutManager()
        globales = lo.servicio(ctx, "com.sun.star.ui.GlobalAcceleratorConfiguration")
        libs = lo.servicio(ctx, "com.sun.star.script.ApplicationScriptLibraryContainer")
        barra_menu = cfg.getSettings(MENU_URL, True)

        if a.desinstalar:
            # Primero atajos/menú/barra/motor; la biblioteca Basic se quita al final, para no
            # dejar atajos apuntando a macros inexistentes si algo falla a mitad.
            n = 0
            for macro, nombre, mods in ATAJOS:
                k = tecla(nombre, mods)
                if es_nuestro(comando(atajos, k)):
                    atajos.removeKeyEvent(k)
                    n += 1
            atajos.store()
            q = quitar_menu(barra_menu)
            cfg.replaceSettings(MENU_URL, barra_menu)
            if cfg.hasSettings(BARRA_URL):
                cfg.removeSettings(BARRA_URL)
            estados = lo.config(ctx, VENTANAS, escribir=True)
            if estados.hasByName(BARRA_URL):
                estados.removeByName(BARRA_URL)
                estados.commitChanges()
            n_est = restaurar_estados_ventana(ctx, cfg)
            cfg.store()
            m_q = desinstalar_motor_py(user_dir)
            try:
                cfg_ev = lo.config(ctx, "/org.openoffice.Office.Events/ApplicationEvents/Bindings", escribir=True)
                cambio_ev = False
                for ev_nom, _ in EVENTOS_APLICACION:
                    if cfg_ev.hasByName(ev_nom):
                        cur_u = str(getattr(cfg_ev.getByName(ev_nom), "BindingURL", "") or "")
                        if "motor_escritura.py$" in cur_u or (EVENTOS_PY + "$") in cur_u:
                            cfg_ev.removeByName(ev_nom)
                            cambio_ev = True
                if cambio_ev:
                    cfg_ev.commitChanges()
            except Exception:
                pass
            borrar_standardbar(user_dir)
            if libs.hasByName("Escritura"):
                libs.removeLibrary("Escritura")
                libs.storeLibraries()
            print("desinstalado: %d atajos, %d menu(s), barra si estaba, motor_py=%s y biblioteca Escritura" % (n, q, m_q))
            print("estados de ventana de fabrica repuestos (%d propiedades): barra Formato y panel lateral visibles "
                  "(si el lateral no aparece al abrir, activalo una vez en Ver > Barra lateral)" % n_est)
            print("aviso: el acceso directo «Escritura Dark Castle» ejecuta reparar-ui y volveria a podar la interfaz; "
                  "despues de desinstalar abre LibreOffice con su icono normal")
            print("nota: se conserva %s (registro-sprints.csv, respaldos-notas, exportaciones) y tus plantillas; borralo a mano si ya no lo quieres" % a.datos)
            return 0

        # 1) Conflictos de atajos, antes de tocar nada. Solo se escribe el módulo de Writer:
        # un atajo global ocupado solo avisa (fuera de Writer seguirá mandando el global).
        conflictos, globales_ocupados = [], []
        for macro, nombre, mods in ATAJOS:
            k = tecla(nombre, mods)
            cmd_w = comando(atajos, k)
            if cmd_w and not es_nuestro(cmd_w):
                conflictos.append("%s (Writer) ya es %s" % (macro, cmd_w))
            cmd_g = comando(globales, k)
            if cmd_g and not es_nuestro(cmd_g) and cmd_g != cmd_w:
                globales_ocupados.append(
                    "%s (global) ya es %s; en Writer manda el del modulo, fuera sigue el global" % (macro, cmd_g))
        if globales_ocupados:
            print("AVISO atajos globales ocupados (no se tocan):\n  " + "\n  ".join(globales_ocupados))
        if conflictos:
            print("ATAJOS OCUPADOS EN WRITER:\n  " + "\n  ".join(conflictos))
            if not a.forzar:
                print("No cambie nada. Usa --forzar para reemplazarlos en Writer.")
                return 1

        # 2) Validar primero el código Basic (marcadores) antes de copiar nada, para no dejar
        # un estado a medias (motor nuevo con biblioteca vieja) si algo falla.
        with open(os.path.join(AQUI, "Escritura.bas"), encoding="utf-8") as f:
            fuente = f.read().replace("{{BOVEDA}}", a.boveda.rstrip("\\")).replace("{{DATOS}}", a.datos.rstrip("\\"))
        if "{{" in fuente:
            raise SystemExit("Quedo un marcador {{...}} sin reemplazar en Escritura.bas")
        os.makedirs(a.datos, exist_ok=True)
        ruta_m = instalar_motor_py(user_dir, boveda_dir=a.boveda.rstrip("\\"), datos_dir=a.datos.rstrip("\\"))
        try:
            cfg_ev = lo.config(ctx, "/org.openoffice.Office.Events/ApplicationEvents/Bindings", escribir=True)
            cambio_ev = False
            for ev_nom, ev_uri in EVENTOS_APLICACION:
                if cfg_ev.hasByName(ev_nom):
                    nodo_ev = cfg_ev.getByName(ev_nom)
                    if str(getattr(nodo_ev, "BindingURL", "") or "") != ev_uri:
                        nodo_ev.BindingURL = ev_uri
                        cambio_ev = True
                else:
                    nodo_ev = cfg_ev.createInstance()
                    nodo_ev.BindingURL = ev_uri
                    cfg_ev.insertByName(ev_nom, nodo_ev)
                    cambio_ev = True
            if cambio_ev:
                cfg_ev.commitChanges()
        except Exception as e_ev:
            print("AVISO eventos de aplicacion: %s" % e_ev)
        if libs.hasByName("Escritura"):
            libs.removeLibrary("Escritura")
        lib = libs.createLibrary("Escritura")
        lib.insertByName("Escritura", fuente)
        libs.storeLibraries()
        print("biblioteca Escritura + %s instalados (boveda=%s, datos=%s)" % (os.path.basename(ruta_m), a.boveda, a.datos))

        # 3) Atajos en Writer
        for macro, nombre, mods in ATAJOS:
            atajos.setKeyEvent(tecla(nombre, mods), lo.url_macro(macro))
        atajos.store()
        print("%d atajos guardados" % len(ATAJOS))

        # 4) Menu Escritura entre Herramientas y Ventana (se reemplaza si ya estaba)
        quitar_menu(barra_menu)
        sub = barra_menu.createInstanceWithContext(ctx)
        _insertar_entradas(sub, entradas_menu(g7), ctx, barra_menu)
        pos = barra_menu.getCount()
        for i in range(barra_menu.getCount()):
            if {p.Name: p.Value for p in barra_menu.getByIndex(i)}.get("CommandURL") == ".uno:ToolsMenu":
                pos = i + 1
        menu = [("CommandURL", MENU_ID), ("Label", "E~scritura"), ("Type", 0), ("ItemDescriptorContainer", sub)]
        uno.invoke(barra_menu, "insertByIndex", (pos, item(menu)))
        if cfg.hasSettings(MENU_URL):
            cfg.replaceSettings(MENU_URL, barra_menu)
        else:
            cfg.insertSettings(MENU_URL, barra_menu)
        # F3.3: getCount() cuenta solo el nivel 1 (6 diarias + 2 separadores + 6 submenus = 14)
        print("menu Escritura en la posicion %d (%d entradas de nivel 1, agrupado)" % (pos, sub.getCount()))

        # 5) Espacio de trabajo no destructivo (word por defecto; aquarius solo si se pide)
        ws_estado = ui_guard.cargar_estado_workspace(user_dir)
        if a.espacio is not None:
            ws_estado["workspace"] = a.espacio
        elif ws_estado.get("_implicito"):
            ws_estado["workspace"] = "aquarius" if con_barra and a.espacio == "aquarius" else ui_guard.DEFAULT_WORKSPACE
        if a.tema is not None:
            ws_estado["theme"] = a.tema
        ui_guard.escribir_estado_workspace(user_dir, ws_estado)
        espacio_activo = ws_estado.get("workspace", ui_guard.DEFAULT_WORKSPACE)

        if espacio_activo == "aquarius" and con_barra:
            escribir_standardbar(user_dir)
            if cfg.hasSettings(BARRA_URL):
                cfg.removeSettings(BARRA_URL)
                estados = lo.config(ctx, VENTANAS, escribir=True)
                if estados.hasByName(BARRA_URL):
                    estados.removeByName(BARRA_URL)
                    estados.commitChanges()
                print("barra estandar podada escrita; toolbar Escritura personalizada retirada")
            else:
                print("barra estandar podada escrita en el perfil")
            estados_f = lo.config(ctx, VENTANAS, escribir=True)
            deseados = (
                ("private:resource/toolbar/standardbar", (("Visible", True), ("Docked", True))),
                ("private:resource/toolbar/textobjectbar", (("Visible", False), ("ContextSensitive", False))),
                ("private:resource/toolbar/formattingobjectbar", (("Visible", False),)),
                ("private:resource/sidebar/sidebar", (("Visible", False),)),
            )
            _n_est_f, fallos_est = _aplicar_estados(estados_f, deseados, crear_si_falta=True)
            _store_y_exigir(cfg, fallos_est, "instalar barra podada")
        else:
            if ui_guard.es_standardbar_podada(os.path.join(user_dir, ui_guard.cargar_manifest()["standardbar_rel"].replace("/", os.sep)), ui_guard.cargar_manifest()):
                borrar_standardbar(user_dir)
            restaurar_estados_ventana(ctx, cfg)
            if cfg.hasSettings(BARRA_URL):
                cfg.removeSettings(BARRA_URL)
            print("espacio %s configurado de forma no destructiva (sin podar barras nativas)" % espacio_activo)
        cfg.store()
    # Aplicar XCU del espacio de trabajo y tema elegidos una vez cerrado soffice
    _filas_ws, _cod_ws = ui_guard.reparar(user_dir)
    if a.perfil == "real" or os.environ.get("AQUARIUS_STATE_PATH"):
        try:
            respaldos_aquarius.guardar_estado_local(user_dir)
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
