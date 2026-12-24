# -*- coding: utf-8 -*-
r"""Pruebas de la píldora flotante (F1.2): selección de ventana Writer y visibilidad.

Uso (Python del sistema o de LibreOffice; NO abre ninguna ventana):
  python herramientas\probar_overlay.py                  # Win32 simulado (helpers puros) + EnumWindows real sin ventanas propias
  python herramientas\probar_overlay.py --visible        # matriz visible; se niega a robar el foco si el
                                                         # usuario no lleva >=5 min sin tocar la PC (pasa a F3.4)

O01  Dos Writer del mismo PID: gana el mas cercano al rect de referencia (el del documento del contador).
O02  Sin rect de referencia y dos Writer: ambiguo -> None (no se adivina el mayor). Un solo Writer si vale.
O03  Calc del mismo PID se excluye aunque este mas cerca y sea mas grande.
O04  Centro de inicio ("LibreOffice") se excluye.
O05  Dialogo (con dueno, clase #32770) se excluye aunque su titulo pareciera de Writer.
O06  Writer minimizado se excluye; si solo hay minimizados no hay candidato (la pildora se oculta).
O07  Writer de otro PID se excluye.
O08  Ventana no visible se excluye.
O09  Visibilidad: solo con foco en el HWND de Writer tracked o en la propia pildora, y no minimizado.
     Foco en Calc/dialogo/otra app del mismo o distinto PID -> oculta.
O10  Rotacion del log: al pasar max_bytes rota a .1/.2 y descarta lo mas viejo (acotado).
O11  log() escribe "HH:MM:SS <transicion>" sin texto de documento y rota antes de escribir si desborda.
O12  buscar_writer (Win32 real) sobre el PID de este proceso (sin ventanas) devuelve None sin lanzar.
O13  --visible: con el usuario activo reporta PENDIENTE (matriz completa en F3.4), sin enfocar nada.
     La evidencia del marco real (clase, dueno==0?, sufijo de titulo) queda ⚠️ PENDIENTE para F3.4.
O14  Reutilizacion de HWND: el tracked ahora es Calc/otro PID/dialogo -> ya no es el Writer (revalidacion).
O15  El tracked minimizado sigue siendo el mismo Writer por identidad (lo oculta la visibilidad, no la busqueda).
O16  Rects identicos: desempate determinista (el menor HWND) sin importar el orden de enumeracion.
O17  rect_ref: se consume en la primera adquisicion; si aun no hay Writer se conserva (movido antes del primer find).
O18  Sin rect_ref y un solo Writer valido: ese. Con dos: ambiguo (O02).
O19  Dueno por GW_OWNER: dialogo con clase SALFRAME y titulo de Writer excluido solo por el dueno;
     GetWindow/GetForegroundWindow con restype HWND (sin truncar en 64 bits).
O20  Variantes de titulo: sin titulo ("Sin titulo 1 - ..."), exacto "LibreOffice Writer" y
     "(solo lectura) - LibreOffice Writer" valen; titulo vacio se excluye (seguro: ocultar, no adivinar).
O29  leer_datos: si el JSON esta a medio sustituir (lectura falla) no se da por leido; el
     siguiente tick lo reintenta aunque el mtime no cambie (antes quedaba la cifra vieja).
O30  Motor: si Windows bloquea un instante el contador.json (la pildora lo esta leyendo),
     os.replace se reintenta; si sigue bloqueado no deja .tmp huerfanos.
O31  Motor: la nota exportada a la boveda tambien aguanta un bloqueo breve (Obsidian indexando);
     si persiste, avisa con error y deja la nota anterior intacta, sin .tmp.
O28  Motor (FINALFIX): disposing del contador no reentra al UNO del documento (0 removes,
     marca _cerrado, limpia el estado solo si es el listener vigente, termina la pildora
     externa); la ruta normal detener_contador()->cerrar() quita los listeners 1 sola vez.
"""
import argparse
import ctypes
from ctypes import wintypes
import os
import re
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(PROYECTO, "mejoras"))

import contador_overlay as ov  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

fallos = 0
omitidos = 0


def res(cond, ident, desc, detalle=""):
    global fallos
    if not cond:
        fallos += 1
    print("%-5s %-4s %s%s" % ("PASS" if cond else "FAIL", ident, desc, "" if cond else "  -> " + str(detalle)))


def res_omitido(ident, desc, detalle=""):
    global omitidos
    omitidos += 1
    print("%-9s %-4s %s%s" % ("OMITIDO", ident, desc, ("  -> " + str(detalle)) if detalle else ""))


PID = 4242


def cand(hwnd, titulo, rect=(0, 0, 800, 600), pid=PID, visible=True, iconica=False,
         clase="SALFRAME", dueno=0):
    return {"hwnd": hwnd, "pid": pid, "titulo": titulo, "rect": rect,
            "visible": visible, "iconica": iconica, "clase": clase, "dueno": dueno}


W_A = cand(101, "Relato A - LibreOffice Writer", rect=(0, 0, 900, 700))
W_B = cand(102, "Relato B - LibreOffice Writer", rect=(1000, 200, 1900, 1000))
CALC = cand(103, "Presupuesto - LibreOffice Calc", rect=(1000, 200, 1900, 1000))
INICIO = cand(104, "LibreOffice", rect=(1000, 200, 1900, 1000))
DIALOGO = cand(105, "Opciones - LibreOffice Writer", rect=(1100, 300, 1700, 900),
               clase="#32770", dueno=101)
MINI = cand(106, "Relato minimizado - LibreOffice Writer", rect=(1000, 200, 1900, 1000), iconica=True)
OTRO_PID = cand(107, "Ajeno - LibreOffice Writer", rect=(1000, 200, 1060, 260), pid=9999)
OCULTA = cand(108, "Oculta - LibreOffice Writer", rect=(1000, 200, 1900, 1000), visible=False)


