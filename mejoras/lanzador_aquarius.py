# -*- coding: utf-8 -*-
"""Lanzador silencioso de Escritura AQUARIUS: unica logica de arranque.

Lo invocan los wrappers finos Abrir-Escritura-Aquarius.vbs (sin consola) y
Abrir-Escritura-Aquarius.cmd (consola). La base del proyecto se deriva de la
ubicacion de este archivo (mejoras\\lanzador_aquarius.py -> ../), asi que el
lanzador funciona desde cualquier carpeta del proyecto.

Decision (verify-before-repair):
  * Hay cualquier soffice.bin abierto, o la consulta de procesos falla
    (indeterminado): NO se verifica para escribir ni se repara; se reenvian
    los archivos a la instancia existente. Registro:
    «soffice ya abierto/indeterminado: sin reparar».
  * Frio: primero verificar-ui (solo lectura), en el mismo proceso del
    lanzador (sin abrir otro Python; depuracion 2026-12-13).
      - exit 0 (UI limpia): arranca SIN reparar (sin reescribir XCU, sin
        respaldo nuevo en respaldos\\ui y sin retirar el .pack).
      - exit 2/3/otro (deriva): repara UNA vez (el guardian re-comprueba su
        propia guarda A38 antes de escribir) y arranca.
      - verificar-ui no ejecutable (sin Python, error al lanzar o timeout) o
        reparar-ui no ejecutable: FALLA CERRADA — no se repara, se registra
        con un mensaje distinto y se arranca/reenvia igual.
  * El arranque usa `cmd /c start` (WshShell.Run falla en silencio con
    soffice.bin en esta maquina; verificado antes de AQUARIUS), con todos
    los argumentos entrecomillados siempre: sin espacios, un `&` de cmd
    partiria la ruta (fix round 1, ver entrecomillar/linea_cmd_start).
"""
import datetime
import importlib.util
import os
import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

AQUI = os.path.dirname(os.path.abspath(__file__))
BASE_DEFECTO = os.path.dirname(AQUI)
LOG_REL = os.path.join("datos", "launcher.log")
FRASE_CALIENTE = "soffice ya abierto/indeterminado: sin reparar"


# ------------------------------------------------------------------ frontera OS

def _detectar_soffice_win32():
    """Deteccion rapida de soffice.bin via Win32 CreateToolhelp32Snapshot (sin subproceso).
    Devuelve 'abierto', 'cerrado' o None si la API no esta disponible o falla."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * 260),
            ]

        k32 = ctypes.windll.kernel32
        k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k32.Process32FirstW.restype = wintypes.BOOL
        k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k32.Process32NextW.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL

        snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)
        invalid = ctypes.c_void_p(-1).value
        if not snap or snap == invalid:
            return None
        try:
            pe = PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            if not k32.Process32FirstW(snap, ctypes.byref(pe)):
                return None
            while True:
                if (pe.szExeFile or "").lower() == "soffice.bin":
                    return "abierto"
                if not k32.Process32NextW(snap, ctypes.byref(pe)):
                    break
            return "cerrado"
        finally:
            k32.CloseHandle(snap)
    except Exception:
        return None


def _correr_tasklist(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, errors="ignore", timeout=30)


def detectar_soffice(runner=None):
    """'abierto' si hay algun soffice.bin, 'cerrado' si no hay ninguno,
    'indeterminado' si la consulta falla (excepcion o exit != 0)."""
    if runner is None:
        directo = _detectar_soffice_win32()
        if directo in ("abierto", "cerrado"):
            return directo
        runner = _correr_tasklist
    try:
        r = runner(["tasklist", "/FI", "IMAGENAME eq soffice.bin"])
    except Exception:
        return "indeterminado"
    if getattr(r, "returncode", 1) != 0:
        return "indeterminado"
    salida = (getattr(r, "stdout", "") or "").lower()
    return "abierto" if "soffice.bin" in salida else "cerrado"


def buscar_python(exists=os.path.exists):
    """Python para correr ui_guard.py (solo stdlib). DEUDA B9: sys.executable primero —
    es el interprete que YA esta corriendo este lanzador, un candidato real y verificado
    (el bootstrap VBS/CMD solo localiza un Python para arrancar el lanzador; dentro de el,
    sys.executable vuelve a ser la primera opcion para ui_guard)."""
    la = os.environ.get("LOCALAPPDATA", "")
    cands = [
        sys.executable,
        r"D:\LibreOffice\program\python.exe",
        os.path.join(la, "Python", "pythoncore-3.14-64", "python.exe"),
        os.path.join(la, "Python", "pythoncore-3.13-64", "python.exe"),
        os.path.join(la, "Programs", "Python", "Python314", "python.exe"),
        os.path.join(la, "Programs", "Python", "Python313", "python.exe"),
    ]
    for c in cands:
        if c and exists(c):
            return c
    return None


def ruta_soffice(exists=os.path.exists):
    if exists(r"D:\LibreOffice\program\soffice.bin"):
        return r"D:\LibreOffice\program\soffice.bin"
    if exists(r"D:\LibreOffice\program\soffice.exe"):
        return r"D:\LibreOffice\program\soffice.exe"
    return "soffice.exe"


def construir_comando_start(soffice, archivos):
    """cmd /c start \"\" <soffice> --writer <archivos...> (un elemento por archivo)."""
    return ["cmd", "/c", "start", "", soffice, "--writer"] + list(archivos or [])


