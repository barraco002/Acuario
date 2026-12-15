# -*- coding: utf-8 -*-
# Fase 7: rendimiento. Python de LibreOffice:
#   D:\LibreOffice\program\python.exe herramientas\rendimiento.py arranque [--vueltas 4]
#   D:\LibreOffice\program\python.exe herramientas\rendimiento.py pesado [--doc D:\temp\lo-pruebas\docs\tesis-copia.docx]
# arranque (T7.1): alterna el perfil de ANTES de las mejoras (copia de respaldo-perfil-antes-de-mejoras en
#   D:\temp\lo-pruebas\perfil-antes) y el clon de DESPUES. Mide desde lanzar soffice hasta que acepta UNO y crea un
#   documento de Writer. Se lanza con --invisible para no abrir ventanas ni quitarle el foco al usuario (trampa 20):
#   mide el mismo trabajo de arranque, sin pintar la ventana. La 1.a vuelta de cada perfil es la "fria".
# pesado (T7.2): abre una COPIA de la tesis oculta en el clon, mide la apertura, el diseño completo (exportar a PDF,
#   que recorre todas las paginas) y la memoria de soffice.bin.
# sonda-guardas (F2.3): autocomprobacion sin escribir ningun perfil; finge subprocess para probar la rama sin wmic,
#   la linea de comando ilegible, el emparejamiento clon/real y el fallo total de consulta. Corre con cualquier
#   Python (sistema o de LibreOffice); arranque/pesado siguen exigiendo el Python de LibreOffice (uno/lo).
import argparse, csv, io, os, shutil, statistics, subprocess, sys, time

# DEUDA B12: import perezoso con except ESTRECHO — solo la ausencia del modulo
# (ImportError) degrada a None; cualquier otro error real (sintaxis, NameError...)
# se propaga en voz alta en vez de enmascararse como "sin uno/lo". La causa queda
# en _ERROR_UNO/_ERROR_LO para citarla en el mensaje de _perfiles().
_ERROR_UNO = ""
_ERROR_LO = ""
try:
    import uno  # noqa: E402
except ImportError as e:
    uno = None
    _ERROR_UNO = "%s: %s" % (type(e).__name__, e)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import lo  # noqa: E402
except ImportError as e:
    lo = None
    _ERROR_LO = "%s: %s" % (type(e).__name__, e)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANTES_ORIGEN = os.path.join(RAIZ, "respaldo-perfil-antes-de-mejoras")
ANTES = r"D:\temp\lo-pruebas\perfil-antes"


def _perfiles():
    if uno is None or lo is None:
        raise SystemExit("arranque/pesado requieren el Python de LibreOffice (uno/lo); "
                         "con el Python del sistema solo aplica --sonda-guardas. "
                         "Causa real: uno=%s lo=%s"
                         % (_ERROR_UNO or "importable", _ERROR_LO or "importable"))
    try:
        despues = lo.PERFILES["clon"]
    except KeyError as e:
        # DEUDA B12: nombrar archivo y perfil ante el KeyError (nunca el KeyError crudo).
        raise SystemExit("PERFILES['clon'] ausente en herramientas\\lo.py (%s): claves=%s"
                         % (os.path.join(os.path.dirname(os.path.abspath(__file__)), "lo.py"),
                            sorted(getattr(lo.PERFILES, "keys", lambda: [])())))
    return {"antes": uno.systemPathToFileUrl(ANTES), "despues": despues}


PERFILES = _perfiles() if (uno is not None and lo is not None) else {}


def resolver():
    local = uno.getComponentContext()
    return local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)


def memoria_kb(pid):
    """Memoria (KB) del PID. F2.3: si no se puede medir, SystemExit en voz alta; nunca un 0 silencioso."""
    if not pid:
        raise SystemExit("memoria_kb sin PID: no hay medicion valida (sin PID no invento un 0).")
    try:
        salida = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/FO", "CSV", "/NH"],
                                capture_output=True, text=True, errors="ignore", timeout=60).stdout
    except Exception as e:
        raise SystemExit("no pude consultar tasklist para el PID %d (%s): sin medicion de memoria." % (pid, e))
    for fila in csv.reader(io.StringIO(salida)):
        if len(fila) >= 5:
            kb = int("".join(ch for ch in fila[4] if ch.isdigit()) or 0)
            if kb > 0:
                return kb
            raise SystemExit("tasklist devolvio memoria 0/no numerica para el PID %d: %r" % (pid, fila))
    raise SystemExit("tasklist no encontro el PID %d (salida: %r): sin medicion de memoria." % (pid, salida[:120]))