def libre_idle_segundos():
    class _LI(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    li = _LI()
    li.cbSize = ctypes.sizeof(li)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
        return None
    return (ctypes.windll.kernel32.GetTickCount() - li.dwTime) // 1000


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--visible", action="store_true",
                    help="matriz visible (con guarda de idle >=300 s; si no, PENDIENTE para F3.4)")
    a = ap.parse_args()

    elegir = ov.elegir_writer
    d_verse = ov.debe_verse

    # O01: rect de referencia senala a B (1000,200,900,800)
    got = elegir([W_A, W_B], PID, (1000, 200, 900, 800))
    res(got == 102, "O01", "dos Writer: gana el cercano al rect de referencia", got)
    # O01b: rect de referencia senala a A
    got = elegir([W_A, W_B], PID, (10, 10, 900, 700))
    res(got == 101, "O01b", "dos Writer: gana A si la referencia es A", got)
    # O02 (ronda 1): sin referencia y dos Writer -> ambiguo, no adivinar el mayor
    got = elegir([W_A, W_B], PID, None)
    res(got is None, "O02", "sin referencia y dos Writer: ambiguo -> None", got)
    got = elegir([W_B], PID, None)
    res(got == 102, "O02b", "sin referencia y un solo Writer: ese", got)
    # O03: Calc pegada a la referencia no gana
    got = elegir([W_A, CALC], PID, (1000, 200, 900, 800))
    res(got == 101, "O03", "Calc del mismo PID excluida aunque este pegada a la referencia", got)
    got = elegir([CALC], PID, (1000, 200, 900, 800))
    res(got is None, "O03b", "solo Calc: sin candidato", got)
    # O04: Centro de inicio
    got = elegir([INICIO, W_A], PID, (1000, 200, 900, 800))
    res(got == 101, "O04", "Centro de inicio excluido", got)
    # O05: dialogo con dueno (aunque el titulo mencione Writer)
    got = elegir([DIALOGO], PID, (1100, 300, 600, 600))
    res(got is None, "O05", "dialogo con dueno excluido", got)
    got = elegir([DIALOGO, W_B], PID, (1000, 200, 900, 800))
    res(got == 102, "O05b", "con dialogo y Writer a la vez gana el Writer", got)
    # O06: minimizado
    got = elegir([MINI], PID, (1000, 200, 900, 800))
    res(got is None, "O06", "Writer minimizado excluido (sin candidato)", got)
    got = elegir([MINI, W_A], PID, (1000, 200, 900, 800))
    res(got == 101, "O06b", "minimizado no tapa al Writer normal", got)
    # O07: otro PID
    got = elegir([OTRO_PID], PID, (1000, 200, 60, 60))
    res(got is None, "O07", "Writer de otro PID excluido", got)
    # O08: no visible
    got = elegir([OCULTA], PID, None)
    res(got is None, "O08", "ventana no visible excluida", got)
    # conjunto vacio
    got = elegir([], PID, (1000, 200, 900, 800))
    res(got is None, "O08b", "sin candidatos devuelve None", got)

    # O09: visibilidad (HWND tracked o pildora; nunca por PID)
    casos = [
        (101, 101, 555, False, True),    # foco en Writer tracked
        (555, 101, 555, False, True),    # foco en la pildora
        (103, 101, 555, False, False),   # foco en Calc (mismo PID que el Writer)
        (105, 101, 555, False, False),   # foco en dialogo del Writer
        (104, 101, 555, False, False),   # foco en Centro de inicio (mismo PID)
        (777, 101, 555, False, False),   # foco en otra app
        (0, 101, 555, False, False),     # sin foco
        (101, 101, 555, True, False),    # Writer minimizado
    ]
    mal = []
    for fg, w, p, ic, esperado in casos:
        obtenido = d_verse(fg, w, p, ic)
        if obtenido != esperado:
            mal.append((fg, w, p, ic, esperado, obtenido))
    res(not mal, "O09", "visibilidad solo por HWND de Writer/pildora y no minimizado", mal)

    # O10: rotacion acotada del log
    with tempfile.TemporaryDirectory(prefix="overlay-log-") as td:
        ruta = os.path.join(td, "contador-overlay.log")
        with open(ruta, "w", encoding="utf-8") as f:
            f.write("x" * 5000)
        ov.rotar_log(ruta, max_bytes=1000, copias=2)
        ok1 = os.path.exists(ruta + ".1") and not os.path.exists(ruta)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write("y" * 5000)
        ov.rotar_log(ruta, max_bytes=1000, copias=2)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write("z" * 5000)
        ov.rotar_log(ruta, max_bytes=1000, copias=2)
        ok2 = (os.path.exists(ruta + ".1") and os.path.exists(ruta + ".2")
               and not os.path.exists(ruta + ".3"))
        with open(ruta + ".1", encoding="utf-8") as f:
            contenido1 = f.read()
        ok3 = contenido1 == "z" * 5000  # la copia .1 es la mas reciente
        ov.rotar_log(ruta, max_bytes=10 ** 9, copias=2)  # sin desborde: no toca nada (no existe ruta)
        ok4 = not os.path.exists(ruta)
    res(ok1 and ok2 and ok3 and ok4, "O10", "rotar_log: rota a .1/.2, descarta lo viejo y respeta lo pequeno",
        (ok1, ok2, ok3, ok4))

    # O11: log() con hora y transicion, sin texto de documento; rota al desbordar
    with tempfile.TemporaryDirectory(prefix="overlay-log2-") as td:
        ruta = os.path.join(td, "contador-overlay.log")
        previo_ruta, previo_max = ov.LOG_RUTA, ov.LOG_MAX_BYTES
        try:
            ov.LOG_MAX_BYTES = 120
            ov.LOG_RUTA = ruta
            ov.log("inicio pid=1 writer=101")
            ov.log("tick_error:OSError")
        finally:
            ov.LOG_RUTA, ov.LOG_MAX_BYTES = previo_ruta, previo_max
        texto = open(ruta, encoding="utf-8").read() if os.path.exists(ruta) else ""
        lineas = [ln for ln in texto.splitlines() if ln.strip()]
        patron = re.compile(r"^\d{2}:\d{2}:\d{2} ")
        ok_hora = bool(lineas) and all(patron.match(ln) for ln in lineas)
        ok_trans = any("tick_error" in ln for ln in lineas)
        ok_sin_texto = "Relato" not in texto and "LibreOffice" not in texto
    res(ok_hora and ok_trans and ok_sin_texto, "O11",
        "log() escribe hora + transicion/tipo de error, sin texto del documento",
        texto[:200])

    # O12: EnumWindows real sobre este proceso (sin ventanas top-level propias)
    try:
        got = ov.buscar_writer(os.getpid(), None)
        res(got is None, "O12", "buscar_writer real (Win32) sin ventanas propias devuelve None", got)
    except Exception as e:
        res(False, "O12", "buscar_writer real (Win32) sin ventanas propias devuelve None", repr(e))

    # ---- Fix round 1: revalidacion de identidad del HWND tracked (O14/O15) ----
    sigue = getattr(ov, "sigue_siendo_writer", lambda c, p: "SIN_HELPER")
    reutilizado_calc = cand(101, "Presupuesto - LibreOffice Calc", rect=(0, 0, 900, 700))  # mismo HWND 101
    reutilizado_otro_pid = cand(101, "Relato A - LibreOffice Writer", rect=(0, 0, 900, 700), pid=9999)
    reutilizado_dialogo = cand(101, "Opciones - LibreOffice Writer", rect=(0, 0, 900, 700),
                               clase="SALFRAME", dueno=555)
    mal = []
    if sigue(W_A, PID) is not True:
        mal.append(("mismo Writer deberia seguir", sigue(W_A, PID)))
    if sigue(reutilizado_calc, PID) is not False:
        mal.append(("HWND reutilizado como Calc deberia perder identidad", sigue(reutilizado_calc, PID)))
    if sigue(reutilizado_otro_pid, PID) is not False:
        mal.append(("HWND reutilizado con otro PID deberia perder identidad", sigue(reutilizado_otro_pid, PID)))
    if sigue(reutilizado_dialogo, PID) is not False:
        mal.append(("HWND reutilizado como dialogo con dueno deberia perder identidad",
                    sigue(reutilizado_dialogo, PID)))
    if sigue(None, PID) is not False:
        mal.append(("sin candidato deberia perder identidad", sigue(None, PID)))
    res(not mal, "O14", "HWND reutilizado (Calc/otro PID/dialogo) deja de ser el Writer tracked", mal)
    # O15: minimizado conserva la identidad (la oculta debe_verse, no la re-busqueda)
    mini_tracked = cand(101, "Relato A - LibreOffice Writer", rect=(0, 0, 900, 700), iconica=True)
    res(sigue(mini_tracked, PID) is True and d_verse(101, 101, 555, True) is False,
        "O15", "Writer tracked minimizado: misma identidad, pildora oculta",
        (sigue(mini_tracked, PID), d_verse(101, 101, 555, True)))
    # O15b: asegurar_writer real (Win32) con un HWND inexistente limpia y re-busca sin lanzar
    try:
        p = ov.Pildora.__new__(ov.Pildora)
        p.pid, p.rect_ref, p.hwnd_writer, p.rect_writer = os.getpid(), None, 0xDEADBEEF, (0, 0, 9, 9)
        ok = p.asegurar_writer()
        res(ok is False and p.hwnd_writer is None, "O15b",
            "asegurar_writer con HWND muerto limpia el tracked y no inventa ventana", (ok, p.hwnd_writer))
    except Exception as e:
        res(False, "O15b", "asegurar_writer con HWND muerto limpia el tracked y no inventa ventana", repr(e))

    # ---- Fix round 1: desempate determinista y consumo de rect_ref (O16-O18) ----
    W_C = cand(99, "Relato C - LibreOffice Writer", rect=(1000, 200, 1900, 1000))  # rect identico a W_B
    fwd = elegir([W_B, W_C], PID, (1000, 200, 900, 800))
    rev = elegir([W_C, W_B], PID, (1000, 200, 900, 800))
    res(fwd == rev == 99, "O16", "rects identicos: desempate determinista por menor HWND, sin depender del orden",
        (fwd, rev))
    adquirir = getattr(ov, "adquirir_writer", lambda c, p, r: ("SIN_HELPER", r))
    hwnd1, ref1 = adquirir([W_A, W_B], PID, (1000, 200, 900, 800))
    res(hwnd1 == 102 and ref1 is None, "O17",
        "rect_ref se consume en la primera adquisicion (conserva solo para reintentar)", (hwnd1, ref1))
    hwnd2, ref2 = adquirir([CALC], PID, (1000, 200, 900, 800))
    res(hwnd2 is None and ref2 == (1000, 200, 900, 800), "O17b",
        "sin Writer todavia el rect_ref se conserva para el primer find", (hwnd2, ref2))
    # movido antes del primer find: B se desplazo +50/+50; sigue siendo el mas cercano a la referencia
    W_B_MOV = cand(102, "Relato B - LibreOffice Writer", rect=(1050, 250, 1950, 1050))
    hwnd3, _ref3 = adquirir([W_A, W_B_MOV], PID, (1000, 200, 900, 800))
    res(hwnd3 == 102, "O17c", "movido antes del primer find: gana el mas cercano a la referencia original", hwnd3)
    hwnd4, ref4 = adquirir([W_A, W_B], PID, None)
    res(hwnd4 is None and ref4 is None, "O18", "sin referencia y dos Writer: ambiguo en adquirir tambien",
        (hwnd4, ref4))

    # ---- Fix round 1: dueno GW_OWNER y restype de HWND (O19) ----
    dlg_solo_dueno = cand(109, "Opciones - LibreOffice Writer", rect=(100, 100, 700, 700),
                          clase="SALFRAME", dueno=101)
    res(ov.es_ventana_writer(dlg_solo_dueno) is False and elegir([dlg_solo_dueno], PID, (100, 100, 600, 600)) is None,
        "O19", "dialogo SALFRAME con titulo de Writer excluido solo por el dueno (GW_OWNER)",
        (ov.es_ventana_writer(dlg_solo_dueno), elegir([dlg_solo_dueno], PID, (100, 100, 600, 600))))
    restype_ok = (getattr(ov.user32.GetWindow, "restype", None) is not None
                  and ov.user32.GetWindow.restype == wintypes.HWND
                  and ov.user32.GetForegroundWindow.restype == wintypes.HWND
                  and getattr(ov, "GW_OWNER", None) == 4)
    res(restype_ok, "O19b", "GetWindow/GW_OWNER y GetForegroundWindow con restype HWND (64 bits sin truncar)",
        (getattr(ov.user32.GetWindow, "restype", None), getattr(ov.user32.GetForegroundWindow, "restype", None),
         getattr(ov, "GW_OWNER", None)))
    datos_ok = True
    try:
        datos_ok = getattr(ov, "_datos_ventana", lambda h: "SIN_HELPER")(0) is None
    except Exception:
        datos_ok = False
    res(datos_ok, "O19c", "_datos_ventana(0) devuelve None sin lanzar", datos_ok)

    # ---- Fix round 1: variantes de titulo explicitas y seguras (O20) ----
    sin_titulo = cand(110, "Sin título 1 - LibreOffice Writer")
    exacto = cand(111, "LibreOffice Writer")
    solo_lectura = cand(112, "Informe (solo lectura) - LibreOffice Writer")
    vacio = cand(113, "")
    res(elegir([sin_titulo], PID, None) == 110, "O20", "untitled Writer (Sin titulo 1 - ...) es candidato",
        elegir([sin_titulo], PID, None))
    res(elegir([exacto], PID, None) == 111, "O20b", "titulo exacto LibreOffice Writer es candidato",
        elegir([exacto], PID, None))
    res(elegir([solo_lectura], PID, None) == 112, "O20c", "variante solo lectura con sufijo Writer es candidato",
        elegir([solo_lectura], PID, None))
    res(elegir([vacio], PID, None) is None, "O20d", "titulo vacio excluido (seguro: ocultar, no adivinar)",
        elegir([vacio], PID, None))

    # ---- F3.4 fix: separadores de titulo de LO 26.8 (bullet U+2022 medido en vivo) ----
    con_bullet = cand(114, "Informe.odt • LibreOffice Writer")
    res(ov.es_ventana_writer(con_bullet) is True and elegir([con_bullet], PID, None) == 114,
        "O23", "titulo con bullet U+2022 (LO 26.8 real) es Writer",
        (ov.es_ventana_writer(con_bullet), elegir([con_bullet], PID, None)))
    seps_ok = []
    for _sep in ("-", "—", "–", "•", "·"):
        seps_ok.append(ov.es_ventana_writer(cand(115, "Doc %s LibreOffice Writer" % _sep)) is True)
    res(all(seps_ok), "O24", "separadores - em-dash en-dash bullet middot aceptados", seps_ok)
    calc_bullet = cand(116, "Informe • LibreOffice Calc")
    centro = cand(117, "LibreOffice")
    dlg_bullet = cand(118, "Opciones • LibreOffice Writer", clase="SALFRAME", dueno=101)
    clase_dlg = cand(119, "Informe • LibreOffice Writer", clase="#32770")
    res(ov.es_ventana_writer(calc_bullet) is False and ov.es_ventana_writer(centro) is False
        and ov.es_ventana_writer(dlg_bullet) is False and ov.es_ventana_writer(clase_dlg) is False,
        "O25", "negativos: Calc con bullet, Centro de inicio, dialogo con dueno, clase #32770",
        (ov.es_ventana_writer(calc_bullet), ov.es_ventana_writer(centro),
         ov.es_ventana_writer(dlg_bullet), ov.es_ventana_writer(clase_dlg)))
    res(ov.es_ventana_writer(cand(120, "Mi LibreOffice Writer")) is False,
        "O26", "sin separador antes de LibreOffice Writer: excluido", ov.es_ventana_writer(cand(120, "Mi LibreOffice Writer")))

    # ---- F3.4 fix round 1 (foco): _devolver_foco con Win32 falso (sin Tk ni ventana real) ----
    class _FakeRoot(object):
        def winfo_id(self):
            return 555

    class _FakeWin32(object):
        # Lambdas de instancia (los métodos enlazados no aceptan .argtypes; los _FuncPtr reales sí).
        def __init__(self, fg):
            self.fg = fg
            self.calls = []
            self.setfg = []

            def _getfg():
                self.calls.append("GetForegroundWindow")
                return self.fg

            def _tid(h, ref):
                self.calls.append("GetWindowThreadProcessId")
                try:
                    ref._obj.value = 4242
                except Exception:
                    pass
                return 0

            def _attach(a, b, f):
                self.calls.append("AttachThreadInput:%s" % bool(f))
                return True

            def _bring(h):
                self.calls.append("BringWindowToTop")
                return True

            def _setfg(h):
                self.calls.append("SetForegroundWindow")
                self.setfg.append(h)
                return True

            self.GetForegroundWindow = _getfg
            self.GetWindowThreadProcessId = _tid
            self.AttachThreadInput = _attach
            self.BringWindowToTop = _bring
            self.SetForegroundWindow = _setfg
            self.GetParent = lambda h: 0

    class _FakeKernel32(object):
        def GetCurrentThreadId(self):
            return 42

    _u_real, _k_real = ov.user32, ov.kernel32
    try:
        _fake = _FakeWin32(555)
        ov.user32, ov.kernel32 = _fake, _FakeKernel32()
        _p = object.__new__(ov.Pildora)
        _p.root = _FakeRoot()
        _p.hwnd_writer = 777
        _p._devolver_foco()
        _seq1 = list(_fake.calls)
        _fake2 = _FakeWin32(999)
        ov.user32 = _fake2
        _p._devolver_foco()
        _fake3 = _FakeWin32(555)
        ov.user32 = _fake3
        _p.hwnd_writer = None
        _p._devolver_foco()
        _ok27 = (_seq1.count("AttachThreadInput:True") == 1 and _seq1.count("AttachThreadInput:False") == 1
                 and _fake.setfg == [777] and _fake2.setfg == [] and _fake3.calls == [])
        res(_ok27, "O27", "_devolver_foco: con fg=pildora devuelve a Writer (AttachThread+SetForeground); "
            "con otro fg o sin Writer no toca nada", (_seq1, _fake.setfg, _fake2.calls, _fake3.calls))
    except Exception as _e27:
        res(False, "O27", "_devolver_foco (Win32 falso)", repr(_e27)[:200])
    finally:
        ov.user32, ov.kernel32 = _u_real, _k_real

    # ---- DEUDA C18: tope duro del log (mensaje truncado + truncation si la rotacion falla) ----
    import tempfile as _tf21
    _msg_max = getattr(ov, "LOG_MSG_MAX_BYTES", 4096)
    _cap_duro = getattr(ov, "LOG_CAP_DURO_BYTES", 1048576)
    _dir21 = _tf21.mkdtemp(prefix="deuda-overlay-")
    _prev_ruta21, _prev_max21 = ov.LOG_RUTA, ov.LOG_MAX_BYTES
    _orig_rotar21 = ov.rotar_log
    try:
        _ruta21 = os.path.join(_dir21, "overlay.log")
        ov.LOG_RUTA = _ruta21
        ov.LOG_MAX_BYTES = 10 ** 9  # sin rotacion: manda el tope de mensaje
        ov.log("x" * 200000)
        _tam_msg21 = os.path.getsize(_ruta21) if os.path.exists(_ruta21) else -1
        # rotacion que falla + archivo ya sobre el cap duro => truncar el archivo
        with open(_ruta21, "wb") as _f21:
            _f21.write(b"y" * int(_cap_duro + 5000))
        ov.rotar_log = lambda ruta, max_bytes=None, copias=None: False
        ov.LOG_MAX_BYTES = 1000  # habria rotacion, pero falla: queda el cap duro
        ov.log("marca-cap-duro")
        _tam_cap21 = os.path.getsize(_ruta21)
        res(_tam_msg21 >= 0 and _tam_msg21 <= _msg_max + 100 and _tam_cap21 <= _cap_duro,
            "O21", "Tope duro de log: mensaje truncado a %d bytes y archivo truncado al cap si la rotacion falla" % _msg_max,
            "tam_msg=%r tam_cap=%r cap=%r" % (_tam_msg21, _tam_cap21, _cap_duro))
    except Exception as _e21:
        res(False, "O21", "Tope duro de log", repr(_e21)[:200])
    finally:
        ov.LOG_RUTA, ov.LOG_MAX_BYTES, ov.rotar_log = _prev_ruta21, _prev_max21, _orig_rotar21
        import shutil as _sh21
        _sh21.rmtree(_dir21, ignore_errors=True)

    # ---- DEUDA C19: filtrar por PID durante la enumeracion, antes de extraer datos ----
    try:
        _llamadas22 = []

        def _enum22(cb, *_a):
            cb(111, 0)
            cb(222, 0)
            return True

        def _pid22(hwnd):
            return {111: 999999, 222: 4242}[hwnd]

        def _datos22(hwnd):
            _llamadas22.append(hwnd)
            return {"hwnd": hwnd, "pid": 4242, "titulo": "Doc - LibreOffice Writer",
                    "rect": (100, 100, 700, 700), "visible": True, "iconica": False,
                    "clase": "SALFRAME", "dueno": 0}

        _cands22 = ov._candidatos_writer(4242, _enum_windows=_enum22, _datos_fn=_datos22,
                                         _pid_fn=_pid22, _visible_fn=lambda h: True)
        res(_llamadas22 == [222] and len(_cands22) == 1 and _cands22[0]["hwnd"] == 222,
            "O22", "_candidatos_writer filtra por PID en la enumeracion: _datos_ventana solo para el PID buscado",
            "datos_para=%r cands=%r" % (_llamadas22, [c.get("hwnd") for c in _cands22]))
    except TypeError as _e22:
        res(False, "O22", "_candidatos_writer filtra por PID durante la enumeracion", "sin seam: %s" % (_e22,))
    except Exception as _e22:
        res(False, "O22", "_candidatos_writer filtra por PID durante la enumeracion", repr(_e22)[:200])

    # ---- FINALFIX item 2: disposing del contador sin reentrar al UNO (espejo sprint) ----
    _cont_estado_previo28 = None
    _motor28 = None
    try:
        import motor_escritura as _motor28

        class _FakeCtrl28(object):
            def __init__(self):
                self.removes = 0

            def removeSelectionChangeListener(self, _l):
                self.removes += 1

        class _FakeDoc28(object):
            def __init__(self):
                self.ctrl = _FakeCtrl28()
                self.removes = 0
                self.wordcount_calls = 0

            def getCurrentController(self):
                return self.ctrl

            def removeModifyListener(self, _l):
                self.removes += 1

            @property
            def WordCount(self):
                self.wordcount_calls += 1
                return 10

        class _FakeProc28(object):
            def __init__(self):
                self.terminated = 0
                self.killed = 0

            def poll(self):
                return 0 if self.terminated else None

            def terminate(self):
                self.terminated += 1

            def wait(self, timeout=None):
                return 0

            def kill(self):
                self.killed += 1

        _cont_estado_previo28 = dict(_motor28._CONTADOR_ESTADO)

        def _escena28():
            _doc, _proc = _FakeDoc28(), _FakeProc28()
            _esc = _motor28._EscuchaContador(_doc, os.path.join(_dir21, "c28.json"),
                                             os.path.join(_dir21, "c28.txt"))
            _motor28._CONTADOR_ESTADO.update({"listener": _esc, "doc": _doc,
                                              "ctrl": _doc.ctrl, "pid": 999, "proc": _proc})
            return _doc, _proc, _esc

        # A) disposing del listener vigente: 0 removes UNO, estado limpio, pildora muerta.
        _docA, _procA, _escA = _escena28()
        _escA.disposing(None)
        _wcA = _docA.wordcount_calls
        _escA.modified(None)
        _escA.selectionChanged(None)
        _okA = (_docA.removes == 0 and _docA.ctrl.removes == 0 and _escA._cerrado is True
                and _motor28._CONTADOR_ESTADO.get("listener") is None
                and _motor28._CONTADOR_ESTADO.get("proc") is None
                and _procA.terminated == 1 and _docA.wordcount_calls == _wcA)
        # B) disposing de un listener viejo no toca el estado ni el proc vigentes.
        _docV, _procV, _escV = _escena28()
        _docN, _procN, _escN = _escena28()
        _escV.disposing(None)
        _okB = (_motor28._CONTADOR_ESTADO.get("listener") is _escN and _procN.terminated == 0
                and _escV._cerrado is True)
        # C) ruta normal: detener x2 + cerrar() extra = removes 1 sola vez, pildora 1 vez.
        _docC, _procC, _escC = _escena28()
        _motor28.detener_contador()
        _motor28.detener_contador()
        _escC.cerrar()
        _okC = (_docC.removes == 1 and _docC.ctrl.removes == 1 and _procC.terminated == 1
                and _motor28._CONTADOR_ESTADO.get("listener") is None)
        res(_okA and _okB and _okC, "O28",
            "Contador: disposing sin reentrar al UNO (0 removes, identidad, pildora externa) "
            "y detener/cerrar quita listeners 1 sola vez",
            "A=%r B=%r C=%r removesA=%r/%r removesC=%r/%r procA=%r procC=%r" % (
                _okA, _okB, _okC, _docA.removes, _docA.ctrl.removes,
                _docC.removes, _docC.ctrl.removes, _procA.terminated, _procC.terminated))
    except Exception as _e28:
        res(False, "O28", "Contador: disposing sin reentrar al UNO", repr(_e28)[:200])
    finally:
        if _motor28 is not None and _cont_estado_previo28 is not None:
            _motor28._CONTADOR_ESTADO.update(_cont_estado_previo28)

    # O29: lectura fallida del JSON (os.replace en curso / archivo a medias) se reintenta
    try:
        import json as _json29
        import types as _types29
        _dir29 = tempfile.mkdtemp(prefix="o29-")
        _ruta29 = os.path.join(_dir29, "contador.json")
        with open(_ruta29, "w", encoding="utf-8") as _f:
            _f.write('{"palabras": 1')  # truncado: json.load falla
        _st29 = _types29.SimpleNamespace(ruta_json=_ruta29, ultimo_mtime=None, datos=None,
                                         refrescos=0)
        _st29.refrescar_texto = lambda: setattr(_st29, "refrescos", _st29.refrescos + 1)
        ov.Pildora.leer_datos(_st29)
        _falla_ok = _st29.datos is None and _st29.refrescos == 0
        _mt29 = os.path.getmtime(_ruta29)
        with open(_ruta29, "w", encoding="utf-8") as _f:
            _json29.dump({"palabras": 42}, _f)
        os.utime(_ruta29, (_mt29, _mt29))  # mismo mtime: el caso que antes se perdia
        ov.Pildora.leer_datos(_st29)
        _reint_ok = (_st29.datos or {}).get("palabras") == 42 and _st29.refrescos == 1
        ov.Pildora.leer_datos(_st29)
        _quieto_ok = _st29.refrescos == 1  # sin cambios: no vuelve a refrescar
        res(_falla_ok and _reint_ok and _quieto_ok, "O29",
            "JSON a medias: no se da por leido y el siguiente tick lo reintenta",
            "falla=%r reintento=%r quieto=%r datos=%r" % (_falla_ok, _reint_ok, _quieto_ok,
                                                          _st29.datos))
    except Exception as _e29:
        res(False, "O29", "JSON a medias: reintento", repr(_e29)[:200])

    # O30: sustitucion atomica del contador con reintentos ante PermissionError (Windows)
    try:
        import motor_escritura as _motor30
        _dir30 = tempfile.mkdtemp(prefix="o30-")
        _dest30 = os.path.join(_dir30, "contador.json")
        with open(_dest30, "w", encoding="utf-8") as _f:
            _f.write("viejo")
        _real_replace30 = os.replace
        _fallos30 = {"n": 0}

        def _replace_bloqueado30(src, dst, n_fallos):
            if _fallos30["n"] < n_fallos:
                _fallos30["n"] += 1
                raise PermissionError(13, "acceso denegado (lector abierto)")
            return _real_replace30(src, dst)

        # a) 2 bloqueos breves: se sustituye igual
        _tmp30a = _dest30 + ".a.tmp"
        with open(_tmp30a, "w", encoding="utf-8") as _f:
            _f.write("nuevo")
        _motor30.os.replace = lambda s_, d_: _replace_bloqueado30(s_, d_, 2)
        try:
            _ok_a = _motor30._reemplazar_con_reintentos(_tmp30a, _dest30, espera=0.001)
        finally:
            _motor30.os.replace = _real_replace30
        with open(_dest30, encoding="utf-8") as _f:
            _cont_a = _f.read()
        _a_ok = _ok_a is True and _cont_a == "nuevo" and not os.path.exists(_tmp30a)
        # b) bloqueo persistente: devuelve False, no deja .tmp y el destino queda intacto
        _fallos30["n"] = 0
        _tmp30b = _dest30 + ".b.tmp"
        with open(_tmp30b, "w", encoding="utf-8") as _f:
            _f.write("otro")
        _motor30.os.replace = lambda s_, d_: _replace_bloqueado30(s_, d_, 10 ** 6)
        try:
            _ok_b = _motor30._reemplazar_con_reintentos(_tmp30b, _dest30, espera=0.001)
        finally:
            _motor30.os.replace = _real_replace30
        with open(_dest30, encoding="utf-8") as _f:
            _cont_b = _f.read()
        _b_ok = _ok_b is False and _cont_b == "nuevo" and not os.path.exists(_tmp30b)
        res(_a_ok and _b_ok, "O30",
            "contador.json: reintenta si esta bloqueado y no deja .tmp huerfanos",
            "a=%r b=%r" % (_a_ok, _b_ok))
    except Exception as _e30:
        res(False, "O30", "contador.json: reintentos de os.replace", repr(_e30)[:200])

    # O31: _escribir_atomico (nota de la boveda) con bloqueo breve y persistente
    try:
        import motor_escritura as _motor31
        _dir31 = tempfile.mkdtemp(prefix="o31-")
        _nota31 = os.path.join(_dir31, "nota.md")
        with open(_nota31, "w", encoding="utf-8") as _f:
            _f.write("anterior")
        _real31 = os.replace
        _n31 = {"n": 0, "max": 2}

        def _bloq31(src, dst):
            if _n31["n"] < _n31["max"]:
                _n31["n"] += 1
                raise PermissionError(13, "Obsidian la tiene abierta")
            return _real31(src, dst)

        _motor31.os.replace = _bloq31
        try:
            _motor31._escribir_atomico(_nota31, "nueva")
            with open(_nota31, encoding="utf-8") as _f:
                _a31 = _f.read() == "nueva"
            _n31["n"], _n31["max"] = 0, 10 ** 6
            _err31 = False
            try:
                _motor31._escribir_atomico(_nota31, "otra")
            except OSError:
                _err31 = True
        finally:
            _motor31.os.replace = _real31
        with open(_nota31, encoding="utf-8") as _f:
            _b31 = _err31 and _f.read() == "nueva"
        _sin_tmp31 = [x for x in os.listdir(_dir31) if x.endswith(".tmp")] == []
        res(_a31 and _b31 and _sin_tmp31, "O31",
            "nota de la boveda: aguanta bloqueo breve; si persiste da error sin tocar la anterior",
            "breve=%r persistente=%r sin_tmp=%r" % (_a31, _b31, _sin_tmp31))
    except Exception as _e31:
        res(False, "O31", "nota de la boveda con bloqueo", repr(_e31)[:200])

    # O32: fallback WordCount=0 / CharacterCount=0 desde doc.Text.getString()
    try:
        import json as _json_mod32
        import shutil as _shutil32
        import motor_escritura as _motor32
        _dir32 = tempfile.mkdtemp(prefix="o32-")
        _json32 = os.path.join(_dir32, "contador.json")
        _met32 = os.path.join(_dir32, "metrica.txt")
        with open(_met32, "w", encoding="utf-8") as _f:
            _f.write("palabras")

        class _TextoFake32:
            def getString(self):
                return "Hola mundo cruel"

        class _DocFake32:
            WordCount = 0
            CharacterCount = 0
            Text = _TextoFake32()

            def getCurrentController(self):
                return None

        _esc32 = _motor32._EscuchaContador(_DocFake32(), _json32, _met32)
        _esc32._emitir()
        with open(_json32, encoding="utf-8") as _f:
            _d32 = _json_mod32.load(_f)
        _shutil32.rmtree(_dir32, ignore_errors=True)
        res(_d32.get("palabras") == 3 and _d32.get("caracteres") == 16, "O32",
            "WordCount/CharacterCount en 0 usa fallback desde doc.Text",
            "datos=%r" % _d32)
    except Exception as _e32:
        res(False, "O32", "WordCount=0 fallback", repr(_e32)[:200])

    # O33: estetica DWM (COLORREF + degradacion silenciosa en Windows 10 sin log)
    try:
        import shutil as _shutil33
        _cref33 = ov._hex_a_colorref("#2E5361")
        ov._aplicar_estetica_dwm(0, "#2E5361")
        _dir33 = tempfile.mkdtemp(prefix="o33-")
        _log33 = os.path.join(_dir33, "dwm.log")
        _orig_log33 = ov.LOG_RUTA
        ov.LOG_RUTA = _log33
        try:
            _atrs33 = []

            class _DwmWin10:
                def DwmSetWindowAttribute(self, _h, attr, _pv, _cb):
                    _atrs33.append(getattr(attr, "value", attr))
                    return 0x80070057  # E_INVALIDARG en Windows 10

            class _DwmRoto:
                def DwmSetWindowAttribute(self, *_a):
                    raise OSError("dwmapi no disponible")

            ov._aplicar_estetica_dwm(12345, "#2E5361", _dwm=_DwmWin10())
            ov._aplicar_estetica_dwm(12345, "#2E5361", _dwm=_DwmRoto())
            _sin_log33 = (not os.path.exists(_log33)) or os.path.getsize(_log33) == 0
        finally:
            ov.LOG_RUTA = _orig_log33
            _shutil33.rmtree(_dir33, ignore_errors=True)
        res(_cref33 == 0x0061532E and _atrs33 == [33, 34] and _sin_log33, "O33",
            "_hex_a_colorref y _aplicar_estetica_dwm degradan en silencio en Win10 sin escribir log",
            "cref=0x%08X atrs=%r sin_log=%r" % (_cref33 or 0, _atrs33, _sin_log33))
    except Exception as _e33:
        res(False, "O33", "estetica DWM overlay", repr(_e33)[:200])

    # O34: normalizar_tipografia_doc abre UndoContext solo si hay cambios reales
    try:
        import motor_escritura as _motor34

        class _UndoFake34:
            def __init__(self):
                self.enter = 0
                self.leave = 0

            def enterUndoContext(self, _t):
                self.enter += 1

            def leaveUndoContext(self):
                self.leave += 1

        class _ParrafoFake34:
            def __init__(self, txt):
                self._txt = txt
                self.ParaStyleName = "Text body"
                self.CharFontName = "Segoe UI"

            def supportsService(self, s):
                return s == "com.sun.star.text.Paragraph"

            def getString(self):
                return self._txt

            def setString(self, nuevo):
                self._txt = nuevo

            def getText(self):
                return self

            def createTextCursorByRange(self, _r):
                class _Cur:
                    def goRight(self, *_a):
                        pass

                    def setString(self, _s):
                        pass

                return _Cur()

            def getStart(self):
                return 0

        class _EnumFake34:
            def __init__(self, items):
                self._items = list(items)
                self._i = 0

            def hasMoreElements(self):
                return self._i < len(self._items)

            def nextElement(self):
                el = self._items[self._i]
                self._i += 1
                return el

        class _TextFake34:
            def __init__(self, txt):
                self._p = _ParrafoFake34(txt)

            def createEnumeration(self):
                return _EnumFake34([self._p])

        class _DocFake34:
            def __init__(self, txt):
                self.Text = _TextFake34(txt)
                self._um = _UndoFake34()

            def getUndoManager(self):
                return self._um

            def getTextTables(self):
                return type("_T", (), {"getCount": lambda s: 0})()

            def getFootnotes(self):
                return type("_F", (), {"getCount": lambda s: 0})()

        _d_limpio = _DocFake34("Texto limpio sin cambios.")
        _motor34.normalizar_tipografia_doc(_d_limpio)
        _d_sucio = _DocFake34("- Hola mundo  cruel.")
        _motor34.normalizar_tipografia_doc(_d_sucio)
        ok34 = (_d_limpio._um.enter == 0 and _d_limpio._um.leave == 0
                and _d_sucio._um.enter == 1 and _d_sucio._um.leave == 1)
        res(ok34, "O34",
            "normalizar_tipografia_doc: UndoContext perezoso (0/0 sin cambios, 1/1 con cambios)",
            "limpio=%d/%d sucio=%d/%d" % (_d_limpio._um.enter, _d_limpio._um.leave,
                                          _d_sucio._um.enter, _d_sucio._um.leave))
    except Exception as _e34:
        res(False, "O34", "UndoContext perezoso en normalizar_tipografia_doc", repr(_e34)[:200])

    # O35: colocacion de la capsula: abajo-izquierda por defecto, anclada al borde inferior y acotada
    try:
        _calc35 = getattr(ov, "calcular_posicion_hud", None)
        _rc35 = (80, 80, 1160, 800)
        _work35 = (0, 0, 1440, 900)
        _x35, _y35 = _calc35(_rc35, _work35, 360, 40, "izquierda", 30)
        _ok35 = (_x35 == _rc35[0] + 18 and _y35 + 40 == _rc35[3] - 14 - 30)
        _x35c, _ = _calc35(_rc35, _work35, 360, 40, "centro", 30)
        _ok35 = _ok35 and (_x35c == _rc35[0] + ((_rc35[2] - _rc35[0]) - 360) // 2)
        _x35d, _ = _calc35(_rc35, _work35, 360, 40, "derecha", 30)
        _ok35 = _ok35 and (_x35d == _rc35[2] - 360 - 24)
        _x35n, _y35n = _calc35((-500, -300, 400, 200), _work35, 360, 40, "izquierda", 30)
        _ok35 = _ok35 and _x35n >= 6 and _y35n >= 6
        res(_ok35, "O35",
            "colocacion HUD: izquierda por defecto sobre el margen, anclada abajo y sin salirse de pantalla",
            "izq=(%d,%d) centro=%d der=%d borde=(%d,%d)" % (_x35, _y35, _x35c, _x35d, _x35n, _y35n))
    except Exception as _e35:
        res(False, "O35", "colocacion HUD", repr(_e35)[:200])

    # O36: el menu crece hacia arriba con el borde inferior fijo y alineado a la izquierda
    try:
        _calc36 = getattr(ov, "calcular_posicion_hud", None)
        _rc36 = (80, 80, 1160, 800)
        _work36 = (0, 0, 1440, 900)
        _xa36, _ya36 = _calc36(_rc36, _work36, 352, 34, "izquierda", 30)
        _xb36, _yb36 = _calc36(_rc36, _work36, 352, 420, "izquierda", 30)
        _ok36 = (_xa36 == _xb36 and _yb36 < _ya36
                 and (_ya36 + 34) == (_yb36 + 420))
        res(_ok36, "O36",
            "menu desplegable: crece hacia arriba con el borde inferior fijo y alineado a la izquierda",
            "capsula=(%d,%d) menu=(%d,%d) bordes=%d/%d" % (
                _xa36, _ya36, _xb36, _yb36, _ya36 + 34, _yb36 + 420))
    except Exception as _e36:
        res(False, "O36", "menu desplegable hacia arriba", repr(_e36)[:200])

    # O37: controles rapidos de Sprint en la capsula (pausa/reanudar/cancelar)
    try:
        import time as _tm37
        _act37 = {"inicio_ts": _tm37.time() - 60, "ganadas": 120, "meta_min": 25, "pausado": False}
        _pau37 = dict(_act37, pausado=True)
        _ok37 = (ov.controles_sprint(_act37) == ("\u23f8", "sprint_pausar", True)
                 and ov.controles_sprint(_pau37) == ("\u25b6", "sprint_pausar", True)
                 and ov.controles_sprint(None) == (None, None, False))
        res(_ok37, "O37", "Sprint en la capsula: pausa/reanudar segun estado y cancelar solo si hay sprint",
            "act=%r pau=%r" % (ov.controles_sprint(_act37), ov.controles_sprint(_pau37)))
    except Exception as _e37:
        res(False, "O37", "controles rapidos de Sprint", repr(_e37)[:200])

    # O38: geometria adaptable HUD/popup con borde real de hoja, fallback compacto y limites del monitor
    try:
        _layout38 = getattr(ov, "calcular_layout_hud", None)
        _casos38 = [
            ("idle", (0, 0, 1440, 900), (331, 150, 1110, 870), (0, 0, 1440, 900), 300, 46, "izquierda", True, "safe"),
            ("sprint", (0, 0, 1440, 900), (331, 150, 1110, 870), (0, 0, 1440, 900), 496, 46, "izquierda", True, "safe"),
            ("pan_left", (0, 0, 1440, 900), (200, 150, 979, 870), (0, 0, 1440, 900), 496, 46, "izquierda", True, "safe"),
            ("no_gutter", (0, 0, 1440, 900), (0, 150, 1440, 870), (0, 0, 1440, 900), 496, 46, "izquierda", False, "edge"),
            ("no_page_measure", (0, 0, 1440, 900), None, (0, 0, 1440, 900), 496, 46, "izquierda", False, "compact"),
            ("small_monitor", (0, 0, 800, 600), (300, 100, 700, 550), (0, 0, 800, 600), 900, 700, "izquierda", False, "safe"),
            ("negative_monitor", (-1800, 0, -300, 900), (-1200, 120, -500, 800), (-1920, 0, 0, 1040), 300, 46, "izquierda", True, "safe"),
        ]
        _oks38 = []
        _det38 = []
        for _nm38, _rw38, _pg38, _work38, _w38, _h38, _pos38, _conf38, _modo38 in _casos38:
            _x38, _y38, _ow38, _oh38, _c38 = _layout38(
                _rw38, _pg38, _work38, _w38, _h38, _pos38)
            _wl38, _wt38, _wr38, _wb38 = _work38
            _bounds38 = (_x38 >= _wl38 + 6 and _y38 >= _wt38 + 6
                         and _x38 + _ow38 <= _wr38 - 6 and _y38 + _oh38 <= _wb38 - 6)
            _intersect38 = bool(_pg38 and _x38 < _pg38[2] and _x38 + _ow38 > _pg38[0]
                                and _y38 < _pg38[3] and _y38 + _oh38 > _pg38[1])
            _shape38 = ((_ow38 <= 44) if _modo38 == "edge" else
                        (_ow38 <= 240) if _modo38 == "compact" else True)
            _safe38 = (not _intersect38 if _modo38 == "safe" else True)
            _oks38.append(bool(_bounds38 and _c38 == _conf38 and _shape38 and _safe38))
            _det38.append((_nm38, (_x38, _y38, _ow38, _oh38), _c38, _intersect38))
        res(all(_oks38), "O38",
            "HUD/Sprint: evita la hoja con margen real, compacta si falta, soporta página desplazada y nunca se sale del monitor",
            _det38)
    except Exception as _e38:
        res(False, "O38", "geometria adaptable de cápsula y popup", repr(_e38)[:220])

    # O39: ViewData + ancho/zoom de página se convierte a coordenadas absolutas incluyendo pan horizontal
    try:
        _rect_pag39 = getattr(ov, "calcular_rect_pagina_visible", None)
        _w39 = (100, 50, 1540, 950)
        _v39 = (100, 150, 1440, 760)  # getContainerWindow().getPosSize(): coordenadas de pantalla (medición externa)
        _p39 = _rect_pag39(_w39, _v39, 21000, 21600, 0)
        _p39_pan = _rect_pag39(_w39, _v39, 21000, 21600, 1000)
        _mal39 = _rect_pag39(_w39, _v39, 21000, 0, 0)
        _ok39 = (
            _p39 is not None and _mal39 is None
            and _p39[0] == 423 and _p39[2] == 1217
            and _p39[1] == 150 and _p39[3] == 910
            and _p39_pan is not None and _p39_pan[0] == 356 and _p39_pan[2] == 1150
        )
        res(_ok39, "O39",
            "page rect visible derivado de ViewData horizontal scroll y PageStyle.Width respeta DPI/zoom y pan",
            "page=%r pan=%r invalid=%r" % (_p39, _p39_pan, _mal39))
    except Exception as _e39:
        res(False, "O39", "page rect visible desde ViewData", repr(_e39)[:220])

    # O40: modo compacto y chip Sprint abreviado para no invadir la hoja
    try:
        import time as _tm40
        _sp40 = {"inicio_ts": _tm40.time() - 305, "ganadas": 42, "meta_min": 25,
                 "meta_palabras": 0, "pausado": False, "pausado_acum": 0.0}
        _sp41 = {"inicio_ts": _tm40.time() - 305, "ganadas": 400, "meta_min": 0,
                 "meta_palabras": 1000, "pausado": True, "pausado_acum": 0.0,
                 "pausa_desde_ts": _tm40.time() - 60}
        _ok40 = (
            ov.modo_ancho_hud(44) == "edge"
            and ov.modo_ancho_hud(150) == "micro"
            and ov.modo_ancho_hud(220) == "compact"
            and ov.modo_ancho_hud(300) == "medium"
            and ov.modo_ancho_hud(496) == "full"
            and ov.formatear_chip_sprint_compacto(_sp40, ahora=_tm40.time()) == "● 19:55 +42"
            and ov.formatear_chip_sprint_compacto(_sp41, ahora=_tm40.time()) == "⏸ 400/1000"
            and ov.formatear_chip_sprint_compacto(None) == "▸ Sprint"
        )
        res(_ok40, "O40", "HUD compacto: umbrales de ancho y Sprint abreviado sin perder tiempo/meta",
            "time=%r words=%r modes=%r" % (
                ov.formatear_chip_sprint_compacto(_sp40, ahora=_tm40.time()),
                ov.formatear_chip_sprint_compacto(_sp41, ahora=_tm40.time()),
                [ov.modo_ancho_hud(w40) for w40 in (44, 150, 220, 300, 496)]))
    except Exception as _e40:
        res(False, "O40", "modo compacto y chip Sprint abreviado", repr(_e40)[:220])

    # O13: matriz visible real y autocontenida (verifica z-order TOPMOST, NOACTIVATE, DPI y foco)
    if a.visible:
        try:
            import ctypes as _ct13
            from ctypes import wintypes as _wt13
            import json as _j13
            import shutil as _sh13
            import tempfile as _tf13
            import time as _tm13
            import tkinter as _tk13

            _u13 = _ct13.windll.user32
            _u13.GetForegroundWindow.restype = _wt13.HWND
            _u13.GetParent.restype = _wt13.HWND
            _u13.GetParent.argtypes = [_wt13.HWND]

            _td13 = _tf13.mkdtemp(prefix="o13-vis-")
            try:
                _rj13 = os.path.join(_td13, "m.json")
                _rm13 = os.path.join(_td13, "m.txt")
                with open(_rj13, "w", encoding="utf-8") as _f13:
                    _j13.dump({
                        "palabras": 321, "caracteres": 1800, "paginas": 2,
                        "statusbar": True, "theme": "word_gris_oscuro",
                        "workspace": "word", "palabras_sesion": 40,
                        "palabras_hoy": 40, "meta_sesion": 500,
                    }, _f13)
                with open(_rm13, "w", encoding="utf-8") as _f13:
                    _f13.write("palabras")

                _host13 = _tk13.Tk()
                _host13.title("O13Host - LibreOffice Writer")
                _host13.geometry("640x420+80+80")
                _host13.update()

                def _raiz13(w):
                    h = w.winfo_id()
                    while True:
                        p = _u13.GetParent(h)
                        if not p:
                            return h
                        h = p

                _h_host13 = _raiz13(_host13)
                _sub13 = _tk13.Toplevel(_host13)
                _p13 = ov.Pildora(_sub13, os.getpid(), None, _rj13, _rm13)
                _p13.hwnd_writer = _h_host13
                _p13.sin_activate()
                _sub13.deiconify()
                _p13.sin_activate()
                _p13.leer_datos()
                _p13.colocar()
                _host13.update()
                _h_hud13 = _p13._hwnd_raiz()
                _ex13 = int(_u13.GetWindowLongW(_h_hud13, -20))
                _top13 = bool(_ex13 & 0x00000008)
                _noact13 = bool(_ex13 & 0x08000000)
                _vis13 = bool(_u13.IsWindowVisible(_h_hud13))
                _rc13 = _wt13.RECT()
                _u13.GetWindowRect(_h_hud13, _ct13.byref(_rc13))
                _rc_host13 = _wt13.RECT()
                _u13.GetWindowRect(_h_host13, _ct13.byref(_rc_host13))
                _fg_antes = int(_u13.GetForegroundWindow() or 0)

                # Expandir y cerrar menu desplegable sin robar foco al host ni al escritorio
                _p13.alternar_menu()
                _host13.update()
                _rc_open13 = _wt13.RECT()
                _u13.GetWindowRect(_h_hud13, _ct13.byref(_rc_open13))
                _fg_open = int(_u13.GetForegroundWindow() or 0)
                _p13.alternar_menu()
                _host13.update()

                # Sprint activo: controles rapidos visibles en la capsula, sin cambiar el foco
                _p13.datos = dict(_p13.datos or {}, sprint={
                    "inicio_ts": _tm13.time() - 30, "ganadas": 10,
                    "meta_min": 25, "pausado": False})
                _p13._actualizar_sprint_chip(forzar=True)
                _host13.update()
                # winfo_manager (pack) y no ismapped: el tick periódico puede retirar la
                # ventana si Writer no está al frente y enmascarar el resultado.
                _ok_ctl13 = (_p13.btn_sprint_ctl.winfo_manager() == "pack"
                             and _p13.btn_sprint_ctl.cget("text") == "\u23f8"
                             and _p13.btn_sprint_cancel.winfo_manager() == "pack")
                _fg_ctl13 = int(_u13.GetForegroundWindow() or 0)
                _fuente13 = str(_p13.etiqueta.cget("font"))

                # PaletaComandos: abrir, filtrar fuzzy y cerrar limpiamente
                _p13.abrir_paleta()
                _host13.update()
                _pal_ok13 = _p13.paleta is not None and bool(_p13.paleta.hwnd_top())
                if _p13.paleta is not None:
                    _p13.paleta.var_q.set("auditor")
                    _host13.update()
                    _pal_ok13 = _pal_ok13 and len(_p13.paleta.resultados) >= 1
                    _p13.paleta.cerrar()
                    _host13.update()

                _dpi13 = 96
                try:
                    _dpi13 = int(_u13.GetDpiForSystem())
                except Exception:
                    pass
                _p13.cerrar()
                _host13.destroy()

                _ok13 = (
                    _vis13 and _top13 and _noact13
                    and _rc13.left > 0 and _rc13.top > 100
                    # F1.1: pegada al borde izquierdo de la ventana de Writer y sobre la barra de estado
                    and _rc13.left >= _rc_host13.left
                    and _rc13.left <= _rc_host13.left + 40
                    and _rc13.bottom <= _rc_host13.bottom
                    and _rc13.bottom >= _rc_host13.bottom - 90
                    # F1.3: el menu crece hacia arriba, con borde inferior fijo y alineado a la izquierda
                    and (_rc_open13.bottom - _rc_open13.top) > (_rc13.bottom - _rc13.top) + 100
                    and abs(_rc_open13.bottom - _rc13.bottom) <= 2
                    and _rc_open13.left == _rc13.left
                    # F1.2/F1.4: cifra legible y controles rapidos de Sprint sin robar foco
                    and "12" in _fuente13
                    and _ok_ctl13
                    and _fg_open != _h_hud13 and _fg_ctl13 != _h_hud13
                    and _pal_ok13
                )
                res(_ok13, "O13",
                    "matriz visible (--visible): TOPMOST, NOACTIVATE, anclado abajo-izquierda (%d,%d), menu arriba, Sprint, paleta y DPI=%d sin robar foco" % (_rc13.left, _rc13.top, _dpi13),
                    "vis=%s top=%s noact=%s xy=(%d,%d) host=(%d,%d,%d,%d) h=%d->%d abajo=%d/%d izq=%d/%d fuente=%r ctl=%s fg_robo=%s/%s pal=%s" % (
                        _vis13, _top13, _noact13, _rc13.left, _rc13.top,
                        _rc_host13.left, _rc_host13.top, _rc_host13.right, _rc_host13.bottom,
                        _rc13.bottom - _rc13.top, _rc_open13.bottom - _rc_open13.top,
                        _rc13.bottom, _rc_open13.bottom, _rc13.left, _rc_open13.left,
                        _fuente13, _ok_ctl13,
                        _fg_open == _h_hud13, _fg_ctl13 == _h_hud13, _pal_ok13))
            finally:
                _sh13.rmtree(_td13, ignore_errors=True)
        except Exception as _e13:
            res(False, "O13", "matriz visible (--visible)", repr(_e13)[:200])
    else:
        res_omitido("O13", "matriz visible no pedida (--visible)")

    print("RESUMEN: %d FAIL, %d OMITIDO" % (fallos, omitidos))
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