def entrecomillar(arg):
    """Envuelve SIEMPRE en comillas (fix round 1).

    list2cmdline solo entrecomilla si hay espacio o comilla, pero cmd.exe
    parte la linea en metacaracteres (& ^ %…) aunque no haya espacios:
    D:\\docs\\Q&A.odt llegaba desnudo y el archivo no se abria. Con comillas
    forzadas, cmd trata el argumento entero como uno solo (como hacia el
    VBS anterior). Las comillas internas (ilegales en nombres NTFS) se
    escapan como \\".
    """
    return '"' + str(arg).replace('"', '\\"') + '"'


def linea_cmd_start(cmd):
    """Linea real y ejecutable de `cmd /c start` con TODO entrecomillado.

    Forma probada en esta maquina (la del VBS original): cmd y /c sin
    comillas, titulo vacio \"\", y soffice/--writer/archivos entrecomillados
    siempre, tengan espacios o no.
    """
    cmd = list(cmd)
    if cmd[:4] != ["cmd", "/c", "start", ""]:
        return subprocess.list2cmdline(cmd)
    return "cmd /c start " + '""' + "".join(" " + entrecomillar(a) for a in cmd[4:])


def comando_texto(cmd):
    # Para el start: la misma linea forzada que se ejecuta (log fiel a lo real).
    return linea_cmd_start(list(cmd))