def _parsear_procesos(salida):
    """Salida tipo lista ('CommandLine=...' / 'ProcessId=...') -> [(pid|None, cmdline)].

    DEUDA B11: el orden dentro de cada registro NO esta garantizado (wmic /format:list
    puede dar ProcessId antes que CommandLine): si llega CommandLine con un registro
    [pid, ""] pendiente, se RELLENA ese registro en vez de partirlo en dos.
    FINALFIX: si el registro actual ya esta completo y llega OTRO ProcessId=, ese PID
    abre el registro siguiente (sin esto, con >=2 registros pid-primero el 2.º PID
    sobrescribia el 1.º y su CommandLine quedaba con pid None)."""
    procesos, actual = [], None
    for linea in (salida or "").splitlines():
        if linea.startswith("CommandLine="):
            cmd = linea.split("=", 1)[1].strip()
            if actual is not None and actual[0] is not None and actual[1] == "":
                actual[1] = cmd  # ProcessId llego primero: completar el mismo registro
            else:
                if actual is not None:
                    procesos.append(actual)
                actual = [None, cmd]
        elif linea.startswith("ProcessId="):
            txt = linea.split("=", 1)[1].strip()
            pid = int(txt) if txt.isdigit() else None
            if actual is None:
                actual = [pid, ""]
            elif actual[0] is not None and actual[1] != "":
                procesos.append(actual)  # registro completo: este ProcessId abre el siguiente
                actual = [pid, ""]
            else:
                actual[0] = pid
    if actual is not None:
        procesos.append(actual)
    return [(pid, cmd) for pid, cmd in procesos]


def procesos_soffice():
    """[(pid, cmdline)] de cada soffice.bin, o None si no se pudo consultar en ninguna via.

    Misma consulta compatible que ui_guard._lineas_de_comando_soffice (wmic -> Get-CimInstance,
    con timeouts), extendida con ProcessId porque la medicion necesita el PID. Sin wmic (Windows 11
    24H2+ ya no lo trae) responde la rama CIM; si ambas fallan devuelve None y quien llama decide
    en voz alta (fail-closed), nunca un «vacio» silencioso."""
    try:
        r = subprocess.run(["wmic", "process", "where", "name='soffice.bin'", "get", "ProcessId,CommandLine",
                            "/format:list"], capture_output=True, text=True, errors="ignore", timeout=30)
        if r.returncode == 0:
            return _parsear_procesos(r.stdout)
    except Exception:
        pass
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "Get-CimInstance Win32_Process -Filter \"Name='soffice.bin'\" | "
             "ForEach-Object { 'CommandLine=' + $_.CommandLine; 'ProcessId=' + $_.ProcessId }"],
            capture_output=True, text=True, errors="ignore", timeout=60)
        if r.returncode == 0:
            return _parsear_procesos(r.stdout)
    except Exception:
        pass
    return None


def pid_soffice_bin(pipe):
    """PID del soffice.bin que atiende `pipe`. F2.3: SystemExit si no se puede determinar; nunca None/0."""
    procesos = procesos_soffice()
    if procesos is None:
        raise SystemExit("no se pudo consultar soffice.bin (wmic y Get-CimInstance fallaron): "
                         "sin PID no hay medicion valida.")
    for pid, cmd in procesos:
        if ("name=%s;" % pipe) in cmd:
            if pid is None:
                raise SystemExit("soffice.bin de la pipe %s sin ProcessId legible: %r" % (pipe, cmd))
            return pid
    raise SystemExit("ningun soffice.bin atiende la pipe %s (procesos vistos: %r)" % (pipe, procesos))


def una_vuelta(perfil, pipe):
    r = resolver()
    lo.preparar_perfil(PERFILES[perfil])  # trampa 23: sin actualizador ni modo seguro antes de arrancar
    t0 = time.perf_counter()
    p = subprocess.Popen([lo.SOFFICE, "-env:UserInstallation=" + PERFILES[perfil], "--invisible", "--norestore",
                          "--nologo", "--nodefault", "--accept=pipe,name=%s;urp;" % pipe])
    ctx = None
    while time.perf_counter() - t0 < 120:
        try:
            ctx = r.resolve("uno:pipe,name=%s;urp;StarOffice.ComponentContext" % pipe)
            break
        except Exception:
            time.sleep(0.05)
    if ctx is None:
        raise SystemExit("soffice no respondio en 120 s (%s)" % perfil)
    t1 = time.perf_counter()
    doc = lo.escritorio(ctx).loadComponentFromURL("private:factory/swriter", "_blank", 0, (lo.pv("Hidden", True),))
    t2 = time.perf_counter()
    doc.close(True)
    lo.terminar(ctx, p)
    time.sleep(2)
    return t1 - t0, t2 - t0


