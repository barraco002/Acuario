# -*- coding: utf-8 -*-
"""F2.1: lanzador silencioso verify-before-repair (sin lanzar soffice de verdad).

Se corre con el Python del sistema:
  python herramientas\\probar_lanzador.py

Solo falsifica las fronteras con el sistema operativo (consulta de procesos,
subprocesos verificar/reparar y el arranque) y comprueba decisiones, comandos
y registros. Nunca abre la GUI de LibreOffice ni mata procesos.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
MEJORAS = os.path.join(PROYECTO, "mejoras")
sys.path.insert(0, MEJORAS)

try:
    import lanzador_aquarius as L
except Exception as exc:  # RED: el modulo aun no existe
    L = None
    ERROR_IMPORT = exc
else:
    ERROR_IMPORT = None

try:
    import ui_guard
except Exception as exc:
    ui_guard = None
    ERROR_UI = exc
else:
    ERROR_UI = None

fallos = 0


def res(ok, tid, desc, detalle=""):
    global fallos
    if not ok:
        fallos += 1
    print("%s  %s  %s  -> %s" % ("PASS" if ok else "FAIL", tid, desc, detalle), flush=True)


def sin_modulo(tid, desc):
    res(False, tid, desc, "lanzador_aquarius no disponible: %r" % (ERROR_IMPORT,))


class Falso:
    """Captura llamadas y devuelve resultados guionizados."""

    def __init__(self, resultados=()):
        self.llamadas = []
        self.resultados = list(resultados)

    def __call__(self, *args):
        self.llamadas.append(args)
        if self.resultados:
            return self.resultados.pop(0)
        return (0, "")


def hacer_lanzador(estado="cerrado", verificar=(), reparar=(), py=r"D:\LibreOffice\program\python.exe",
                   soffice=r"D:\LibreOffice\program\soffice.bin"):
    logs = []
    f_ver = Falso(verificar)
    f_rep = Falso(reparar)
    f_lanz = Falso()
    lanz = L.Lanzador(
        base=PROYECTO,
        detectar_fn=lambda: estado,
        buscar_python_fn=lambda: py,
        ruta_soffice_fn=lambda: soffice,
        correr_verificar=f_ver,
        correr_reparar=f_rep,
        lanzar_fn=f_lanz,
        registrar_fn=logs.append,
    )
    return lanz, logs, f_ver, f_rep, f_lanz


def huella(ruta):
    return hashlib.sha256(open(ruta, "rb").read()).hexdigest()


def _generar_menubar_sintetico_xml(man):
    """Genera un menubar.xml minimo valido con el arbol Escritura del manifiesto (para CI sin perfil)."""
    import xml.etree.ElementTree as _ET

    NS_M = "http://openoffice.org/2001/menu"
    _ET.register_namespace("menu", NS_M)

    def qm(tag):
        return "{%s}%s" % (NS_M, tag)

    raiz = _ET.Element(qm("menubar"), {qm("id"): "menubar"})
    menu = _ET.SubElement(raiz, qm("menu"), {qm("id"): man["menubar_id"], qm("label"): "~Escritura"})
    pop = _ET.SubElement(menu, qm("menupopup"))

    def poblar(contenedor, nodos):
        for n in nodos or []:
            if n.get("separador"):
                _ET.SubElement(contenedor, qm("menuseparator"))
            elif "submenu" in n:
                sm = _ET.SubElement(contenedor, qm("menu"), {qm("id"): n["submenu"], qm("label"): n.get("label", "")})
                sp = _ET.SubElement(sm, qm("menupopup"))
                poblar(sp, n.get("items", []))
            elif "macro" in n and not n.get("si_g7"):
                _ET.SubElement(contenedor, qm("menuitem"), {
                    qm("id"): ui_guard._href_macro(n["macro"]),
                    qm("label"): n.get("label", ""),
                })

    poblar(pop, man.get("menubar_arbol"))
    cuerpo = _ET.tostring(raiz, encoding="unicode")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + cuerpo + "\n"


def _sintetizar_sandbox(user, man, rels):
    """Construye un perfil minimo limpio en `user` desde ui_manifest.json (sin LibreOffice)."""
    import xml.etree.ElementTree as _ET

    xcu_dst = os.path.join(user, "registrymodifications.xcu")
    os.makedirs(os.path.dirname(xcu_dst), exist_ok=True)
    root = _ET.Element("{%s}items" % ui_guard.NS_OOR)
    tok = man.get("xcu_data_token") or {}
    if tok.get("path"):
        it_tok = ui_guard._nuevo_item(tok["path"])
        ui_guard._fijar_prop(it_tok, tok["name"], tok.get("prefijo_ok", "V2,H,") + "0,0,0,0")
        root.append(it_tok)
    ui_guard._aplicar_xcu(root, man)
    ui_guard._escribir_xcu_atomico(xcu_dst, root)

    std_dst = os.path.join(user, man["standardbar_rel"].replace("/", os.sep))
    os.makedirs(os.path.dirname(std_dst), exist_ok=True)
    with open(std_dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(ui_guard.generar_standardbar_xml(man))

    mb_dst = os.path.join(user, man["menubar_rel"].replace("/", os.sep))
    os.makedirs(os.path.dirname(mb_dst), exist_ok=True)
    with open(mb_dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(_generar_menubar_sintetico_xml(man))


def preparar_sandbox(forzar_sintetico=False):
    """Clon minimo (XCU + standardbar + menubar) en TEMP, con centinela .pack.
    Si no hay perfil clon/real en el equipo (p. ej. CI sin LibreOffice) o forzar_sintetico=True,
    sintetiza un sandbox limpio directamente desde ui_manifest.json."""
    if ui_guard is None:
        raise RuntimeError("ui_guard no importable: %r" % (ERROR_UI,))
    man = ui_guard.cargar_manifest()
    tmp = tempfile.mkdtemp(prefix="f21-sandbox-")
    user = os.path.join(tmp, "user")
    rels = ["registrymodifications.xcu", man["standardbar_rel"], man["menubar_rel"]]
    req = ["registrymodifications.xcu", man["menubar_rel"]]
    estado_rel = "config/aquarius_workspace.json"
    src = None
    if not forzar_sintetico:
        for cand in (ui_guard.resolver_perfil("clon"), ui_guard.resolver_perfil("real")):
            if cand and os.path.isdir(cand) and all(os.path.exists(os.path.join(cand, r.replace("/", os.sep))) for r in req):
                src = cand
                break
    if src is not None:
        for rel in rels + [estado_rel]:
            origen = os.path.join(src, rel.replace("/", os.sep))
            if not os.path.exists(origen):
                continue
            destino = os.path.join(user, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            shutil.copy2(origen, destino)
    else:
        _sintetizar_sandbox(user, man, rels)
    pack = os.path.join(user, "pack", man["standardbar_rel"].replace("/", os.sep))
    os.makedirs(os.path.dirname(pack), exist_ok=True)
    with open(pack, "wb") as f:
        f.write(b"centinela-pack-f21\n")
    backups = os.path.join(tmp, "backups-ui")
    rutas = {
        rel: os.path.join(user, rel.replace("/", os.sep))
        for rel in (rels + [estado_rel])
        if os.path.exists(os.path.join(user, rel.replace("/", os.sep)))
    }
    return tmp, user, man, pack, backups, rutas


def prueba_ui_guard(tid_prefijo):
    """No-op con UI limpia y precedencia A38 (guarda de proceso ANTES del no-op)."""
    if ui_guard is None:
        res(False, tid_prefijo + "a", "ui_guard importable para probar el no-op", repr(ERROR_UI))
        res(False, tid_prefijo + "b", "Con Writer abierto, reparar-ui aborta (exit 3) aunque la UI este limpia", "ui_guard no importable")
        return
    orig_usa = ui_guard.soffice_usa_perfil
    orig_backups = ui_guard.dir_respaldos
    try:
        tmp, user, man, pack, backups, rutas = preparar_sandbox()
        ui_guard.dir_respaldos = lambda ud: backups
        antes = {rel: huella(r) for rel, r in rutas.items()}
        filas, derivas_previas = ui_guard.verificar(user, man)
        if derivas_previas != 0:
            res(False, tid_prefijo + "a", "Sandbox de partida limpio para el no-op",
                "derivas=%r filas=%s" % (derivas_previas, [f for f in filas if f.startswith("DRIFT")][:3]))
            res(False, tid_prefijo + "b", "Con Writer abierto, reparar-ui aborta (exit 3) aunque la UI este limpia",
                "sandbox no limpio de partida; no se evalua")
            return

        # L-a: limpio y cerrado -> no-op: 0, sin respaldo nuevo, sin reescritura, pack intacto.
        ui_guard.soffice_usa_perfil = lambda ud: (False, [])
        # vaciar por si una corrida anterior dejo algo
        if os.path.exists(backups):
            shutil.rmtree(backups)
        filas2, codigo = ui_guard.reparar(user, man)
        despues = {rel: huella(r) for rel, r in rutas.items()}
        ok = (codigo == 0 and despues == antes and os.path.exists(pack)
              and not os.path.exists(backups)
              and any("sin reparar" in f.lower() or "no-op" in f.lower() or "limpia" in f.lower() for f in filas2))
        res(ok, tid_prefijo + "a",
            "reparar con UI limpia es no-op: exit 0, sin respaldo, hashes intactos y .pack conservado",
            "exit=%r respaldoCreado=%s packExiste=%s hashesIguales=%s filas=%s"
            % (codigo, os.path.exists(backups), os.path.exists(pack), despues == antes, filas2[:2]))

        # L-b: limpio pero Writer abierto -> A38 manda: exit 3, tambien sin escribir nada.
        # Decision documentada: la guarda de proceso va ANTES del no-op, asi el
        # contrato A38 («con soffice abierto, reparar-ui aborta») no cambia nunca.
        ui_guard.soffice_usa_perfil = lambda ud: (True, ["soffice.bin falso de prueba"])
        filas3, codigo3 = ui_guard.reparar(user, man)
        despues3 = {rel: huella(r) for rel, r in rutas.items()}
        ok3 = (codigo3 == 3 and despues3 == antes and os.path.exists(pack)
               and not os.path.exists(backups) and any("ABORTADO" in f for f in filas3))
        res(ok3, tid_prefijo + "b",
            "Con Writer abierto, reparar-ui aborta (exit 3) aunque la UI este limpia (A38 primero)",
            "exit=%r hashesIguales=%s packExiste=%s" % (codigo3, despues3 == antes, os.path.exists(pack)))
        shutil.rmtree(tmp, ignore_errors=True)

        # L-c: sandbox sintetico (como en CI sin LibreOffice) -> verificar=0 y reparar no-op
        tmp_s, user_s, man_s, pack_s, backups_s, rutas_s = preparar_sandbox(forzar_sintetico=True)
        try:
            ui_guard.dir_respaldos = lambda ud: backups_s
            ui_guard.soffice_usa_perfil = lambda ud: (False, [])
            antes_s = {rel: huella(r) for rel, r in rutas_s.items()}
            filas_s, derivas_s = ui_guard.verificar(user_s, man_s)
            filas_rep_s, cod_s = ui_guard.reparar(user_s, man_s)
            despues_s = {rel: huella(r) for rel, r in rutas_s.items()}
            ok_s = (derivas_s == 0 and cod_s == 0 and despues_s == antes_s
                    and os.path.exists(pack_s) and not os.path.exists(backups_s))
            res(ok_s, tid_prefijo + "c",
                "Sandbox sintetico (CI sin LibreOffice): verificar 0 derivas y reparar no-op",
                "derivas=%r exit=%r respaldo=%s hashes=%s"
                % (derivas_s, cod_s, os.path.exists(backups_s), despues_s == antes_s))
        finally:
            shutil.rmtree(tmp_s, ignore_errors=True)
    except Exception as exc:
        res(False, tid_prefijo + "a", "Preparar sandbox del no-op de ui_guard", repr(exc))
        res(False, tid_prefijo + "b", "Con Writer abierto, reparar-ui aborta (exit 3) aunque la UI este limpia", repr(exc))
        res(False, tid_prefijo + "c", "Sandbox sintetico (CI sin LibreOffice)", repr(exc))
    finally:
        ui_guard.soffice_usa_perfil = orig_usa
        ui_guard.dir_respaldos = orig_backups


def main():
    if L is None:
        sin_modulo("L00", "Importar mejoras\\lanzador_aquarius.py")
        for tid, desc in (
            ("L01", "Fria y limpia: no repara y arranca"),
            ("L02", "Fria con deriva: repara una vez y la siguiente es no-op"),
            ("L03", "Writer real ya abierto: no verifica ni repara, reenvia"),
            ("L04", "Clon abierto (soffice detectado): no verifica ni repara"),
            ("L05", "Archivo con espacios se reenvia como un solo argumento"),
            ("L06", "Consulta de procesos fallida: indeterminado, no repara"),
            ("L07", "verificar-ui no ejecutable: falla cerrada, no repara"),
            ("L08", "Sin Python para verificar: falla cerrada, no repara"),
            ("L10", "Ruta con & sin espacios: linea cmd forzada entrecomillada y eco real entero"),
            ("L11", "Escritura.bas sin referencias a reparar-dark-castle.cmd"),
        ):
            sin_modulo(tid, desc)
        prueba_ui_guard("L09")
        print("Resumen lanzador: %d FAIL" % fallos)
        return fallos

    # ---------------- L01: fria limpia ----------------
    lanz, logs, f_ver, f_rep, f_lanz = hacer_lanzador(verificar=[(0, "limpio")])
    dec = lanz.ejecutar([])
    cmd = f_lanz.llamadas[0][0] if f_lanz.llamadas else []
    ok = (len(f_ver.llamadas) == 1 and len(f_rep.llamadas) == 0 and len(f_lanz.llamadas) == 1
          and cmd[:4] == ["cmd", "/c", "start", ""] and "--writer" in cmd
          and any("sin reparar" in x for x in logs))
    res(ok, "L01", "Fria y limpia: verificar-ui exit 0, sin reparar, arranca con cmd /c start",
        "ver=%d rep=%d lanz=%d cmd=%s logs=%s" % (len(f_ver.llamadas), len(f_rep.llamadas), len(f_lanz.llamadas), cmd, logs))

    # ---------------- L02: fria con deriva (repara una vez; luego no-op) ----------------
    lanz, logs, f_ver, f_rep, f_lanz = hacer_lanzador(verificar=[(2, "deriva"), (0, "limpio")], reparar=[(0, "ok")])
    lanz.ejecutar([])
    cmd_ver = f_ver.llamadas[0][0] if f_ver.llamadas else []
    cmd_rep = f_rep.llamadas[0][0] if f_rep.llamadas else []
    lanz.ejecutar([])  # segunda apertura: ya limpio -> no debe reparar otra vez
    ok = (len(f_rep.llamadas) == 1 and len(f_ver.llamadas) == 2 and len(f_lanz.llamadas) == 2
          and "verificar-ui" in cmd_ver and "reparar-ui" in cmd_rep
          and any("exit=2" in x for x in logs) and any("reparar-ui exit=0" in x for x in logs))
    res(ok, "L02", "Fria con deriva: reparar-ui una sola vez; la siguiente apertura es no-op",
        "ver=%d rep=%d lanz=%d cmd_ver=%s cmd_rep=%s" % (len(f_ver.llamadas), len(f_rep.llamadas), len(f_lanz.llamadas), cmd_ver, cmd_rep))

    # ---------------- L03/L04: caliente (real abierto / clon abierto) ----------------
    for tid, nombre, estado in (("L03", "Writer real ya abierto", "abierto"), ("L04", "soffice del clon abierto", "abierto")):
        lanz, logs, f_ver, f_rep, f_lanz = hacer_lanzador(estado=estado)
        lanz.ejecutar([])
        ok = (len(f_ver.llamadas) == 0 and len(f_rep.llamadas) == 0 and len(f_lanz.llamadas) == 1
              and any(x == "soffice ya abierto/indeterminado: sin reparar" for x in logs))
        res(ok, tid, "En caliente (%s): no verifica para escribir ni repara; reenvia/arranca" % nombre,
            "ver=%d rep=%d lanz=%d logs=%s" % (len(f_ver.llamadas), len(f_rep.llamadas), len(f_lanz.llamadas), logs))

    # deteccion realista via tasklist falsificado: real y clon son «cualquier soffice.bin»
    def runner_tabla(salida, rc=0):
        class R:
            returncode = rc
            stdout = salida
            stderr = ""
        return lambda cmd: R()

    est_real = L.detectar_soffice(runner_tabla("soffice.bin               1234 Console                    1     90.000 K\n"))
    est_clon = L.detectar_soffice(runner_tabla("Imagen de nombre          PID ...\nsoffice.bin  5678 Console 1 90.000 K\n"))
    est_nada = L.detectar_soffice(runner_tabla("INFO: No tasks are running which match the specified criteria.\n"))
    res(est_real == "abierto" and est_clon == "abierto" and est_nada == "cerrado", "L04b",
        "detectar_soffice: real/clon abiertos = abierto; sin procesos = cerrado",
        "real=%r clon=%r nada=%r" % (est_real, est_clon, est_nada))

    # ---------------- L05: archivo con espacios ----------------
    ruta_espacios = r"D:\temp\lo-pruebas\mi documento con espacios.odt"
    lanz, logs, f_ver, f_rep, f_lanz = hacer_lanzador(verificar=[(0, "limpio")])
    lanz.ejecutar([ruta_espacios])
    cmd = f_lanz.llamadas[0][0] if f_lanz.llamadas else []
    texto = L.comando_texto(cmd) if cmd else ""
    ok = (ruta_espacios in cmd and ('"%s"' % ruta_espacios) in texto
          and cmd.index("--writer") < cmd.index(ruta_espacios))
    res(ok, "L05", "Archivo con espacios: un solo elemento en el comando y entrecomillado al pasar a texto",
        "cmd=%s texto=%s" % (cmd, texto))

    # y en caliente tambien se reenvia el archivo con espacios sin reparar
    lanz, logs, f_ver, f_rep, f_lanz = hacer_lanzador(estado="abierto")
    lanz.ejecutar([ruta_espacios])
    cmd = f_lanz.llamadas[0][0] if f_lanz.llamadas else []
    res(ruta_espacios in cmd and len(f_rep.llamadas) == 0, "L05b",
        "En caliente, el archivo con espacios se reenvia a la instancia abierta",
        "cmd=%s ver=%d rep=%d" % (cmd, len(f_ver.llamadas), len(f_rep.llamadas)))

    # ---------------- L06: consulta de procesos fallida ----------------
    def runner_roto(cmd):
        raise OSError("tasklist no disponible (falso)")

    est = L.detectar_soffice(runner_roto)
    lanz, logs, f_ver, f_rep, f_lanz = hacer_lanzador(estado="indeterminado")
    lanz.ejecutar([])
    ok = (est == "indeterminado" and len(f_ver.llamadas) == 0 and len(f_rep.llamadas) == 0
          and len(f_lanz.llamadas) == 1
          and any(x == "soffice ya abierto/indeterminado: sin reparar" for x in logs))
    res(ok, "L06", "Consulta de procesos fallida: indeterminado -> falla cerrada, sin reparar, arranca/reenvia",
        "estado=%r ver=%d rep=%d lanz=%d logs=%s" % (est, len(f_ver.llamadas), len(f_rep.llamadas), len(f_lanz.llamadas), logs))

    est_rc = L.detectar_soffice(runner_tabla("", rc=1))
    res(est_rc == "indeterminado", "L06b", "tasklist con exit != 0 tambien es indeterminado", "estado=%r" % est_rc)

    # ---------------- L06c (DEUDA B8): estado de deteccion desconocido => caliente ----------------
    for _tid6c, _est6c in (("L06c", "desconocido"), ("L06c-b", None), ("L06c-c", "raro")):
        lanz, logs, f_ver, f_rep, f_lanz = hacer_lanzador(estado=_est6c)
        lanz.ejecutar([])
        ok6c = (len(f_ver.llamadas) == 0 and len(f_rep.llamadas) == 0 and len(f_lanz.llamadas) == 1
                and any(x == "soffice ya abierto/indeterminado: sin reparar" for x in logs))
        res(ok6c, _tid6c, "Estado de deteccion %r (no cerrado) se trata como caliente: no verifica ni repara" % (_est6c,),
            "ver=%d rep=%d lanz=%d logs=%s" % (len(f_ver.llamadas), len(f_rep.llamadas), len(f_lanz.llamadas), logs))

    # ---------------- L07: verificar no ejecutable (falla cerrada) ----------------
    lanz, logs, f_ver, f_rep, f_lanz = hacer_lanzador(verificar=[(None, "TimeoutExpired falso")])
    lanz.ejecutar([])
    ok = (len(f_rep.llamadas) == 0 and len(f_lanz.llamadas) == 1
          and any("no ejecutable" in x and "sin reparar" in x for x in logs))
    res(ok, "L07", "verificar-ui no ejecutable: no repara (falla cerrada), registro distinto, arranca igual",
        "rep=%d lanz=%d logs=%s" % (len(f_rep.llamadas), len(f_lanz.llamadas), logs))

    # ---------------- L08: sin Python (falla cerrada) ----------------
    lanz, logs, f_ver, f_rep, f_lanz = hacer_lanzador(py=None)
    lanz.ejecutar([])
    ok = (len(f_ver.llamadas) == 0 and len(f_rep.llamadas) == 0 and len(f_lanz.llamadas) == 1
          and any("sin Python" in x and "sin reparar" in x for x in logs))
    res(ok, "L08", "Sin Python para verificar: no repara, registro distinto, arranca igual",
        "ver=%d rep=%d lanz=%d logs=%s" % (len(f_ver.llamadas), len(f_rep.llamadas), len(f_lanz.llamadas), logs))

    # ---------------- L09: no-op interno de ui_guard + precedencia A38 ----------------
    prueba_ui_guard("L09")

    # ---------------- L10 (fix round 1): metacaracteres de cmd sin espacios ----------------
    # Una ruta sin espacios pero con & (o % ^) NO debe llegar desnuda a `cmd /c start`:
    # list2cmdline solo entrecomilla si hay espacio/comilla y cmd partiria en `&`.
    ruta_amp = r"D:\docs\Q&A.odt"
    ruta_meta = r"D:\docs\50%^final.odt"
    soffice = r"D:\LibreOffice\program\soffice.bin"
    cmd_start = L.construir_comando_start(soffice, [ruta_amp, ruta_meta])
    try:
        linea = L.linea_cmd_start(cmd_start)
    except Exception as exc:
        linea = "ERROR %r" % (exc,)
    # _lanzar_real debe ejecutar la linea forzada (cadena), no la lista pelada:
    capturado = {}

    orig_run = L.subprocess.run

    def run_falso(*args, **kwargs):
        capturado["args"] = args
        capturado["kwargs"] = kwargs
        return None

    try:
        L.subprocess.run = run_falso
        L._lanzar_real(cmd_start)
    except Exception as exc:
        capturado["error"] = exc
    finally:
        L.subprocess.run = orig_run
    ejecutado = capturado.get("args", (None,))[0] if capturado.get("args") else None
    ok_linea = (isinstance(linea, str) and ('"%s"' % ruta_amp) in linea
                and ('"%s"' % ruta_meta) in linea and ('"%s"' % soffice) in linea
                and linea.startswith('cmd /c start "" '))
    ok_ejec = (isinstance(ejecutado, str) and ('"%s"' % ruta_amp) in ejecutado
               and capturado.get("kwargs", {}).get("shell", False) is False)
    res(ok_linea and ok_ejec, "L10",
        "Ruta con &/%/^ sin espacios: la linea real de cmd va entrecomillada y _lanzar_real la ejecuta como cadena",
        "linea=%r ejecutado=%r shell=%r" % (linea, ejecutado, capturado.get("kwargs", {}).get("shell")))

    # ---------------- L10c (DEUDA B10): timeout generoso acotando la espera del cmd ----------------
    _to = capturado.get("kwargs", {}).get("timeout")
    res(isinstance(_to, (int, float)) and _to >= 30, "L10c",
        "_lanzar_real pasa un timeout generoso (>=30 s) a subprocess.run (acota la espera del cmd, sin matar soffice)",
        "timeout=%r kwargs=%s" % (_to, sorted(capturado.get("kwargs", {}))))

    # Ejecucion REAL y controlada: mismo entrecomillado forzado sobre un eco de cmd.
    # Si & llegara desnudo, cmd ejecutaria `A.odt` como comando (exit != 0 / no reconocido).
    detalle_eco = ""
    try:
        linea_eco = "cmd /c echo " + L.entrecomillar(ruta_amp)
        r_eco = subprocess.run(linea_eco, shell=False, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=30)
        detalle_eco = "eco exit=%r stdout=%r stderr=%r" % (r_eco.returncode, (r_eco.stdout or "").strip(), (r_eco.stderr or "").strip()[:120])
        ok_eco = (r_eco.returncode == 0 and ruta_amp in (r_eco.stdout or ""))
    except Exception as exc:
        detalle_eco = "eco ERROR %r" % (exc,)
        ok_eco = False
    res(ok_eco, "L10b",
        "Ejecutando de verdad la linea cmd construida, la ruta con & llega entera (eco controlado)",
        detalle_eco)

    # ---------------- L11 (fix round 1): sin referencias al .cmd borrado en Escritura.bas ----------------
    ruta_bas = os.path.join(PROYECTO, "mejoras", "Escritura.bas")
    try:
        texto_bas = open(ruta_bas, encoding="utf-8", errors="replace").read()
        n_viejo = texto_bas.count("reparar-dark-castle.cmd")
        n_nuevo = texto_bas.count("reparar-aquarius.cmd")
        titulo_ok = "UI AQUARIUS" in texto_bas  # DEUDA: F3.2 renombro los titulos a AQUARIUS
    except Exception as exc:
        n_viejo = n_nuevo = -1
        titulo_ok = False
        texto_bas = "ERROR %r" % (exc,)
    res(n_viejo == 0 and n_nuevo == 3 and titulo_ok, "L11",
        "Escritura.bas ordena reparar-aquarius.cmd (3 sitios) y los titulos dicen «UI AQUARIUS»",
        "viejo=%r nuevo=%r tituloAQUARIUS=%s" % (n_viejo, n_nuevo, titulo_ok))

    # ---------------- L12 (DEUDA B9): sys.executable es el primer candidato real de buscar_python ----------------
    try:
        elegido = L.buscar_python(exists=lambda p: True)
    except Exception as exc:
        elegido = "ERROR %r" % (exc,)
    res(elegido == sys.executable, "L12",
        "buscar_python: sys.executable (el interprete que ya corre el lanzador) es el primer candidato",
        "elegido=%r sys.executable=%r" % (elegido, sys.executable))

    # ---------------- L13 (depuracion 2026-12-13): verificar-ui EN PROCESO, sin lanzar otro Python ----------------
    # Por defecto el lanzador ya no arranca un segundo interprete solo para leer la UI:
    # carga mejoras/ui_guard.py de SU base y llama a verificar() directamente. Se prueba con
    # un ui_guard falso en una base temporal y subprocess.run saboteado (si alguien lo usa, falla).
    def _base_con_guard_falso(cuerpo):
        tmp = tempfile.mkdtemp(prefix="l13-base-")
        os.makedirs(os.path.join(tmp, "mejoras"))
        with open(os.path.join(tmp, "mejoras", "ui_guard.py"), "w", encoding="utf-8") as f:
            f.write("def cargar_manifest():\n    return {}\n"
                    "def resolver_perfil(arg):\n    return 'PERFIL:' + str(arg)\n" + cuerpo)
        return tmp

    casos13 = [
        ("L13a", "UI limpia en proceso -> exit 0, sin reparar",
         "def verificar(user_dir, man=None):\n    return (['OK x'], 0)\n", 0, "omitida", 0),
        ("L13b", "Deriva en proceso -> exit 2 y repara una vez",
         "def verificar(user_dir, man=None):\n    return (['DRIFT x'] * 3, 3)\n", 2, 0, 1),
        ("L13c", "ui_guard que revienta -> falla cerrada (None), sin reparar, arranca igual",
         "def verificar(user_dir, man=None):\n    raise ValueError('xcu roto')\n", None, "omitida", 0),
    ]
    run_original = subprocess.run
    for tid, desc, cuerpo, rc_esp, rep_esp, n_rep_esp in casos13:
        base13 = _base_con_guard_falso(cuerpo)
        llamadas_sub = []

        def _sabotaje(*a, **k):
            llamadas_sub.append(a)
            raise AssertionError("subprocess.run usado en verificar en proceso")

        f_rep = Falso([(0, "")])
        f_lanz = Falso()
        logs13 = []
        try:
            subprocess.run = _sabotaje
            lanz = L.Lanzador(base=base13, detectar_fn=lambda: "cerrado",
                              buscar_python_fn=lambda: sys.executable,
                              ruta_soffice_fn=lambda: "soffice.bin",
                              correr_reparar=f_rep, lanzar_fn=f_lanz,
                              registrar_fn=logs13.append)
            dec = lanz.ejecutar([])
            ok = (dec["verificacion"] == rc_esp and dec["reparacion"] == rep_esp
                  and len(f_rep.llamadas) == n_rep_esp and dec["arranque"] is True
                  and not llamadas_sub)
            det = "dec=%r reparar=%d subprocess=%d logs=%r" % (dec, len(f_rep.llamadas), len(llamadas_sub), logs13)
        except Exception as exc:
            ok, det = False, "ERROR %r" % (exc,)
        finally:
            subprocess.run = run_original
            shutil.rmtree(base13, ignore_errors=True)
        res(ok, tid, desc, det)

    # ---------------- L14: deteccion Win32 directa sin lanzar tasklist ----------------
    orig_tasklist = L._correr_tasklist
    try:
        def _sin_tasklist(_cmd):
            raise AssertionError("_correr_tasklist invocado pese a ruta Win32 directa")

        L._correr_tasklist = _sin_tasklist
        est_w32 = L._detectar_soffice_win32() if hasattr(L, "_detectar_soffice_win32") else None
        est_det = L.detectar_soffice()
        ok14 = est_w32 in ("abierto", "cerrado") and est_det == est_w32
        res(ok14, "L14", "detectar_soffice usa Win32 directa sin lanzar tasklist",
            "win32=%r detectar=%r" % (est_w32, est_det))
    except Exception as exc:
        res(False, "L14", "detectar_soffice usa Win32 directa sin lanzar tasklist", repr(exc))
    finally:
        L._correr_tasklist = orig_tasklist

    print("Resumen lanzador: %d FAIL" % fallos)
    return fallos


if __name__ == "__main__":
    sys.exit(main())