def _correr_ui_guard(cmd):
    """(exit, salida) corriendo ui_guard; (None, detalle) si no se pudo ejecutar."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=120)
    except Exception as exc:
        return None, "%s: %s" % (type(exc).__name__, exc)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def verificar_en_proceso(ui_guard_path, perfil="real"):
    """verificar-ui SIN lanzar otro interprete (depuracion 2026-12-13).

    Antes, cada arranque en frio abria un segundo Python solo para leer el XCU
    y los dos XML de barras. ui_guard es solo biblioteca estandar y el lanzador
    ya corre en un Python (normalmente el mismo D:\\LibreOffice\\program\\python.exe
    que se usaba para el subproceso), asi que se carga ese archivo y se llama a
    verificar() directamente: mismo resultado, un arranque de interprete menos.
    Devuelve (0 limpio | 2 con deriva, texto) o (None, detalle) si algo falla
    (falla cerrada: el llamante NO repara)."""
    try:
        spec = importlib.util.spec_from_file_location("ui_guard_lanzador", ui_guard_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        filas, derivas = mod.verificar(mod.resolver_perfil(perfil), mod.cargar_manifest())
    except Exception as exc:
        return None, "%s: %s" % (type(exc).__name__, exc)
    return (0 if derivas == 0 else 2), "\n".join(filas)


def _lanzar_real(cmd, timeout=60):
    # No subprocess.run(lista): eso pasa por list2cmdline y dejaria desnudos
    # los metacaracteres de cmd (&, ^…). Se ejecuta la cadena forzada.
    # DEUDA B10: timeout generoso que acota SOLO la espera del cmd (60 s; el arranque
    # normal vuelve en <1 s). Si el cmd se cuelga, el timeout mata al cmd —nunca al
    # soffice ya lanzado con `start`, que sigue su camino— y se eleva RuntimeError
    # nombrado para que el llamante lo registre (Lanzador._arrancar).
    args = linea_cmd_start(list(cmd)) if isinstance(cmd, (list, tuple)) else cmd
    try:
        return subprocess.run(
            args,
            shell=False,
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("timeout de %ss esperando a cmd de arranque (el soffice "
                           "lanzado con start NO se mata): %s" % (timeout, exc)) from exc


# ------------------------------------------------------------------ lanzador

class Lanzador:
    def __init__(self, base=None, detectar_fn=None, buscar_python_fn=None,
                 ruta_soffice_fn=None, correr_verificar=None, correr_reparar=None,
                 lanzar_fn=None, registrar_fn=None, detectar_cambio_fn=None,
                 estado_path=None, perfil="real"):
        self.base = os.path.abspath(base) if base else BASE_DEFECTO
        self.detectar_fn = detectar_fn or detectar_soffice
        self.buscar_python_fn = buscar_python_fn or buscar_python
        self.ruta_soffice_fn = ruta_soffice_fn or ruta_soffice
        self.correr_verificar = correr_verificar or self._verificar_en_proceso
        self.correr_reparar = correr_reparar or _correr_ui_guard
        self.lanzar_fn = lanzar_fn or _lanzar_real
        self.registrar_fn = registrar_fn or self._registrar_a_log
        self.detectar_cambio_fn = detectar_cambio_fn
        self.estado_path = estado_path
        self.perfil = perfil

    # -- caminos derivados de la ubicacion del script (independiente de la carpeta)
    @property
    def ui_guard_path(self):
        return os.path.join(self.base, "mejoras", "ui_guard.py")

    @property
    def log_path(self):
        return os.path.join(self.base, LOG_REL)

    def _registrar_a_log(self, linea):
        try:
            os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
            marca = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write("%s %s\n" % (marca, linea))
        except Exception:
            pass

    def registrar(self, linea):
        self.registrar_fn(linea)

    def _verificar_en_proceso(self, _cmd):
        # Mismo contrato que _correr_ui_guard (recibe el comando, devuelve (exit, salida)),
        # pero sin subproceso: lee la UI con el ui_guard de ESTA base.
        return verificar_en_proceso(self.ui_guard_path)

    # -- comandos
    def comando_verificar(self, py):
        return [py, self.ui_guard_path, "verificar-ui"]

    def comando_reparar(self, py):
        return [py, self.ui_guard_path, "reparar-ui"]

    def comando_start(self, archivos):
        return construir_comando_start(self.ruta_soffice_fn(), archivos)

    # -- arranque (siempre, tambien en caliente/falla cerrada: reenvia archivos)
    def _arrancar(self, archivos, dec):
        cmd = self.comando_start(archivos)
        dec["comando"] = cmd
        self.registrar("arrancando: " + comando_texto(cmd))
        try:
            self.lanzar_fn(cmd)
            dec["arranque"] = True
        except Exception as exc:
            self.registrar("ERROR al arrancar: %s: %s" % (type(exc).__name__, exc))
            dec["arranque"] = False
        return dec

    def _evaluar_cambio_entorno(self):
        if self.detectar_cambio_fn is not None:
            try:
                return self.detectar_cambio_fn()
            except Exception:
                return None
        # Solo consultar state.json si el archivo existe y estamos con los hooks reales por defecto
        try:
            if AQUI not in sys.path:
                sys.path.insert(0, AQUI)
            import respaldos_aquarius as _ra
            st_ruta = _ra.ruta_estado_local(self.estado_path)
            if not os.path.isfile(st_ruta):
                return None
            import ui_guard as _ug
            user_dir = _ug.resolver_perfil(self.perfil)
            return _ra.detectar_cambio_entorno(
                user_dir, soffice_path=self.ruta_soffice_fn(), estado_path=st_ruta
            )
        except Exception:
            return None

    def _actualizar_estado_tras_limpio(self):
        try:
            if self.detectar_cambio_fn is not None and not self.estado_path:
                return
            if AQUI not in sys.path:
                sys.path.insert(0, AQUI)
            import respaldos_aquarius as _ra
            st_ruta = _ra.ruta_estado_local(self.estado_path)
            if not self.estado_path and not os.path.isfile(st_ruta):
                return
            import ui_guard as _ug
            user_dir = _ug.resolver_perfil(self.perfil)
            if os.path.isdir(user_dir):
                _ra.guardar_estado_local(user_dir, soffice_path=self.ruta_soffice_fn(), estado_path=st_ruta)
        except Exception:
            pass

    def ejecutar(self, archivos=()):
        archivos = list(archivos or [])
        dec = {"estado_soffice": None, "verificacion": "omitida",
               "reparacion": "omitida", "arranque": False, "comando": None,
               "cambio_entorno": None}
        try:
            estado = self.detectar_fn()
        except Exception:
            estado = "indeterminado"
        dec["estado_soffice"] = estado

        if estado != "cerrado":
            # DEUDA B8: caliente = TODO lo que no sea "cerrado" (abierto, indeterminado o
            # cualquier estado desconocido que devuelva detectar_fn): jamas reparar/escribir
            # el perfil ante la duda (A38). Solo "cerrado" confirmado pasa al frio.
            self.registrar(FRASE_CALIENTE)
            return self._arrancar(archivos, dec)

        # Frio: verificar si hubo cambio de version de soffice.bin o hash critico del XCU.
        cambio = self._evaluar_cambio_entorno()
        if isinstance(cambio, dict) and cambio.get("cambio"):
            dec["cambio_entorno"] = cambio
            self.registrar("actualizacion/cambio detectado (%s): disparando ui_guard" % ", ".join(cambio.get("motivos") or []))

        # Frio: verificar primero (solo lectura).
        py = self.buscar_python_fn()
        if not py:
            dec["verificacion"] = None
            self.registrar("verificar-ui no ejecutado (sin Python): sin reparar "
                           "(falla cerrada; se arranca igual)")
            return self._arrancar(archivos, dec)

        rc_ver, _salida_ver = self.correr_verificar(self.comando_verificar(py))
        dec["verificacion"] = rc_ver
        if rc_ver is None:
            self.registrar("verificar-ui no ejecutable: sin reparar "
                           "(falla cerrada; se arranca igual)")
            return self._arrancar(archivos, dec)
        if rc_ver == 0:
            self.registrar("verificar-ui exit=0: UI limpia, sin reparar")
            if isinstance(cambio, dict) and cambio.get("cambio"):
                self._actualizar_estado_tras_limpio()
            return self._arrancar(archivos, dec)

        # Deriva (exit 2/3/otro): reparar una vez; el guardian vuelve a
        # comprobar su propia guarda de proceso antes de escribir nada.
        self.registrar("verificar-ui exit=%s: deriva detectada, reparando" % rc_ver)
        rc_rep, _salida_rep = self.correr_reparar(self.comando_reparar(py))
        dec["reparacion"] = rc_rep
        if rc_rep is None:
            self.registrar("reparar-ui no ejecutable: se arranca sin reparar mas")
        else:
            self.registrar("reparar-ui exit=%s" % rc_rep)
            if rc_rep == 0:
                self._actualizar_estado_tras_limpio()
        return self._arrancar(archivos, dec)


def main(argv=None, lanzador=None):
    archivos = list(sys.argv[1:] if argv is None else argv)
    lanz = lanzador or Lanzador()
    dec = lanz.ejecutar(archivos)
    return 0 if dec.get("arranque") else 1


if __name__ == "__main__":
    raise SystemExit(main())