def arranque(vueltas):
    if not os.path.isdir(os.path.join(ANTES, "user")):
        shutil.copytree(ANTES_ORIGEN, os.path.join(ANTES, "user"))
    datos = {"antes": [], "despues": []}
    for i in range(vueltas):
        for perfil in ("antes", "despues"):
            uno_t, total = una_vuelta(perfil, "lorend")
            datos[perfil].append(total)
            print("vuelta %d %-8s UNO listo %.2f s | Writer listo %.2f s" % (i + 1, perfil, uno_t, total))
    print()
    med = {}
    for perfil, ts in datos.items():
        med[perfil] = statistics.median(ts[1:]) if len(ts) > 1 else ts[0]
        print("%-8s fria %.2f s | mediana caliente (vueltas 2-%d) %.2f s" % (perfil, ts[0], len(ts), med[perfil]))
    cambio = (med["despues"] / med["antes"] - 1) * 100
    ok = cambio <= 20
    print("%s  T7.1  mediana caliente despues vs antes: %+.1f %% (tope +20 %%)" % ("PASS" if ok else "FAIL", cambio))
    return 0 if ok else 1


def pesado(ruta_doc):
    pipe = "lopesado"
    with lo.Sesion("clon", pipe) as ctx:
        pid = pid_soffice_bin(pipe)  # SystemExit en voz alta si no se puede medir (F2.3)
        m0 = memoria_kb(pid)
        t0 = time.perf_counter()
        doc = lo.abrir_oculto(ctx, ruta_doc)
        t1 = time.perf_counter()
        try:
            paginas = doc.getCurrentController().getPropertyValue("PageCount")
        except Exception:
            paginas = "?"
        pdf = os.path.join(os.environ.get("TEMP", r"D:\temp"), "lo-rendimiento-tesis.pdf")
        doc.storeToURL(uno.systemPathToFileUrl(pdf), (lo.pv("FilterName", "writer_pdf_Export"),))
        t2 = time.perf_counter()
        m1 = memoria_kb(pid)
        if m0 <= 0 or m1 <= 0:  # memoria_kb ya aborta en 0; esto deja el invariante en el punto de uso
            raise SystemExit("memoria no medida (m0=%r, m1=%r KB): medicion invalida." % (m0, m1))
        doc.close(True)
        os.remove(pdf)
    print("Tesis (copia): apertura %.2f s | diseño completo (PDF) %.2f s | páginas %s" % (t1 - t0, t2 - t1, paginas))
    print("Memoria de soffice.bin: %d MB sin documento -> %d MB con la tesis abierta y diseñada" % (m0 // 1024, m1 // 1024))
    return 0


def sonda_guardas():
    """--sonda-guardas (F2.3): finge subprocess (wmic/CIM) y prueba las cuatro ramas de las guardas.

    No escribe ningun perfil: solo parsea salidas fingidas y consulta ui_guard/probar_restaurar
    con rutas de perfiles fingidas. Devuelve el numero de FAIL."""
    fallos = []

    def check(nombre, cond, detalle=""):
        print("%s %s %s" % ("PASS" if cond else "FAIL", nombre, detalle))
        if not cond:
            fallos.append(nombre)

    class R:
        def __init__(self, rc, out):
            self.returncode, self.stdout, self.stderr = rc, out, ""

    # F2.3 fix-r1: el fake aserta los args EXACTOS (lista completa + timeout) de las cuatro
    # consultas (wmic/CIM x procesos_soffice/_lineas_de_comando_soffice). Despachar solo por
    # nombre de ejecutable dejaba en verde un comando CIM roto en produccion (RED probado).
    # La duplicacion procesos_soffice <-> ui_guard queda documentada: unificarla con un
    # ProcessId opcional en ui_guard es refactor de gate posterior, fuera del alcance F2.3.
    _wmic_proc = ["wmic", "process", "where", "name='soffice.bin'", "get", "ProcessId,CommandLine", "/format:list"]
    _wmic_ui = ["wmic", "process", "where", "name='soffice.bin'", "get", "CommandLine", "/format:list"]
    _cim_proc = ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 "Get-CimInstance Win32_Process -Filter \"Name='soffice.bin'\" | "
                 "ForEach-Object { 'CommandLine=' + $_.CommandLine; 'ProcessId=' + $_.ProcessId }"]
    _cim_ui = ["powershell", "-NoProfile", "-NonInteractive", "-Command",
               "Get-CimInstance Win32_Process -Filter \"Name='soffice.bin'\" | "
               "ForEach-Object { 'CommandLine=' + $_.CommandLine }"]
    _esperado = {(tuple(_wmic_proc), 30): "wmic-procesos", (tuple(_wmic_ui), 30): "wmic-ui",
                 (tuple(_cim_proc), 60): "cim-procesos", (tuple(_cim_ui), 60): "cim-ui"}
    vistos = set()
    mismatches = []  # un args distinto se anota y la sonda falla al final (no se lanza: produccion lo tragaria)

    def fingir(wmic_mode, cim_text):
        def run(args, **kw):
            exe = str(args[0]).lower()
            if "wmic" not in exe and "powershell" not in exe:
                raise AssertionError("subprocess inesperado en la sonda: %r" % (args,))
            clave = (tuple(args), kw.get("timeout"))
            if clave not in _esperado:
                mismatches.append("args/timeout inesperados: %r timeout=%r" % (args, kw.get("timeout")))
                rama = "wmic-x" if "wmic" in exe else "cim-x"
            else:
                rama = _esperado[clave]
                vistos.add(rama)
            if rama.startswith("wmic"):
                if wmic_mode == "raise":
                    raise FileNotFoundError("wmic no encontrado (simulado)")
                if wmic_mode == "fail":
                    return R(1, "")
                return R(0, wmic_text)
            if cim_text == "raise":
                raise FileNotFoundError("powershell no encontrado (simulado)")
            return R(0, cim_text)
        return run

    real_run = subprocess.run
    mejoras = os.path.join(RAIZ, "mejoras")
    if mejoras not in sys.path:
        sys.path.insert(0, mejoras)
    import ui_guard
    import probar_restaurar

    clon_user = r"D:\temp\lo-pruebas\perfil\user"
    real_user = os.path.join(os.environ.get("APPDATA", r"C:\Users\x"), "LibreOffice", "4", "user")
    cmd_clon = ('CommandLine="D:\\LibreOffice\\program\\soffice.bin" '
                "-env:UserInstallation=file:///D:/temp/lo-pruebas/perfil "
                "--accept=pipe,name=lorend;urp;\nProcessId=4321\n")
    cmd_real = ('CommandLine="D:\\LibreOffice\\program\\soffice.bin" '
                "--accept=pipe,name=lorend;urp;\nProcessId=4322\n")
    cmd_ilegible = "CommandLine=\nProcessId=4323\n"
    # DEUDA B13: inverso de S3d (el soffice en uso es el de perfil-restaurar, no el clon).
    cmd_restaurar = ('CommandLine="D:\\LibreOffice\\program\\soffice.bin" '
                     "-env:UserInstallation=file:///D:/temp/lo-pruebas/perfil-restaurar "
                     "--accept=pipe,name=lorend;urp;\nProcessId=4324\n")
    # DEUDA B11: ProcessId ANTES que CommandLine en el registro (wmic /format:list no garantiza orden).
    cmd_pid_primero = ("ProcessId=4325\n"
                       'CommandLine="D:\\LibreOffice\\program\\soffice.bin" '
                       "--accept=pipe,name=lorend;urp;\n")
    wmic_text = cmd_clon
    try:
        # S0: rama wmic sana (los args exactos ya los aserta fingir en cada llamada).
        subprocess.run = fingir("ok", cmd_clon)  # type: ignore[assignment]
        check("S0 wmic sano -> PID por wmic", pid_soffice_bin("lorend") == 4321)
        check("S0b wmic sano -> clon en uso por wmic", ui_guard.soffice_usa_perfil(clon_user)[0] is True)
        # S1: sin wmic (levanta FileNotFoundError) -> responde CIM, PID y perfil correctos.
        subprocess.run = fingir("raise", cmd_clon)  # type: ignore[assignment]
        check("S1 wmic ausente -> CIM da el PID", pid_soffice_bin("lorend") == 4321)
        check("S1b wmic ausente -> clon en uso", ui_guard.soffice_usa_perfil(clon_user)[0] is True)
        # S2: linea de comando ilegible (vacia) -> en uso ante la duda, en ambas guardas.
        subprocess.run = fingir("fail", cmd_ilegible)  # type: ignore[assignment]
        check("S2 comando ilegible -> clon en uso", ui_guard.soffice_usa_perfil(clon_user)[0] is True)
        check("S2b comando ilegible -> real en uso", ui_guard.soffice_usa_perfil(real_user)[0] is True)
        check("S2c comando ilegible -> probar_restaurar.soffice_en", probar_restaurar.soffice_en(r"D:\temp\lo-pruebas\perfil-restaurar") is True)
        # S3: emparejamiento clon/real por URL/UserInstallation.
        subprocess.run = fingir("fail", cmd_clon)  # type: ignore[assignment]
        check("S3 solo clon -> clon en uso", ui_guard.soffice_usa_perfil(clon_user)[0] is True)
        check("S3b solo clon -> real libre", ui_guard.soffice_usa_perfil(real_user)[0] is False)
        check("S3c solo clon -> soffice_en(clon)", probar_restaurar.soffice_en(r"D:\temp\lo-pruebas\perfil") is True)
        check("S3d solo clon -> soffice_en(perfil-restaurar) libre (sin falso positivo por prefijo)",
              probar_restaurar.soffice_en(r"D:\temp\lo-pruebas\perfil-restaurar") is False)
        subprocess.run = fingir("fail", cmd_real)  # type: ignore[assignment]
        check("S3e solo real (sin UserInstallation) -> real en uso", ui_guard.soffice_usa_perfil(real_user)[0] is True)
        check("S3f solo real -> clon libre", ui_guard.soffice_usa_perfil(clon_user)[0] is False)
        # DEUDA B13: inverso de S3d: manda perfil-restaurar; el clon queda libre en ambas formas.
        subprocess.run = fingir("fail", cmd_restaurar)  # type: ignore[assignment]
        check("S3g solo perfil-restaurar -> soffice_en(perfil) libre",
              probar_restaurar.soffice_en(r"D:\temp\lo-pruebas\perfil") is False)
        check("S3h solo perfil-restaurar -> soffice_en(perfil\\user) libre",
              probar_restaurar.soffice_en(r"D:\temp\lo-pruebas\perfil\user") is False)
        check("S3i solo perfil-restaurar -> soffice_en(perfil-restaurar) en uso",
              probar_restaurar.soffice_en(r"D:\temp\lo-pruebas\perfil-restaurar") is True)
        # 2026-12-13: ui_guard con el mismo limite de palabra que soffice_en (sin falso positivo
        # perfil -> perfil-restaurar) y leyendo la URL codificada (%20, acentos) del UserInstallation.
        subprocess.run = fingir("fail", cmd_restaurar)  # type: ignore[assignment]
        check("S3j solo perfil-restaurar -> ui_guard ve el clon libre (sin falso positivo por prefijo)",
              ui_guard.soffice_usa_perfil(clon_user)[0] is False)
        check("S3k solo perfil-restaurar -> ui_guard ve perfil-restaurar en uso",
              ui_guard.soffice_usa_perfil(r"D:\temp\lo-pruebas\perfil-restaurar\user")[0] is True)
        _cmd_esp = ('CommandLine="D:\\LibreOffice\\program\\soffice.bin" '
                    "-env:UserInstallation=file:///D:/temp/lo%20pruebas/perf%C3%ADl "
                    "--accept=pipe,name=lorend;urp;\nProcessId=4326\n")
        subprocess.run = fingir("fail", _cmd_esp)  # type: ignore[assignment]
        check("S3l clon con espacio y acento (URL %20/%C3%AD) -> en uso",
              ui_guard.soffice_usa_perfil("D:\\temp\\lo pruebas\\perf\u00edl\\user")[0] is True)
        # DEUDA B11: ProcessId primero no parte el registro (un solo proceso con su PID y comando).
        _parsed6 = _parsear_procesos(cmd_pid_primero)
        check("S6 ProcessId antes que CommandLine -> un registro (pid, cmd) entero",
              len(_parsed6) == 1 and _parsed6[0][0] == 4325 and "lorend" in _parsed6[0][1],
              "parsed=%r" % (_parsed6,))
        subprocess.run = fingir("fail", cmd_pid_primero)  # type: ignore[assignment]
        check("S6b ProcessId primero via CIM (wmic caido) -> pid_soffice_bin lo encuentra",
              pid_soffice_bin("lorend") == 4325)
        # FINALFIX: dos registros pid-primero seguidos no se fusionan (el 2.º ProcessId
        # sobrescribia el 1.º y el comando quedaba huerfano con pid None).
        _parsed6c = _parsear_procesos("ProcessId=222\nCommandLine=cmdA\n"
                                      "ProcessId=333\nCommandLine=cmdB\n")
        check("S6c dos registros ProcessId-primero -> [(222, cmdA), (333, cmdB)]",
              _parsed6c == [(222, "cmdA"), (333, "cmdB")],
              "parsed=%r" % (_parsed6c,))
        # S4: fallo total (wmic y CIM) -> fail-closed en todas las guardas; PID/memoria en voz alta.
        subprocess.run = fingir("raise", "raise")  # type: ignore[assignment]
        check("S4 fallo total -> procesos_soffice() is None", procesos_soffice() is None)
        check("S4b fallo total -> clon en uso (fail-closed)", ui_guard.soffice_usa_perfil(clon_user)[0] is True)
        check("S4c fallo total -> soffice_en True (fail-closed)", probar_restaurar.soffice_en(r"D:\temp\lo-pruebas\perfil") is True)
        try:
            pid_soffice_bin("lorend")
            check("S4d fallo total -> pid_soffice_bin aborta", False, "no aborto")
        except SystemExit:
            check("S4d fallo total -> pid_soffice_bin aborta (SystemExit)", True)
        try:
            memoria_kb(None)
            check("S4e memoria sin PID aborta", False, "no aborto")
        except SystemExit:
            check("S4e memoria_kb(None) aborta (SystemExit, nunca 0)", True)
        # DEUDA B12: import perezoso estrecho + mensajes que citan la excepcion real / archivo y perfil.
        _orig_uno, _orig_lo = uno, lo
        _orig_euno = globals().get("_ERROR_UNO", "")
        _orig_elo = globals().get("_ERROR_LO", "")
        try:
            globals()["uno"] = None
            globals()["_ERROR_UNO"] = "ModuleNotFoundError('fake-sin-uno')"
            try:
                _perfiles()
                check("S7 sin uno -> _perfiles aborta citando la excepcion real", False, "no aborto")
            except SystemExit as e7:
                check("S7 sin uno -> _perfiles aborta citando la excepcion real",
                      "fake-sin-uno" in str(e7), "msg=%r" % (e7,))
        finally:
            globals()["uno"], globals()["_ERROR_UNO"] = _orig_uno, _orig_euno
        import types as _types7
        try:
            globals()["lo"] = _types7.SimpleNamespace(PERFILES={})
            globals()["uno"] = _types7.SimpleNamespace(
                systemPathToFileUrl=lambda p: "file:///" + p.replace("\\", "/"))
            try:
                _perfiles()
                check("S7b PERFILES sin 'clon' -> aborta nombrando archivo y perfil", False, "no aborto")
            except SystemExit as e7b:
                check("S7b PERFILES sin 'clon' -> aborta nombrando archivo y perfil",
                      "lo.py" in str(e7b) and "clon" in str(e7b), "msg=%r" % (e7b,))
        finally:
            globals()["lo"], globals()["uno"], globals()["_ERROR_LO"] = _orig_lo, _orig_uno, _orig_elo
    except AssertionError as e:  # ejecutable que no es wmic ni powershell: falla en voz alta, no sigue en verde
        check("S5 args EXACTOS wmic/CIM (excepcion)", False, str(e))
    finally:
        subprocess.run = real_run  # type: ignore[assignment]
    check("S5 args EXACTOS wmic/CIM (lista+timeout)", not mismatches, "; ".join(mismatches[:2]))
    check("S5b ramas ejercidas wmic-procesos/wmic-ui/cim-procesos/cim-ui",
          vistos == {"wmic-procesos", "wmic-ui", "cim-procesos", "cim-ui"}, "vistas=%s" % sorted(vistos))
    print("sonda-guardas: %d FAIL" % len(fallos))
    return len(fallos)


UMBRAL_PALETA_HUD_MS = 100.0
UMBRAL_UNO_ROUNDTRIP_MS = 30.0
UMBRAL_INCREMENTAL_MS = 25.0


def _percentil(muestras, pct):
    if not muestras:
        return 0.0
    xs = sorted(muestras)
    idx = min(len(xs) - 1, max(0, int(round((pct / 100.0) * (len(xs) - 1)))))
    return xs[idx]


def _medir_incremental_40k(iteraciones=30, palabras_obj=42000):
    sys.path.insert(0, os.path.join(RAIZ, "mejoras"))
    import herramientas_prosa as hp
    parrafos, total_pal = hp.generar_manuscrito_sintetico(palabras_obj)
    inc = hp.AnalizadorIncrementalProsa(ventana_eco=35, radio_ventana=2, debounce_ms=0.0)
    idx_base = len(parrafos) // 2
    # Calentar vecinos en caché
    inc.analizar_parrafo_activo(parrafos, idx_base, forzar=True)
    tiempos = []
    for i in range(iteraciones):
        parrafos[idx_base] = (
            f"Revisión {i}: El faro iluminaba la costa oscura; otro faro parpadeaba lentamente "
            f"mientras básicamente el viento del sur recorría los tablones viejos del puerto."
        )
        t0 = time.perf_counter()
        inc.analizar_parrafo_activo(parrafos, idx_base, forzar=True)
        tiempos.append((time.perf_counter() - t0) * 1000.0)
    return {
        "palabras": total_pal,
        "parrafos": len(parrafos),
        "p50": _percentil(tiempos, 50),
        "p95": _percentil(tiempos, 95),
        "max": max(tiempos),
        "cache_hits": inc.cache_hits,
    }


def _medir_paleta_hud_en_proceso(iteraciones=10):
    """Mide latencia real de apertura/render de PaletaComandos + HUD con Tk."""
    import json as _j, tempfile as _tf, tkinter as _tk
    sys.path.insert(0, os.path.join(RAIZ, "mejoras"))
    import contador_overlay as ov
    td = _tf.mkdtemp(prefix="rend-hud-")
    try:
        rj = os.path.join(td, "m.json")
        rm = os.path.join(td, "m.txt")
        with open(rj, "w", encoding="utf-8") as f:
            _j.dump({
                "palabras": 1240, "caracteres": 7100, "paginas": 5, "statusbar": True,
                "theme": "word_gris_oscuro", "workspace": "word",
                "palabras_sesion": 320, "palabras_hoy": 320, "meta_sesion": 500,
            }, f)
        with open(rm, "w", encoding="utf-8") as f:
            f.write("palabras")
        root = _tk.Tk()
        p = ov.Pildora(root, os.getpid(), None, rj, rm)
        p.hwnd_writer = None
        p.leer_datos()
        root.update_idletasks()
        # Calentar 1 ciclo (construye fuentes Tk del sistema)
        p.abrir_paleta()
        root.update_idletasks()
        if p.paleta:
            p.paleta.cerrar()
        root.update_idletasks()
        tiempos = []
        for _ in range(iteraciones):
            t0 = time.perf_counter()
            p.abrir_paleta()
            root.update_idletasks()
            dt = (time.perf_counter() - t0) * 1000.0
            tiempos.append(dt)
            if p.paleta:
                p.paleta.cerrar()
            root.update_idletasks()
        p.cerrar()
        return {"p50": _percentil(tiempos, 50), "p95": _percentil(tiempos, 95), "max": max(tiempos)}
    finally:
        shutil.rmtree(td, ignore_errors=True)


def _medir_paleta_hud(iteraciones=10):
    try:
        return _medir_paleta_hud_en_proceso(iteraciones=iteraciones)
    except ImportError:
        # El Python embebido de LibreOffice no trae tkinter y antepone su carpeta en PATH:
        # limpiar entorno de LO para resolver el Python del sistema (como hace motor_escritura._env_sin_python_de_lo).
        env = dict(os.environ)
        for k in ("PYTHONHOME", "PYTHONPATH", "URE_BOOTSTRAP"):
            env.pop(k, None)
        partes_path = [p for p in env.get("PATH", "").split(os.pathsep) if "libreoffice" not in p.lower()]
        env["PATH"] = os.pathsep.join(partes_path)
        py_sys = shutil.which("python", path=env["PATH"]) or shutil.which("py", path=env["PATH"])
        if not py_sys:
            return None
        code = (
            "import json, sys; sys.path.insert(0, %r); import rendimiento as r; "
            "print(json.dumps(r._medir_paleta_hud_en_proceso(%d)))"
        ) % (os.path.dirname(os.path.abspath(__file__)), int(iteraciones))
        out = subprocess.check_output([py_sys, "-c", code], text=True, encoding="utf-8", timeout=45, env=env)
        import json as _j
        return _j.loads(out.strip().splitlines()[-1])


def _medir_uno_roundtrip(iteraciones=30):
    _perfiles()
    if lo.soffice_abierto():
        raise SystemExit("soffice.bin abierto: cierra LibreOffice antes de medir presupuestos UNO.")
    tiempos = []
    with lo.Sesion("clon", "lorendpres") as ctx:
        doc = lo.escritorio(ctx).loadComponentFromURL(
            "private:factory/swriter", "_blank", 0, (lo.pv("Hidden", True),)
        )
        try:
            doc.Text.insertString(doc.Text.createTextCursor(), "Texto base para medir latencia de puente UNO.", False)
            doc.setModified(False)
            # Calentamiento
            _ = int(doc.WordCount)
            for _ in range(iteraciones):
                t0 = time.perf_counter()
                _ = int(doc.WordCount)
                _ = lo.leer(ctx, "/org.openoffice.Office.UI/ColorScheme", "CurrentColorScheme")
                tiempos.append((time.perf_counter() - t0) * 1000.0)
        finally:
            doc.setModified(False)
            doc.close(True)
    return {"p50": _percentil(tiempos, 50), "p95": _percentil(tiempos, 95), "max": max(tiempos)}


def presupuestos(con_uno=True):
    """Evalúa los presupuestos de latencia Powerhouse v2 (p50/p95 vs umbral)."""
    fallos = 0

    def _rep(ok, tid, nombre, m, umbral, extra=""):
        nonlocal fallos
        if not ok:
            fallos += 1
        det = "p50=%.2f ms | p95=%.2f ms | max=%.2f ms (umbral < %.0f ms)%s" % (
            m["p50"], m["p95"], m["max"], umbral, (" | " + extra) if extra else "")
        print("%-5s %-5s %-42s -> %s" % ("PASS" if ok else "FAIL", tid, nombre, det))

    m_inc = _medir_incremental_40k(iteraciones=30, palabras_obj=42000)
    _rep(m_inc["p95"] < UMBRAL_INCREMENTAL_MS, "P01",
         "Analisis incremental parrafo (42k+ pal.)", m_inc, UMBRAL_INCREMENTAL_MS,
         "pal=%d parrafos=%d hits=%d" % (m_inc["palabras"], m_inc["parrafos"], m_inc["cache_hits"]))

    m_hud = _medir_paleta_hud(iteraciones=10)
    if m_hud is not None:
        _rep(m_hud["p95"] < UMBRAL_PALETA_HUD_MS, "P02",
             "Apertura Paleta/HUD (Tk real)", m_hud, UMBRAL_PALETA_HUD_MS)
    else:
        fallos += 1
        print("FAIL  P02   Apertura Paleta/HUD -> sin Python con tkinter disponible")

    if con_uno:
        m_uno = _medir_uno_roundtrip(iteraciones=30)
        _rep(m_uno["p95"] < UMBRAL_UNO_ROUNDTRIP_MS, "P03",
             "Ida y vuelta basica puente UNO (clon)", m_uno, UMBRAL_UNO_ROUNDTRIP_MS)
    else:
        print("OMIT  P03   Ida y vuelta basica puente UNO             -> omitida (--presupuestos-offline)")

    print("presupuestos: %d FAIL" % fallos)
    return 1 if fallos else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("modo", nargs="?",
                    choices=("arranque", "pesado", "presupuestos", "--sonda-guardas"), default=None)
    ap.add_argument("--sonda-guardas", action="store_true",
                    help="autocomprobacion F2.3 de las guardas (sin wmic/ilegible/clon-real/fallo total)")
    ap.add_argument("--presupuestos", action="store_true",
                    help="mide presupuestos de latencia p50/p95 (paleta/HUD, UNO, incremental 42k+)")
    ap.add_argument("--presupuestos-offline", action="store_true",
                    help="mide presupuestos sin LibreOffice (incremental 42k+ y paleta/HUD)")
    ap.add_argument("--vueltas", type=int, default=4)
    ap.add_argument("--doc", default=r"D:\temp\lo-pruebas\docs\tesis-copia.docx")
    a = ap.parse_args()
    if a.sonda_guardas or a.modo == "--sonda-guardas":
        return sonda_guardas()
    if a.presupuestos_offline:
        return presupuestos(con_uno=False)
    if a.presupuestos or a.modo == "presupuestos":
        return presupuestos(con_uno=True)
    if a.modo is None:
        ap.error("falta el modo: arranque | pesado | presupuestos (o --sonda-guardas)")
    _perfiles()  # SystemExit claro si faltan uno/lo (Python del sistema solo puede correr la sonda)
    return arranque(a.vueltas) if a.modo == "arranque" else pesado(a.doc)


if __name__ == "__main__":
    sys.exit(main())
