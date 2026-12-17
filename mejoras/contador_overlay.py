# -*- coding: utf-8 -*-
r"""HUD flotante Aquarius («Aquarius ▾») y Paleta de Comandos («Ctrl+Alt+A»).

Ventana externa sin bordes (Tk), con estilos Win32 WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW para no
robar jamás el foco mientras acompaña a LibreOffice Writer. Acabado nativo nítido para Windows 10
con bordes explícitos de 1px (y degradación silenciosa de atributos DWM en Win11).
Se comunica por archivos JSON sin depender de UNO en el proceso externo.

Uso:
  pythonw contador_overlay.py --pid <PID soffice.bin> --json <metricas.json> --metrica <metrica.txt>
                              [--rect x,y,w,h] [--log <ruta.log>] [--perfil <user_dir>]
                              [--cmd <aquarius-cmd.json>] [--resp <aquarius-resp.json>]
"""
import argparse
import ctypes
import datetime
import json
import os
import sys
import time
import unicodedata
import tkinter as tk
from ctypes import wintypes

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
try:
    gdi32 = ctypes.windll.gdi32
    gdi32.CreateRoundRectRgn.restype = wintypes.HRGN
    gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
    gdi32.DeleteObject.restype = wintypes.BOOL
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    user32.SetWindowRgn.restype = ctypes.c_int
    user32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
except Exception:
    gdi32 = None

WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
GWL_EXSTYLE = -20
GW_OWNER = 4

user32.GetWindow.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetParent.restype = wintypes.HWND
user32.GetParent.argtypes = [wintypes.HWND]

METRICAS = [
    ("paginas", "Páginas"),
    ("palabras", "Palabras"),
    ("caracteres", "Caracteres"),
    ("sin_espacios", "Caracteres sin espacios"),
]

ESPACIOS_ETIQUETAS = [
    ("word", "Word Ribbon (Estándar)"),
    ("word_compacto", "Word Compacto"),
    ("clasico", "Writer Clásico"),
    ("aquarius", "Aquarius Minimalista"),
    ("concentracion", "Modo Concentración (Ctrl+Alt+Shift+F)"),
]

_DEFECTO_OVERLAY = {
    "fondo": "#111C24",
    "superficie": "#172530",
    "borde": "#2E5361",
    "texto": "#9FE3D6",
    "fila": "#D8E6E8",
    "muted": "#8FA6AD",
    "hover": "#16222C",
    "accent": "#175E68",
    "accent_soft": "#163540",
    "ok": "#34D399",
    "ok_soft": "#123029",
    "warn": "#FBBF24",
    "warn_soft": "#362B16",
    "sprint": "#8FA6AD",
    "progress_bg": "#1B2A35",
    "progress_fg": "#8FD8B4",
    "swatch_bg": "#0D141B",
    "swatch_doc": "#111B24",
    "swatch_border": "#243B4A",
}

POSICIONES_HUD = ("izquierda", "centro", "derecha")
POSICIONES_ETIQUETAS = {"centro": "Centro", "izquierda": "Izquierda", "derecha": "Derecha"}


def _cargar_estudio():
    try:
        import importlib.util
        ruta = os.path.join(AQUI, "estudio_temas.py")
        if os.path.exists(ruta):
            spec = importlib.util.spec_from_file_location("estudio_temas_ov", ruta)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    except Exception:
        pass
    return None


def _colores_overlay(tema_id=None):
    ruta = os.path.join(AQUI, "aquarius_theme.json")
    try:
        if tema_id:
            et = _cargar_estudio()
            if et is not None and os.path.exists(ruta):
                t = et.resolver_tema(tema_id, ruta)
                ov = t.get("overlay") or {}
                if ov:
                    res = dict(_DEFECTO_OVERLAY)
                    res.update({k: v for k, v in ov.items() if v})
                    return res
        with open(ruta, encoding="utf-8") as f:
            ov = json.load(f).get("overlay") or {}
        res = dict(_DEFECTO_OVERLAY)
        res.update({k: ov[k] for k in ov if ov.get(k)})
        return res
    except Exception:
        return dict(_DEFECTO_OVERLAY)


COLORES_OVERLAY = _colores_overlay()

LOG_RUTA = None
LOG_MAX_BYTES = 262144
LOG_COPIAS = 2
LOG_MSG_MAX_BYTES = 4096
LOG_CAP_DURO_BYTES = 1048576


def rotar_log(ruta, max_bytes=None, copias=None):
    if max_bytes is None:
        max_bytes = LOG_MAX_BYTES
    if copias is None:
        copias = LOG_COPIAS
    try:
        size = os.path.getsize(ruta)
    except OSError:
        return False
    if size <= max_bytes:
        return False
    try:
        if copias and copias >= 1:
            viejo = "%s.%d" % (ruta, copias)
            if os.path.exists(viejo):
                os.remove(viejo)
            for i in range(copias - 1, 0, -1):
                src = "%s.%d" % (ruta, i)
                if os.path.exists(src):
                    os.replace(src, "%s.%d" % (ruta, i + 1))
            os.replace(ruta, ruta + ".1")
        else:
            os.remove(ruta)
        return True
    except OSError:
        return False


def _truncar_log_a_cap(ruta, cap=None):
    if cap is None:
        cap = LOG_CAP_DURO_BYTES
    try:
        if os.path.getsize(ruta) <= cap:
            return False
        with open(ruta, "rb") as f:
            f.seek(-cap, os.SEEK_END)
            cola = f.read()
        with open(ruta, "wb") as f:
            f.write(cola)
        return True
    except OSError:
        return False


def log(msg):
    if not LOG_RUTA:
        return
    try:
        carpeta = os.path.dirname(os.path.abspath(LOG_RUTA))
        if carpeta and not os.path.isdir(carpeta):
            os.makedirs(carpeta, exist_ok=True)
        rotar_log(LOG_RUTA)
        txt = str(msg).encode("utf-8", "ignore")[:LOG_MSG_MAX_BYTES].decode("utf-8", "ignore")
        with open(LOG_RUTA, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"), txt))
        _truncar_log_a_cap(LOG_RUTA)
    except Exception:
        pass


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def _pid_de(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _rect(hwnd):
    try:
        r = RECT()
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) == 0:
            return (r.left, r.top, r.right, r.bottom)
    except Exception:
        pass
    try:
        c = RECT()
        if user32.GetClientRect(hwnd, ctypes.byref(c)):
            tl = wintypes.POINT(0, 0)
            br = wintypes.POINT(c.right, c.bottom)
            user32.ClientToScreen(hwnd, ctypes.byref(tl))
            user32.ClientToScreen(hwnd, ctypes.byref(br))
            return (tl.x, tl.y, br.x, br.y)
    except Exception:
        pass
    r = RECT()
    if user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return (r.left, r.top, r.right, r.bottom)
    return None


_WNDPROC_TYPE = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


def _pid_vivo(pid):
    try:
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, int(pid))
        if not h:
            return False
        codigo = wintypes.DWORD(0)
        ok = k32.GetExitCodeProcess(h, ctypes.byref(codigo))
        k32.CloseHandle(h)
        return bool(ok) and codigo.value == 259
    except Exception:
        return True


user32.CallWindowProcW.restype = ctypes.c_ssize_t
user32.CallWindowProcW.argtypes = [ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                   ctypes.c_size_t, ctypes.c_ssize_t]


class _SubclaseNoActivate:
    def __init__(self, hwnd):
        self.hwnd = hwnd
        user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        self.orig = user32.GetWindowLongPtrW(hwnd, -4)
        self.callback = _WNDPROC_TYPE(self._proc)
        ptr = ctypes.cast(self.callback, ctypes.c_void_p).value
        user32.SetWindowLongPtrW(hwnd, -4, ptr)

    def _proc(self, hwnd, msg, wp, lp):
        if msg == 0x0021:  # WM_MOUSEACTIVATE
            return 3  # MA_NOACTIVATE
        return user32.CallWindowProcW(self.orig, hwnd, msg, wp, lp)

    def restaurar(self):
        if not self.orig:
            return
        try:
            if user32.IsWindow(self.hwnd):
                user32.SetWindowLongPtrW(self.hwnd, -4, self.orig)
        except Exception:
            pass
        self.orig = 0


SEPARADORES_TITULO_WRITER = "-—–•·"


def es_ventana_writer(c):
    if c.get("dueno"):
        return False
    if (c.get("clase") or "") == "#32770":
        return False
    titulo = (c.get("titulo") or "").strip().lower()
    if titulo == "libreoffice writer":
        return True
    sufijo = "libreoffice writer"
    if not titulo.endswith(sufijo):
        return False
    previo = titulo[:-len(sufijo)].rstrip()
    return bool(previo) and previo[-1] in SEPARADORES_TITULO_WRITER


def elegir_writer(candidatos, pid, rect_ref):
    validos = []
    for c in candidatos or []:
        try:
            if c.get("pid") != pid or not c.get("visible") or c.get("iconica"):
                continue
            rc = c.get("rect")
            if not rc or len(rc) != 4 or rc[2] <= rc[0] or rc[3] <= rc[1]:
                continue
            if not es_ventana_writer(c):
                continue
            validos.append(c)
        except Exception:
            continue
    if not validos:
        return None
    if rect_ref:
        def clave(c):
            dist = (abs(c["rect"][0] - rect_ref[0]) + abs(c["rect"][1] - rect_ref[1])
                    + abs((c["rect"][2] - c["rect"][0]) - rect_ref[2])
                    + abs((c["rect"][3] - c["rect"][1]) - rect_ref[3]))
            return (dist, c["hwnd"] or 0)
        return min(validos, key=clave)["hwnd"]
    if len(validos) != 1:
        return None
    return validos[0]["hwnd"]


def adquirir_writer(candidatos, pid, rect_ref):
    hwnd = elegir_writer(candidatos, pid, rect_ref)
    if hwnd is None:
        return (None, rect_ref)
    return (hwnd, None)


def sigue_siendo_writer(c, pid):
    if not c:
        return False
    try:
        return c.get("pid") == pid and es_ventana_writer(c)
    except Exception:
        return False


def _datos_ventana(hwnd):
    try:
        if not hwnd or not user32.IsWindow(hwnd):
            return None
        rc = _rect(hwnd)
        if not rc:
            return None
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        titulo_buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, titulo_buf, 512)
        try:
            dueno = user32.GetWindow(hwnd, GW_OWNER) or 0
        except Exception:
            dueno = 0
        return {"hwnd": hwnd, "pid": _pid_de(hwnd), "titulo": titulo_buf.value,
                "rect": rc, "visible": bool(user32.IsWindowVisible(hwnd)),
                "iconica": bool(user32.IsIconic(hwnd)), "clase": buf.value, "dueno": dueno}
    except Exception:
        return None


def _candidatos_writer(pid, _enum_windows=None, _datos_fn=None, _pid_fn=None, _visible_fn=None):
    enum_windows = _enum_windows or user32.EnumWindows
    datos_fn = _datos_fn or _datos_ventana
    pid_fn = _pid_fn or _pid_de
    visible_fn = _visible_fn or (lambda h: bool(user32.IsWindowVisible(h)))
    candidatos = []

    def cb(hwnd, _):
        try:
            if pid_fn(hwnd) != pid:
                return True
            if not visible_fn(hwnd):
                return True
            datos = datos_fn(hwnd)
            if datos and datos["pid"] == pid:
                candidatos.append(datos)
            return True
        except Exception:
            return True

    CALLBACK = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    enum_windows(CALLBACK(cb), 0)
    return candidatos


def debe_verse(fg, hwnd_writer, hwnd_pildora, iconica, hwnd_paleta=None):
    if iconica or not hwnd_writer:
        return False
    if hwnd_paleta and fg == hwnd_paleta:
        return True
    return fg == hwnd_writer or fg == hwnd_pildora


def buscar_writer(pid, rect_ref):
    return elegir_writer(_candidatos_writer(pid), pid, rect_ref)


def _hex_a_colorref(hexcol):
    h = (hexcol or "").lstrip("#")
    if len(h) != 6:
        return None
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return None
    return (b << 16) | (g << 8) | r


def _aplicar_estetica_dwm(hwnd, hex_borde, _dwm=None):
    """Aplica atributos DWM opcionales (Win11); en Windows 10 degrada silenciosamente."""
    if not hwnd:
        return
    try:
        dwm = _dwm if _dwm is not None else ctypes.windll.dwmapi
    except Exception:
        return
    try:
        pref = ctypes.c_int(3)
        dwm.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            wintypes.DWORD(33),
            ctypes.byref(pref),
            wintypes.DWORD(ctypes.sizeof(pref)),
        )
    except Exception:
        pass
    cref = _hex_a_colorref(hex_borde)
    if cref is not None:
        try:
            bcol = ctypes.c_uint32(cref)
            dwm.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                wintypes.DWORD(34),
                ctypes.byref(bcol),
                wintypes.DWORD(ctypes.sizeof(bcol)),
            )
        except Exception:
            pass


def _aplicar_region_redondeada(hwnd, w, h, radio=18):
    """Recorta esquinas redondeadas nativas en Windows sin interferir con tests sin HWND."""
    if not hwnd or gdi32 is None or w < 12 or h < 12:
        return
    try:
        r = max(4, min(int(radio), int(w // 2), int(h // 2)))
        hrgn = gdi32.CreateRoundRectRgn(0, 0, int(w) + 1, int(h) + 1, r, r)
        if hrgn:
            if not user32.SetWindowRgn(wintypes.HWND(hwnd), hrgn, True):
                gdi32.DeleteObject(hrgn)
    except Exception:
        pass


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def _area_trabajo_ventana(hwnd):
    if not hwnd:
        return None
    try:
        user32.MonitorFromWindow.restype = wintypes.HANDLE
        user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        user32.GetMonitorInfoW.restype = wintypes.BOOL
        user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MONITORINFO)]
        hmon = user32.MonitorFromWindow(wintypes.HWND(hwnd), 2)
        if not hmon:
            return None
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return None
        r = mi.rcWork
        return (r.left, r.top, r.right, r.bottom)
    except Exception:
        return None


def calcular_rect_pagina_visible(rect_writer, view_rect, page_width_100mm,
                                 visible_width_twips, scroll_x_twips=0):
    """Deriva el rect visible de papel desde la vista Writer y su desplazamiento horizontal.

    `view_rect` usa getContainerWindow().getPosSize(): en Writer visible esas
    coordenadas son de pantalla (coinciden con getLocationOnScreen); se conserva
    un fallback relativo para valores headless cerca de (0,0).
    `visible_width_twips` y `scroll_x_twips` son los campos 5 y 3 del ViewData probado
    en esta versión. Devuelve None ante datos ausentes/inválidos para activar fallback.
    """
    try:
        wl, wt, wr, wb = (int(v) for v in rect_writer)
        vx, vy, vw, vh = (int(v) for v in view_rect)
        page_w = float(page_width_100mm)
        visible_twips = float(visible_width_twips)
        scroll_twips = float(scroll_x_twips or 0)
        if vw <= 0 or vh <= 0 or page_w <= 0 or visible_twips <= 0:
            return None

        def _a_pantalla(valor, minimo, maximo):
            if minimo <= valor <= maximo:
                return valor
            if 0 <= valor <= (maximo - minimo):
                return minimo + valor
            return None

        ox = _a_pantalla(vx, wl, wr)
        oy = _a_pantalla(vy, wt, wb)
        if ox is None or oy is None:
            return None
        escala = vw / visible_twips
        ancho_twips = page_w * 1440.0 / 2540.0
        ancho_px = ancho_twips * escala
        if ancho_px <= 0:
            return None
        left = ox + (vw - ancho_px) / 2.0 - scroll_twips * escala
        right = left + ancho_px
        return (int(round(left)), int(oy), int(round(right)), int(oy + vh))
    except Exception:
        return None


def calcular_layout_hud(rect_writer, rect_pagina, area_trabajo, ancho_solicitado,
                        alto_solicitado, posicion="izquierda", ancho_minimo=44,
                        elevacion=10):
    """Coloca/compacta HUD o popup sin cruzar la hoja cuando hay gutter medido.

    Devuelve `(x, y, ancho, alto, confianza)`. confianza=True significa que la
    página fue medida y la ventana cabe entera en un gutter; sin ese dato se usa
    un fallback compacto y se marca False.
    """
    try:
        l, t, r, b = (int(v) for v in rect_writer)
        wl, wt, wr, wb = (int(v) for v in (area_trabajo or rect_writer))
        req_w, req_h = max(1, int(ancho_solicitado)), max(1, int(alto_solicitado))
        min_w = max(1, int(ancho_minimo))
    except Exception:
        return (0, 0, 44, 44, False)

    max_w = max(1, wr - wl - 12)
    max_h = max(1, wb - wt - 12)
    ancho = min(req_w, max_w)
    alto = min(req_h, max_h)
    recortado = ancho != req_w or alto != req_h
    gap = 8
    candidato_izq = max(wl + 6, l + 18)
    candidato_der = max(wl + 6, r - ancho - 24)
    confianza = False

    if rect_pagina:
        try:
            pl, _pt, pr, _pb = (int(v) for v in rect_pagina)
        except Exception:
            rect_pagina = None
        else:
            avail_izq = max(0, min(wr - 6, pl - gap) - candidato_izq)
            x_der = max(wl + 6, pr + gap)
            avail_der = max(0, wr - 6 - x_der)
            orden = ("izquierda", "derecha")
            if posicion == "derecha":
                orden = ("derecha", "izquierda")
            elif posicion == "centro":
                orden = (("izquierda", "derecha") if avail_izq >= avail_der
                         else ("derecha", "izquierda"))

            anchos = {"izquierda": avail_izq, "derecha": avail_der}
            xs = {"izquierda": candidato_izq, "derecha": x_der}
            lado = next((p for p in orden if anchos[p] >= req_w), None)
            if lado is None:
                lado = next((p for p in orden if anchos[p] >= min_w), None)
            if lado is not None:
                ancho = min(req_w, anchos[lado])
                x = xs[lado]
                confianza = True
            else:
                # No hay gutter suficiente: mantener una pestaña pequeña en el borde
                # inferior preferido, en vez de extender la barra larga sobre la hoja.
                ancho = min(min_w, max_w)
                x = wl + 6 if posicion != "derecha" else wr - ancho - 6
                confianza = False
    else:
        ancho = min(ancho, 240)
        if posicion == "derecha":
            x = r - ancho - 24
        elif posicion == "centro":
            x = l + max(18, ((r - l) - ancho) // 2)
        else:
            x = l + 18

    x = max(wl + 6, min(int(x), wr - ancho - 6))
    bottom = min(b - int(elevacion), wb - 6)
    y = max(wt + 6, bottom - alto)
    if y + alto > wb - 6:
        alto = max(1, wb - 6 - y)
        confianza = False
    if recortado:
        confianza = False
    return (int(x), int(y), int(ancho), int(alto), bool(confianza))


def calcular_posicion_hud(rect_writer, area_trabajo, ancho, alto,
                          posicion="izquierda", elevacion=10):
    """Posicion (x, y) de la capsula HUD dentro de la ventana de Writer.

    - izquierda (por defecto): pegada al borde izquierdo, sobre el margen oscuro.
    - centro / derecha: variantes conservadas para el selector.
    El borde INFERIOR queda fijo (arriba de la barra de estado), asi que cualquier
    menu que aumente 'alto' se despliega hacia arriba y no tapa la linea de escritura.
    Se acota al area de trabajo del monitor para no salirse de la pantalla.
    """
    l, t, r, b = (int(v) for v in rect_writer)
    w, h = max(1, int(ancho)), max(1, int(alto))
    if posicion == "izquierda":
        x = l + 18
    elif posicion == "derecha":
        x = r - w - 24
    else:
        x = l + max(18, ((r - l) - w) // 2)
    y = b - 14 - int(elevacion) - h
    if area_trabajo:
        wl, wt, wr, wb = (int(v) for v in area_trabajo)
        x = max(wl + 6, min(x, wr - w - 6))
        y = max(wt + 6, min(y, wb - h - 6))
    return (x, y)


def aplicar_noactivate(hwnd):
    user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    estilo = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, estilo | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
    try:
        user32.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        user32.SetWindowPos.restype = wintypes.BOOL
        # HWND_TOPMOST (-1) + SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED
        user32.SetWindowPos(
            wintypes.HWND(hwnd), wintypes.HWND(-1),
            0, 0, 0, 0, 0x0002 | 0x0001 | 0x0010 | 0x0020,
        )
    except Exception:
        pass


def _devolver_foco_hwnd(hwnd_origen, hwnd_destino):
    if not hwnd_destino:
        return
    try:
        fg = user32.GetForegroundWindow()
        if hwnd_origen and fg != hwnd_origen:
            return
        user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
        user32.AttachThreadInput.restype = wintypes.BOOL
        user32.BringWindowToTop.argtypes = [wintypes.HWND]
        user32.BringWindowToTop.restype = wintypes.BOOL
        tid_fg = wintypes.DWORD()
        user32.GetWindowThreadProcessId(fg or hwnd_origen or hwnd_destino, ctypes.byref(tid_fg))
        tid_actual = kernel32.GetCurrentThreadId()
        if tid_fg.value and tid_fg.value != tid_actual:
            user32.AttachThreadInput(tid_actual, tid_fg.value, True)
        try:
            user32.BringWindowToTop(hwnd_destino)
            user32.SetForegroundWindow(hwnd_destino)
        finally:
            if tid_fg.value and tid_fg.value != tid_actual:
                user32.AttachThreadInput(tid_actual, tid_fg.value, False)
    except Exception:
        pass


def fmt_num(n):
    return "{:,}".format(int(n)).replace(",", ".")


def plural(n, sing, plu):
    return sing if int(n) == 1 else plu


# ------------------------------------------------------------------ Paleta de Comandos Fuzzy

CATALOGO_COMANDOS_BASE = [
    {"id": "auditor", "titulo": "Auditor de prosa (ecos, -mente, ritmo, comillas)", "categoria": "Editorial", "atajo": "", "payload": {"accion": "abrir_auditor_prosa"}},
    {"id": "pulir", "titulo": "Pulir diálogos y tipografía (estilo configurado)", "categoria": "Editorial", "atajo": "", "payload": {"accion": "pulir_dialogos"}},
    {"id": "pulir_raya", "titulo": "Pulir diálogos con raya española (—)", "categoria": "Editorial", "atajo": "", "payload": {"accion": "pulir_dialogos", "estilo": "raya"}},
    {"id": "pulir_angulares", "titulo": "Pulir diálogos con comillas angulares («»)", "categoria": "Editorial", "atajo": "", "payload": {"accion": "pulir_dialogos", "estilo": "angulares"}},
    {"id": "pulir_inglesas", "titulo": "Pulir diálogos con comillas inglesas (“”)", "categoria": "Editorial", "atajo": "", "payload": {"accion": "pulir_dialogos", "estilo": "inglesas"}},
    {"id": "tinta", "titulo": "Restablecer tinta automática (sanear colores)", "categoria": "Editorial", "atajo": "", "payload": {"accion": "restablecer_tinta"}},
    {"id": "tts", "titulo": "Leer en voz alta (Play / Stop local)", "categoria": "Revisión", "atajo": "", "payload": {"accion": "leer_en_voz_toggle"}},
    {"id": "sprint", "titulo": "Sprint de escritura (iniciar o terminar)", "categoria": "Productividad", "atajo": "Ctrl+Alt+Shift+S", "payload": {"accion": "sprint_toggle"}},
    {"id": "sprint_25", "titulo": "Sprint rápido: 25 minutos", "categoria": "Productividad", "atajo": "", "payload": {"accion": "sprint_iniciar", "meta_min": 25, "meta_palabras": 0}},
    {"id": "sprint_15", "titulo": "Sprint rápido: 15 minutos", "categoria": "Productividad", "atajo": "", "payload": {"accion": "sprint_iniciar", "meta_min": 15, "meta_palabras": 0}},
    {"id": "sprint_500", "titulo": "Sprint por meta: 500 palabras", "categoria": "Productividad", "atajo": "", "payload": {"accion": "sprint_iniciar", "meta_min": 0, "meta_palabras": 500}},
    {"id": "sprint_pausa", "titulo": "Sprint: pausar o reanudar", "categoria": "Productividad", "atajo": "", "payload": {"accion": "sprint_pausar"}},
    {"id": "gdocs_gestor", "titulo": "Google Docs: configurar y sincronizar…", "categoria": "Google Docs", "atajo": "", "payload": {"accion": "gdocs_abrir_gestor"}},
    {"id": "gdocs_sync", "titulo": "Google Docs: sincronizar documento ahora", "categoria": "Google Docs", "atajo": "Ctrl+Alt+Shift+G", "payload": {"accion": "gdocs_sincronizar_ahora"}},
    {"id": "gdocs_nuevo", "titulo": "Google Docs: crear y vincular nuevo doc", "categoria": "Google Docs", "atajo": "", "payload": {"accion": "gdocs_vincular_nuevo"}},
    {"id": "gdocs_web", "titulo": "Google Docs: abrir en el navegador", "categoria": "Google Docs", "atajo": "", "payload": {"accion": "gdocs_abrir_web"}},
    {"id": "snapshot", "titulo": "Guardar snapshot y ver diff", "categoria": "Versiones", "atajo": "", "payload": {"accion": "guardar_snapshot", "abrir_diff": True}},
    {"id": "exp_ao3_clip", "titulo": "Exportar limpio: HTML AO3 al portapapeles", "categoria": "Exportar", "atajo": "", "payload": {"accion": "exportar_limpio", "formato": "ao3_portapapeles"}},
    {"id": "exp_ao3_file", "titulo": "Exportar limpio: HTML AO3 a archivo", "categoria": "Exportar", "atajo": "", "payload": {"accion": "exportar_limpio", "formato": "ao3_html"}},
    {"id": "exp_md", "titulo": "Exportar limpio: Markdown (.md)", "categoria": "Exportar", "atajo": "", "payload": {"accion": "exportar_limpio", "formato": "markdown"}},
    {"id": "exp_docx", "titulo": "Exportar documento: Word (.docx)", "categoria": "Exportar", "atajo": "", "payload": {"accion": "exportar_limpio", "formato": "docx"}},
    {"id": "exp_pdf", "titulo": "Exportar documento: PDF (.pdf)", "categoria": "Exportar", "atajo": "", "payload": {"accion": "exportar_limpio", "formato": "pdf"}},
    {"id": "estudio", "titulo": "Estudio visual y geometría de página…", "categoria": "Apariencia", "atajo": "", "payload": {"accion": "abrir_estudio_visual"}},
    {"id": "geom_manuscrito", "titulo": "Geometría de página: Manuscrito 65–72 ch", "categoria": "Página", "atajo": "", "payload": {"accion": "aplicar_geometria_pagina", "preset_id": "manuscrito_editorial"}},
    {"id": "geom_word", "titulo": "Geometría de página: A4 Word Estándar", "categoria": "Página", "atajo": "", "payload": {"accion": "aplicar_geometria_pagina", "preset_id": "word_a4"}},
    {"id": "geom_a5", "titulo": "Geometría de página: Edición Libro A5", "categoria": "Página", "atajo": "", "payload": {"accion": "aplicar_geometria_pagina", "preset_id": "libro_a5"}},
    {"id": "ws_word", "titulo": "Espacio: Word Ribbon (En pestañas)", "categoria": "Espacio", "atajo": "", "payload": {"accion": "cambiar_espacio", "espacio": "word"}},
    {"id": "ws_compacto", "titulo": "Espacio: Word Compacto", "categoria": "Espacio", "atajo": "", "payload": {"accion": "cambiar_espacio", "espacio": "word_compacto"}},
    {"id": "ws_clasico", "titulo": "Espacio: Writer Clásico", "categoria": "Espacio", "atajo": "", "payload": {"accion": "cambiar_espacio", "espacio": "clasico"}},
    {"id": "ws_aquarius", "titulo": "Espacio: Aquarius Minimalista", "categoria": "Espacio", "atajo": "", "payload": {"accion": "cambiar_espacio", "espacio": "aquarius"}},
    {"id": "ws_conc", "titulo": "Espacio: Modo Concentración", "categoria": "Espacio", "atajo": "Ctrl+Alt+Shift+F", "payload": {"accion": "cambiar_espacio", "espacio": "concentracion"}},
    {"id": "reglas_on", "titulo": "Mostrar reglas de Writer", "categoria": "Vista", "atajo": "", "payload": {"accion": "aplicar_preferencias", "show_rulers": True}},
    {"id": "reglas_off", "titulo": "Ocultar reglas de Writer", "categoria": "Vista", "atajo": "", "payload": {"accion": "aplicar_preferencias", "show_rulers": False}},
]


def _norm_busqueda(texto):
    nf = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(ch for ch in nf if unicodedata.category(ch) != "Mn")


def _puntuacion_fuzzy(q_norm, texto_norm):
    if not q_norm:
        return 100
    if texto_norm.startswith(q_norm):
        return 200 - len(texto_norm) * 0.01
    pos = texto_norm.find(q_norm)
    if pos >= 0:
        return 140 - pos * 0.5
    # Subsecuencia ordenada
    idx = 0
    for ch in texto_norm:
        if ch == q_norm[idx]:
            idx += 1
            if idx == len(q_norm):
                return 60 - (len(texto_norm) * 0.01)
    return None


def filtrar_comandos_fuzzy(consulta, catalogo=None):
    items = list(catalogo if catalogo is not None else CATALOGO_COMANDOS_BASE)
    q = _norm_busqueda(consulta).strip()
    if not q:
        return items
    puntuados = []
    for it in items:
        campos = " ".join([it.get("categoria", ""), it.get("titulo", ""), it.get("palabras_clave", "")])
        sc = _puntuacion_fuzzy(q, _norm_busqueda(campos))
        if sc is not None:
            puntuados.append((sc, it))
    puntuados.sort(key=lambda par: (-par[0], par[1].get("titulo", "")))
    return [par[1] for par in puntuados]


def construir_catalogo_completo():
    cat = list(CATALOGO_COMANDOS_BASE)
    et = _cargar_estudio()
    if et is not None:
        try:
            for t in et.listar_temas():
                cat.append({
                    "id": "tema_" + t["id"],
                    "titulo": f"Tema: {t['label']}",
                    "categoria": "Tema",
                    "atajo": "",
                    "payload": {"accion": "cambiar_tema", "tema_id": t["id"]},
                })
        except Exception:
            pass
    return cat


def _forzar_foco_a_hwnd(hwnd_destino):
    if not hwnd_destino:
        return
    try:
        fg = user32.GetForegroundWindow()
        if fg == hwnd_destino:
            return
        user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
        user32.AttachThreadInput.restype = wintypes.BOOL
        user32.BringWindowToTop.argtypes = [wintypes.HWND]
        user32.BringWindowToTop.restype = wintypes.BOOL
        tid_fg = wintypes.DWORD()
        if fg:
            user32.GetWindowThreadProcessId(fg, ctypes.byref(tid_fg))
        tid_actual = kernel32.GetCurrentThreadId()
        if tid_fg.value and tid_fg.value != tid_actual:
            user32.AttachThreadInput(tid_actual, tid_fg.value, True)
        try:
            user32.BringWindowToTop(hwnd_destino)
            user32.SetForegroundWindow(hwnd_destino)
        finally:
            if tid_fg.value and tid_fg.value != tid_actual:
                user32.AttachThreadInput(tid_actual, tid_fg.value, False)
    except Exception:
        pass


class PaletaComandos:
    """Ventana flotante buscador fuzzy Ctrl+Alt+A centrada sobre Writer."""

    def __init__(self, pildora):
        self.pildora = pildora
        self.top = tk.Toplevel(pildora.root)
        self.top.title("AQUARIUSPaleta")
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True)
        self._creado_ts = time.time()
        self.ov = pildora.ov
        self.catalogo = construir_catalogo_completo()
        self.resultados = list(self.catalogo)
        self.indice = 0
        self.filas_widgets = []

        self.top.configure(bg=self.ov["borde"])
        marco = tk.Frame(self.top, bg=self.ov["fondo"], bd=0)
        marco.pack(fill="both", expand=True, padx=1, pady=1)

        # Cabecera / Buscador
        cab = tk.Frame(marco, bg=self.ov["fondo"], padx=10, pady=8)
        cab.pack(fill="x")
        tk.Label(cab, text="AQUARIUS", bg=self.ov["accent"], fg="#FFFFFF",
                 font=("Segoe UI", 7, "bold"), padx=6, pady=2).pack(side="left", padx=(0, 8))
        self.var_q = tk.StringVar()
        self.entry = tk.Entry(cab, textvariable=self.var_q, bg=self.ov["fondo"], fg=self.ov["fila"],
                              insertbackground=self.ov["texto"], relief="flat", bd=0,
                              font=("Segoe UI", 11))
        self.entry.pack(side="left", fill="x", expand=True)
        tk.Label(cab, text="Esc", bg=self.ov["fondo"], fg=self.ov["muted"],
                 font=("Segoe UI", 8)).pack(side="right")

        tk.Frame(marco, bg=self.ov["borde"], height=1).pack(fill="x")

        self.lista_frame = tk.Frame(marco, bg=self.ov["fondo"], padx=4, pady=4)
        self.lista_frame.pack(fill="both", expand=True)

        tk.Frame(marco, bg=self.ov["borde"], height=1).pack(fill="x")
        pie_pal = tk.Frame(marco, bg=self.ov["fondo"], padx=10, pady=4)
        pie_pal.pack(fill="x")
        tk.Label(pie_pal, text="↑↓ navegar · ↵ ejecutar · Esc cerrar", bg=self.ov["fondo"],
                 fg=self.ov["muted"], font=("Segoe UI", 8), anchor="w").pack(side="left")

        self._posicionar()
        self._repintar_lista()

        self.var_q.trace_add("write", lambda *_a: self._al_escribir())
        self.entry.bind("<Down>", lambda _e: self._mover(1))
        self.entry.bind("<Up>", lambda _e: self._mover(-1))
        self.entry.bind("<Return>", lambda _e: self._ejecutar_actual())
        self.entry.bind("<Escape>", lambda _e: self.cerrar())
        self.top.bind("<Escape>", lambda _e: self.cerrar())
        self.top.bind("<FocusOut>", self._al_perder_foco)

        self.top.update_idletasks()
        hw_pal = self.hwnd_top()
        try:
            gw, gh, gx, gy = self._pos_geom
            user32.SetWindowPos(
                wintypes.HWND(hw_pal), wintypes.HWND(-1),
                int(gx), int(gy), int(gw), int(gh), 0x0010,
            )
        except Exception:
            pass
        _aplicar_region_redondeada(hw_pal, 540, 368, radio=14)
        _forzar_foco_a_hwnd(hw_pal)
        self.entry.focus_force()

    def hwnd_top(self):
        h = self.top.winfo_id()
        try:
            while True:
                p = user32.GetParent(h)
                if not p:
                    break
                h = p
        except Exception:
            pass
        return h

    def _posicionar(self):
        w, h = 540, 368
        rc = _rect(self.pildora.hwnd_writer) if self.pildora.hwnd_writer else None
        if rc:
            x = rc[0] + max(20, (rc[2] - rc[0] - w) // 2)
            y = rc[1] + 90
        else:
            x, y = 260, 140
        self._pos_geom = (w, h, x, y)
        self.top.geometry(f"{w}x{h}+{x}+{y}")

    def _al_escribir(self):
        self.resultados = filtrar_comandos_fuzzy(self.var_q.get(), self.catalogo)
        self.indice = 0
        self._repintar_lista()

    def _mover(self, delta):
        if not self.resultados:
            return "break"
        visibles = min(9, len(self.resultados))
        self.indice = (self.indice + delta) % visibles
        self._repintar_lista()
        return "break"

    def _repintar_lista(self):
        for w in self.lista_frame.winfo_children():
            w.destroy()
        self.filas_widgets = []
        visibles = self.resultados[:9]
        if not visibles:
            tk.Label(self.lista_frame, text="Sin comandos coincidentes.", bg=self.ov["fondo"],
                     fg=self.ov["muted"], font=("Segoe UI", 9), pady=16).pack()
            return
        for idx, it in enumerate(visibles):
            sel = idx == self.indice
            bg = self.ov["hover"] if sel else self.ov["fondo"]
            chip_bg = self.ov.get("accent_soft", self.ov["hover"]) if sel else self.ov.get("superficie", self.ov["hover"])
            chip_fg = self.ov.get("progress_fg", self.ov["texto"]) if sel else self.ov["texto"]
            fila = tk.Frame(self.lista_frame, bg=bg, cursor="hand2")
            fila.pack(fill="x", pady=1, padx=2)
            cat_lbl = tk.Label(fila, text=it.get("categoria", ""), bg=chip_bg, fg=chip_fg,
                               font=("Segoe UI", 8, "bold"), width=10, anchor="center", padx=6, pady=3)
            cat_lbl.pack(side="left", padx=(4, 6), pady=2)
            tit_lbl = tk.Label(fila, text=it.get("titulo", ""), bg=bg, fg=self.ov["fila"],
                               font=("Segoe UI", 9, "bold" if sel else "normal"), anchor="w")
            tit_lbl.pack(side="left", fill="x", expand=True)
            atajo = it.get("atajo", "")
            widgets = [fila, cat_lbl, tit_lbl]
            hover_widgets = [fila, tit_lbl]
            if atajo:
                at_lbl = tk.Label(fila, text=atajo, bg=bg, fg=self.ov["muted"],
                                  font=("Consolas", 8), padx=8)
                at_lbl.pack(side="right")
                widgets.append(at_lbl)
                hover_widgets.append(at_lbl)
            for wg in widgets:
                wg.bind("<Button-1>", lambda _e, i=idx: self._clic_item(i))
                if not sel:
                    wg.bind("<Enter>", lambda _e, hw=hover_widgets: [w.configure(bg=self.ov["hover"]) for w in hw])
                    wg.bind("<Leave>", lambda _e, hw=hover_widgets: [w.configure(bg=self.ov["fondo"]) for w in hw])

    def _clic_item(self, idx):
        self.indice = idx
        self._ejecutar_actual()

    def _ejecutar_actual(self):
        if not self.resultados or self.indice >= len(self.resultados):
            self.cerrar()
            return
        cmd = self.resultados[self.indice].get("payload")
        self.cerrar()
        if cmd:
            self.pildora.despachar_comando(cmd)

    def _al_perder_foco(self, _e):
        if time.time() - getattr(self, "_creado_ts", 0) < 0.45:
            return
        self.top.after(120, self._comprobar_foco)

    def _comprobar_foco(self):
        try:
            if not self.top.winfo_exists():
                return
            if time.time() - getattr(self, "_creado_ts", 0) < 0.45:
                return
            fg = user32.GetForegroundWindow()
            if fg != self.hwnd_top():
                self.cerrar()
        except Exception:
            pass

    def cerrar(self):
        hw_w = self.pildora.hwnd_writer
        if hw_w:
            _devolver_foco_hwnd(0, hw_w)
        try:
            if self.pildora.paleta is self:
                self.pildora.paleta = None
            self.top.destroy()
        except Exception:
            pass
        if hw_w:
            _devolver_foco_hwnd(0, hw_w)


# ------------------------------------------------------------------ Cápsula HUD Aquarius

def formatear_tiempo_lectura(palabras, ppm=200):
    pal = max(0, int(palabras or 0))
    if pal == 0:
        return "0 min"
    mins = pal / float(max(1, int(ppm or 200)))
    if mins < 1.0:
        return "< 1 min"
    return "~%d min" % max(1, int(round(mins)))


def parsear_entrada_sprint(texto):
    """Parsea '25', '25m', '1500w' o '1500p'. Devuelve (meta_min, meta_palabras, error_o_None)."""
    s = str(texto or "").strip().lower()
    if not s:
        return (0, 0, "Escribe minutos (ej. 25) o palabras con w (ej. 800w).")
    es_pal = False
    for suf in ("palabras", "pal.", "pal", "words", "w", "p"):
        if s.endswith(suf):
            es_pal = True
            s = s[:-len(suf)].strip()
            break
    if not es_pal:
        for suf in ("minutos", "min.", "min", "m"):
            if s.endswith(suf):
                s = s[:-len(suf)].strip()
                break
    s = s.replace(".", "").replace(",", "").strip()
    if not s.isdigit():
        return (0, 0, "Usa un entero: minutos (1–480) o palabras con w (50–100000w).")
    val = int(s)
    if es_pal:
        if val < 50 or val > 100000:
            return (0, 0, "La meta en palabras debe estar entre 50 y 100.000.")
        return (0, val, None)
    if val < 1 or val > 480:
        return (0, 0, "La duración debe estar entre 1 y 480 minutos.")
    return (val, 0, None)


def formatear_tiempo_sprint(seg):
    s = max(0, int(round(seg)))
    h = s // 3600
    m = (s % 3600) // 60
    r = s % 60
    if h > 0:
        return "%d:%02d:%02d" % (h, m, r)
    return "%02d:%02d" % (m, r)


def formatear_chip_sprint(sp, ahora=None):
    """Devuelve (texto, ratio_progreso, pausado) para el chip en vivo de Sprint."""
    if not isinstance(sp, dict) or not sp:
        return ("⏱ Sprint", None, False)
    ts_now = time.time() if ahora is None else float(ahora)
    ganadas = int(sp.get("ganadas", 0))
    meta_pal = int(sp.get("meta_palabras", 0) or 0)
    meta_min = int(sp.get("meta_min", 0) or 0)
    pausado = bool(sp.get("pausado", False))
    pausado_acum = float(sp.get("pausado_acum", 0.0) or 0.0)
    inicio_ts = sp.get("inicio_ts")
    if inicio_ts is not None:
        if pausado and sp.get("pausa_desde_ts"):
            efectivo = max(0.0, float(sp["pausa_desde_ts"]) - float(inicio_ts) - pausado_acum)
        else:
            efectivo = max(0.0, ts_now - float(inicio_ts) - pausado_acum)
    else:
        efectivo = max(0.0, float(sp.get("transcurrido_seg", 0.0) or 0.0))

    trans_min = efectivo / 60.0
    ritmo = int(round(ganadas / trans_min)) if trans_min >= 0.05 else 0
    pref = "⏸" if pausado else ("🎯" if meta_pal > 0 else "⏱")

    if meta_pal > 0:
        ratio = min(1.0, max(0.0, ganadas / float(meta_pal)))
        txt = "%s %+d/%d pal." % (pref, ganadas, meta_pal)
        if ritmo > 0:
            txt += " · %d ppm" % ritmo
        return (txt, ratio, pausado)

    meta_seg = max(60.0, float(meta_min or 25) * 60.0)
    restante = max(0.0, meta_seg - efectivo)
    ratio = min(1.0, max(0.0, efectivo / meta_seg))
    txt = "%s %s · %+d pal." % (pref, formatear_tiempo_sprint(restante), ganadas)
    if ritmo > 0:
        txt += " · %d ppm" % ritmo
    return (txt, ratio, pausado)


def modo_ancho_hud(ancho):
    """Modo visual según el ancho final disponible, del estado de borde al completo."""
    try:
        w = int(ancho)
    except Exception:
        return "compact"
    if w < 90:
        return "edge"
    if w < 200:
        return "micro"
    if w < 240:
        return "compact"
    if w < 340:
        return "medium"
    return "full"


def formatear_chip_sprint_compacto(sp, ahora=None):
    """Chip Sprint corto para cápsulas estrechas: conserva restante/meta y ganadas."""
    if not isinstance(sp, dict) or not sp:
        return "▸ Sprint"
    txt, _ratio, pausado = formatear_chip_sprint(sp, ahora=ahora)
    cuerpo = txt[1:].strip() if txt else ""
    partes = [p.strip() for p in cuerpo.split("·") if p.strip()]
    if int(sp.get("meta_palabras", 0) or 0) > 0:
        cuerpo_corto = partes[0].lstrip("+").replace(" pal.", "") if partes else ""
    elif len(partes) >= 2:
        cuerpo_corto = "%s %s" % (partes[0], partes[1].replace(" pal.", ""))
    else:
        cuerpo_corto = partes[0] if partes else ""
    prefijo = "⏸" if pausado else "●"
    return ("%s %s" % (prefijo, cuerpo_corto)).strip()


def controles_sprint(sp):
    """(texto, accion, cancelar) del control rapido de Sprint en la capsula.

    Un clic pausa o reanuda (el motor alterna con 'sprint_pausar'); la X cancela.
    Sin sprint activo no se muestra ningun control.
    """
    if not isinstance(sp, dict) or not sp:
        return (None, None, False)
    if sp.get("pausado"):
        return ("\u25b6", "sprint_pausar", True)
    return ("\u23f8", "sprint_pausar", True)


def formatear_chip_gdocs(gd):
    """Devuelve (texto, nivel) para el chip de Google Docs ('normal'|'ok'|'warn')."""
    if not isinstance(gd, dict) or not gd:
        return ("☁ Docs", "normal")
    est = str(gd.get("estado") or "")
    if not gd.get("conectado"):
        return ("☁ Docs", "normal")
    if est == "sincronizando":
        return ("☁ ↻", "ok")
    if est == "reconectar":
        return ("☁ Reconectar", "warn")
    if est == "pendiente":
        return ("☁ ↓", "warn")
    if est in ("conflicto", "error"):
        return ("☁ !", "warn")
    if gd.get("vinculado"):
        return ("☁ ✓", "ok")
    return ("☁ Docs", "normal")


def formatear_capsula_hud(datos, metrica="palabras", formato_base=""):
    pal_hoy = datos.get("palabras_hoy")
    if pal_hoy is None:
        return formato_base
    return "%s · +%s hoy" % (formato_base, fmt_num(pal_hoy))


class DialogoSprintPersonalizado:
    """Mini diálogo oscuro para iniciar un sprint personalizado sin InputBox de Basic."""

    def __init__(self, pildora):
        self.pildora = pildora
        ov = pildora.ov
        self.top = tk.Toplevel(pildora.root)
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True)
        self.top.configure(bg=ov["borde"])
        _aplicar_estetica_dwm(self.hwnd_top(), ov["borde"])

        marco = tk.Frame(self.top, bg=ov["fondo"], padx=14, pady=12)
        marco.pack(fill="both", expand=True, padx=1, pady=1)

        tk.Label(marco, text="Sprint personalizado", fg=ov["texto"], bg=ov["fondo"],
                 font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
        tk.Label(marco, text="Minutos (ej. 20) o palabras con w (ej. 800w):", fg=ov["muted"],
                 bg=ov["fondo"], font=("Segoe UI", 9), anchor="w").pack(fill="x", pady=(2, 6))

        fila = tk.Frame(marco, bg=ov["fondo"])
        fila.pack(fill="x")
        self.var = tk.StringVar(value="25")
        self.entry = tk.Entry(
            fila, textvariable=self.var, bg=ov["hover"], fg=ov["fila"],
            insertbackground=ov["texto"], relief="flat", font=("Segoe UI", 11),
            highlightbackground=ov["borde"], highlightthickness=1, width=14,
        )
        self.entry.pack(side="left", fill="x", expand=True, ipady=4)

        btn_ok = tk.Label(fila, text="▶ Iniciar", fg="#FFFFFF", bg=ov["accent"],
                          font=("Segoe UI", 9, "bold"), padx=12, pady=5, cursor="hand2")
        btn_ok.pack(side="left", padx=(8, 0))
        btn_ok.bind("<Button-1>", self._confirmar)

        self.lbl_err = tk.Label(marco, text="Enter para iniciar · Esc para cancelar",
                                fg=ov["muted"], bg=ov["fondo"], font=("Segoe UI", 8), anchor="w")
        self.lbl_err.pack(fill="x", pady=(6, 0))

        self.entry.bind("<Return>", self._confirmar)
        self.entry.bind("<Escape>", lambda _e: self.cerrar())
        self.top.bind("<Escape>", lambda _e: self.cerrar())

        self.top.update_idletasks()
        w, h = 340, max(124, self.top.winfo_reqheight())
        rc = pildora.rect_writer
        if rc:
            l, t, r, b = rc
            x = l + max(20, ((r - l) - w) // 2)
            y = b - h - 72
        else:
            x, y = 200, 300
        self.top.geometry("%dx%d+%d+%d" % (w, h, x, y))
        self.top.update_idletasks()
        hw_sp = self.hwnd_top()
        try:
            user32.SetWindowPos(
                wintypes.HWND(hw_sp), wintypes.HWND(-1),
                int(x), int(y), int(w), int(h), 0x0010,
            )
        except Exception:
            pass
        _aplicar_region_redondeada(hw_sp, w, h, radio=12)
        self.entry.selection_range(0, "end")
        self._tomar_foco()

    def hwnd_top(self):
        try:
            self.top.update_idletasks()
            h = self.top.winfo_id()
            while True:
                p = user32.GetParent(h)
                if not p:
                    break
                h = p
            return h
        except Exception:
            return 0

    def _tomar_foco(self):
        try:
            _forzar_foco_a_hwnd(self.hwnd_top())
            self.top.focus_force()
            self.entry.focus_set()
        except Exception:
            pass

    def _confirmar(self, _e=None):
        m_min, m_pal, err = parsear_entrada_sprint(self.var.get())
        if err:
            self.lbl_err.configure(text=err, fg="#F87171")
            return "break"
        hw_w = self.pildora.hwnd_writer
        self._destruir()
        self.pildora.despachar_comando({
            "accion": "sprint_iniciar", "meta_min": m_min, "meta_palabras": m_pal
        })
        if hw_w:
            self.pildora.root.after(40, lambda: _forzar_foco_a_hwnd(hw_w))
        return "break"

    def _destruir(self):
        if self.pildora.paleta is self:
            self.pildora.paleta = None
        try:
            self.top.destroy()
        except Exception:
            pass

    def cerrar(self):
        hw_w = self.pildora.hwnd_writer
        self._destruir()
        if hw_w:
            _forzar_foco_a_hwnd(hw_w)


class Pildora:
    def __init__(self, root, pid, rect_ref, ruta_json, ruta_metrica, ruta_cmd=None, ruta_resp=None):
        self.root = root
        self._subclases = {}
        self.pid = pid
        self.rect_ref = rect_ref
        self.ruta_json = ruta_json
        self.ruta_metrica = ruta_metrica
        datos_dir = os.path.dirname(os.path.abspath(ruta_json)) if ruta_json else ""
        self.ruta_cmd = ruta_cmd or (os.path.join(datos_dir, "aquarius-cmd.json") if datos_dir else "")
        self.ruta_resp = ruta_resp or (os.path.join(datos_dir, "aquarius-resp.json") if datos_dir else "")
        self.hwnd_writer = None
        self.rect_writer = None
        self.menu_abierto = False
        self._modo_ancho = "full"
        self._layout_confianza = False
        self._colocando = False
        self.subvista = "principal"
        self.paleta = None
        self.datos = None
        self.ultimo_mtime = None
        self.ultimo_resp_mtime = None
        self.ultimo_palette_nonce = 0
        self.ultimo_retarget_nonce = 0
        self.tema_activo = None
        self.visible_estado = None
        self.ultimo_texto = None
        self.ultimo_hoy_texto = None
        self.ultimo_sprint_texto = None
        self.ultimo_gdocs_texto = None
        self._ultimo_sprint_tick = 0.0
        self._ultimo_contador_refresh = 0.0
        self.toast_texto = ""
        self.toast_hasta = 0.0
        self.metrica = "palabras"
        self.ruta_pos = os.path.join(os.path.dirname(os.path.abspath(ruta_metrica)), "contador-posicion.txt") if ruta_metrica else ""
        self.posicion = "izquierda"
        if self.ruta_pos:
            try:
                with open(self.ruta_pos, encoding="utf-8") as fp:
                    p0 = fp.read().strip()
                    if p0 in POSICIONES_HUD:
                        self.posicion = p0
            except Exception:
                pass
        try:
            with open(ruta_metrica, encoding="utf-8") as f:
                m0 = f.read().strip()
                if m0 in ("paginas", "palabras", "caracteres", "sin_espacios"):
                    self.metrica = m0
        except Exception:
            pass

        self.ov = dict(COLORES_OVERLAY)
        root.title("AQUARIUSContador")
        root.overrideredirect(True)
        root.configure(bg=self.ov["borde"])
        self.cont = tk.Frame(root, bg=self.ov["fondo"], bd=0)
        self.cont.pack(fill="both", expand=True, padx=1, pady=1)

        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        try:
            root.attributes("-toolwindow", True)
        except Exception:
            pass

        self.menu = tk.Frame(self.cont, bg=self.ov["fondo"])
        self.menu_canvas = tk.Canvas(self.menu, bg=self.ov["fondo"], highlightthickness=0, bd=0)
        self.menu_barra = tk.Scrollbar(self.menu, orient="vertical", command=self.menu_canvas.yview, troughcolor=self.ov["fondo"], bg=self.ov["superficie"], activebackground=self.ov["hover"], highlightbackground=self.ov["borde"])
        self.menu_inner = tk.Frame(self.menu_canvas, bg=self.ov["fondo"])
        self._menu_window = self.menu_canvas.create_window((0, 0), window=self.menu_inner, anchor="nw")
        self.menu_canvas.configure(yscrollcommand=self.menu_barra.set)
        self.menu_barra.pack(side="right", fill="y")
        self.menu_canvas.pack(side="left", fill="both", expand=True)
        self.menu_canvas.bind("<Configure>", self._al_redimensionar_menu)
        self.menu_inner.bind("<Configure>", lambda _e: self._actualizar_scroll_menu())
        for _seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.menu_canvas.bind(_seq, self._al_rueda_menu)
            self.menu_inner.bind(_seq, self._al_rueda_menu)
            self.menu_barra.bind(_seq, self._al_rueda_menu)
        self.filas = {}
        self.fila_sprint = tk.Label(self.menu_inner, text="", fg=self.ov["sprint"], bg=self.ov["fondo"],
                                    font=("Segoe UI", 9), anchor="w", padx=12, pady=3)

        # Cápsula inferior moderna redondeada:
        # [ 1.240 palabras ▾  (+320 hoy) | ⏱ Sprint | ○ Docs | (■ Voz) | Aquarius ▾ ]
        self.barra_wrap = tk.Frame(self.cont, bg=self.ov["fondo"])
        self.barra_wrap.pack(side="bottom", fill="x")

        self.fila_capsula = tk.Frame(self.barra_wrap, bg=self.ov["fondo"], padx=6, pady=3)
        self.fila_capsula.pack(fill="x")

        # Bloque izquierdo prominente: Contador grande estilo Google Docs + badge "+N hoy"
        self.frame_cont = tk.Frame(self.fila_capsula, bg=self.ov["fondo"], cursor="hand2")
        self.frame_cont.pack(side="left", padx=(2, 2))

        self.etiqueta = tk.Label(
            self.frame_cont, text="0 palabras", fg=self.ov["texto"], bg=self.ov["fondo"],
            font=("Segoe UI", 12, "bold"), padx=4, pady=4, cursor="hand2"
        )
        self.etiqueta.pack(side="left", padx=(6, 0))

        self.lbl_cont_arr = tk.Label(
            self.frame_cont, text="▾", fg=self.ov["muted"], bg=self.ov["fondo"],
            font=("Segoe UI", 9), padx=2, pady=4, cursor="hand2"
        )
        self.lbl_cont_arr.pack(side="left", padx=(0, 2))

        self.lbl_hoy = tk.Label(
            self.frame_cont, text="+0 hoy", fg=self.ov["muted"],
            bg=self.ov.get("superficie", self.ov["hover"]),
            highlightthickness=1, highlightbackground=self.ov["borde"],
            font=("Segoe UI", 8, "bold"), padx=7, pady=1, cursor="hand2"
        )
        self.lbl_hoy.pack(side="left", padx=(4, 4), pady=4)

        self.sep_1 = tk.Frame(self.fila_capsula, bg=self.ov["borde"], width=1, height=16)
        self.sep_1.pack(side="left", pady=5, padx=4)

        # Chip Sprint en vivo (pill)
        self.btn_sprint = tk.Label(
            self.fila_capsula, text="▸  Sprint", fg=self.ov["fila"], bg=self.ov["fondo"],
            font=("Segoe UI", 9, "bold"), padx=9, pady=4, cursor="hand2"
        )
        # El chip de Sprint solo se muestra mientras hay un sprint activo (la cápsula
        # queda estrecha sobre el margen cuando está en reposo); se entra desde el menú
        # «⋯», el atajo Ctrl+Alt+Shift+S o el botón de la tarjeta.

        # Controles rápidos del sprint: un clic pausa/reanuda, la X cancela.
        self.btn_sprint_ctl = tk.Label(
            self.fila_capsula, text="", fg=self.ov["fila"], bg=self.ov["fondo"],
            font=("Segoe UI", 9, "bold"), padx=5, pady=4, cursor="hand2"
        )
        self.btn_sprint_cancel = tk.Label(
            self.fila_capsula, text="✕", fg=self.ov["muted"], bg=self.ov["fondo"],
            font=("Segoe UI", 8, "bold"), padx=5, pady=4, cursor="hand2"
        )
        self._accion_ctl_sprint = None

        self.sep_2 = tk.Frame(self.fila_capsula, bg=self.ov["borde"], width=1, height=16)
        self.sep_2.pack(side="left", pady=5, padx=4)

        # Chip Google Docs Sync (pill)
        self.btn_gdocs = tk.Label(
            self.fila_capsula, text="○  Docs", fg=self.ov["muted"], bg=self.ov["fondo"],
            font=("Segoe UI", 9, "bold"), padx=9, pady=4, cursor="hand2"
        )
        # Solo se muestra si Google Docs está configurado (si no, ocupa margen sin servir).
        if ((self.datos or {}).get("gdocs") or {}).get("configurado"):
            self.btn_gdocs.pack(side="left", padx=1)

        self.sep_capsula = tk.Frame(self.fila_capsula, bg=self.ov["borde"], width=1, height=16)
        self.sep_capsula.pack(side="left", pady=5, padx=4)

        self.btn_tts = tk.Label(
            self.fila_capsula, text="■ Voz", fg="#FFFFFF", bg=self.ov["accent"],
            font=("Segoe UI", 8, "bold"), padx=8, pady=3, cursor="hand2"
        )
        self.btn_tts.bind("<Button-1>", lambda _e: self.despachar_comando({"accion": "leer_en_voz_toggle"}))

        self.lbl_brand = tk.Label(
            self.fila_capsula, text="⋯", fg=self.ov["muted"], bg=self.ov["fondo"],
            font=("Segoe UI", 10, "bold"), padx=8, pady=4, cursor="hand2"
        )
        self.lbl_brand.pack(side="left", padx=(0, 2))

        # Ocultar al instante (se vuelve a mostrar con Ctrl+Alt+Shift+C).
        self.btn_ocultar = tk.Label(
            self.fila_capsula, text="–", fg=self.ov["muted"], bg=self.ov["fondo"],
            font=("Segoe UI", 10, "bold"), padx=7, pady=4, cursor="hand2"
        )
        self.btn_ocultar.pack(side="right", padx=(0, 2))

        self.prog_wrap = tk.Frame(self.barra_wrap, bg=self.ov["fondo"], padx=14, pady=0)
        self.prog_wrap.pack(fill="x", side="bottom", pady=(0, 3))
        # width=1: el Canvas pide 378 px por defecto y estiraba la cápsula; con fill="x"
        # se expande al ancho real de la ventana.
        self.prog_canvas = tk.Canvas(self.prog_wrap, width=1, height=2, bg=self.ov["progress_bg"],
                                     highlightthickness=0, bd=0)
        self.prog_canvas.pack(fill="x")

        for wg in (self.frame_cont, self.etiqueta, self.lbl_cont_arr, self.lbl_hoy):
            wg.bind("<Button-1>", lambda _e: self.alternar_vista("contador"))
        for wg in (self.frame_cont, self.etiqueta, self.lbl_cont_arr):
            wg.bind("<Enter>", lambda _e: self._hover_cont(True))
            wg.bind("<Leave>", lambda _e: self._hover_cont(False))
        self.btn_sprint.bind("<Button-1>", lambda _e: self.alternar_vista("sprint"))
        self.btn_sprint.bind("<Enter>", lambda _e: self.btn_sprint.configure(bg=self.ov["hover"]))
        self.btn_sprint.bind("<Leave>", lambda _e: self._reaplicar_estilo_sprint())
        self.btn_sprint_ctl.bind("<Button-1>", lambda _e: self._accion_rapida_sprint())
        self.btn_sprint_ctl.bind("<Enter>", lambda _e: self.btn_sprint_ctl.configure(bg=self.ov["hover"]))
        self.btn_sprint_ctl.bind("<Leave>", lambda _e: self._reaplicar_estilo_sprint())
        self.btn_sprint_cancel.bind("<Button-1>", lambda _e: self.despachar_comando({"accion": "sprint_cancelar"}))
        self.btn_sprint_cancel.bind("<Enter>", lambda _e: self.btn_sprint_cancel.configure(bg=self.ov.get("warn_soft", self.ov["hover"]), fg=self.ov.get("warn", "#FBBF24")))
        self.btn_sprint_cancel.bind("<Leave>", lambda _e: self.btn_sprint_cancel.configure(bg=self.ov["fondo"], fg=self.ov["muted"]))
        self.btn_ocultar.bind("<Button-1>", lambda _e: self.elegir("oculto"))
        self.btn_ocultar.bind("<Enter>", lambda _e: self.btn_ocultar.configure(bg=self.ov["hover"], fg=self.ov["texto"]))
        self.btn_ocultar.bind("<Leave>", lambda _e: self.btn_ocultar.configure(bg=self.ov["fondo"], fg=self.ov["muted"]))
        self.btn_gdocs.bind("<Button-1>", lambda _e: self.alternar_vista("gdocs"))
        self.btn_gdocs.bind("<Enter>", lambda _e: self.btn_gdocs.configure(bg=self.ov["hover"]))
        self.btn_gdocs.bind("<Leave>", lambda _e: self._reaplicar_estilo_gdocs())
        self.lbl_brand.bind("<Button-1>", lambda _e: self.alternar_vista("principal"))
        self.lbl_brand.bind("<Enter>", lambda _e: self.lbl_brand.configure(bg=self.ov["hover"], fg=self.ov["texto"]))
        self.lbl_brand.bind("<Leave>", lambda _e: self.lbl_brand.configure(bg=self.ov["fondo"], fg=self.ov["muted"]))

        root.update_idletasks()
        self.sin_activate()
        root.withdraw()
        self.root.after(120, self.tick)

    # --- ventana Writer -----------------------------------------------------
    def asegurar_writer(self):
        if self.hwnd_writer:
            if user32.IsWindow(self.hwnd_writer) and sigue_siendo_writer(
                    _datos_ventana(self.hwnd_writer), self.pid):
                return True
            log("writer_perdido")
            self.hwnd_writer = None
            self.rect_writer = None
        self.hwnd_writer, self.rect_ref = adquirir_writer(
            _candidatos_writer(self.pid), self.pid, self.rect_ref)
        return self.hwnd_writer is not None

    def _rect_pagina_actual(self, rc_writer):
        pg = (self.datos or {}).get("page_geometry")
        if not isinstance(pg, dict):
            return None
        return calcular_rect_pagina_visible(
            rc_writer, pg.get("view_rect") or [],
            pg.get("page_width_100mm") or 0,
            pg.get("visible_width_twips") or 0,
            pg.get("scroll_x_twips", 0) or 0)

    def _aplicar_ancho_disponible(self, ancho_final):
        """Aplica la jerarquía visual para el ancho final sin llamar recursivamente a colocar()."""
        modo_previo = getattr(self, "_modo_ancho", "full")
        modo = modo_ancho_hud(ancho_final)
        self._modo_ancho = modo
        cambio = modo != modo_previo

        sp_activo = bool((self.datos or {}).get("sprint"))
        if sp_activo:
            cambio = bool(self._configurar_texto_sprint()) or cambio

        hoy_visible = bool(getattr(self, "toast_texto", "") and time.time() < getattr(self, "toast_hasta", 0.0))
        if not hoy_visible:
            try:
                hoy_visible = int((self.datos or {}).get("palabras_hoy") or 0) > 0
            except Exception:
                hoy_visible = False
        gdocs_cfg = bool(((self.datos or {}).get("gdocs") or {}).get("configurado"))
        tts_activo = bool((self.datos or {}).get("tts_activo"))

        mostrar_contador = modo != "edge"
        mostrar_flecha = modo in ("medium", "full")
        mostrar_hoy = hoy_visible and (modo == "full" or (modo == "medium" and not sp_activo))
        mostrar_sprint = sp_activo and modo in ("compact", "medium", "full")
        mostrar_ctl = sp_activo and modo in ("compact", "medium", "full")
        mostrar_cancel = sp_activo and modo in ("medium", "full")
        mostrar_gdocs = modo == "full" and gdocs_cfg
        mostrar_tts = modo == "full" and tts_activo
        mostrar_brand = (modo in ("edge", "micro", "medium", "full")
                         or (modo == "compact" and not sp_activo))
        mostrar_ocultar = modo == "full"

        # Reordenar siempre la fila: pack_forget + pack en orden evita que un widget
        # reaplicado quede tras el botón de ocultar o que sobrevivan separadores huérfanos.
        orden_capsula = [
            (self.frame_cont, {"side": "left", "padx": (2, 2)}, mostrar_contador),
            (self.sep_1, {"side": "left", "pady": 5, "padx": 4}, modo == "full"),
            (self.btn_sprint, {"side": "left", "padx": 1}, mostrar_sprint),
            (self.btn_sprint_ctl, {"side": "left"}, mostrar_ctl),
            (self.btn_sprint_cancel, {"side": "left", "padx": (0, 2)}, mostrar_cancel),
            (self.sep_2, {"side": "left", "pady": 5, "padx": 4}, modo == "full"),
            (self.btn_gdocs, {"side": "left", "padx": 1}, mostrar_gdocs),
            (self.sep_capsula, {"side": "left", "pady": 5, "padx": 4}, modo == "full"),
            (self.btn_tts, {"side": "left", "padx": (0, 6)}, mostrar_tts),
            (self.lbl_brand, {"side": "left", "padx": (0, 2)}, mostrar_brand),
            (self.btn_ocultar, {"side": "right", "padx": (0, 2)}, mostrar_ocultar),
        ]
        for widget, _kw, _mostrar in orden_capsula:
            try:
                if widget.winfo_manager():
                    widget.pack_forget()
            except Exception:
                pass
        for widget, kwargs, mostrar in orden_capsula:
            if mostrar:
                try:
                    widget.pack(**kwargs)
                except Exception:
                    pass
        self._ctl_sprint_visible = bool(mostrar_ctl)

        for widget in (self.etiqueta, self.lbl_cont_arr, self.lbl_hoy):
            try:
                if widget.winfo_manager():
                    widget.pack_forget()
            except Exception:
                pass
        if mostrar_contador:
            self.etiqueta.pack(side="left", padx=(6, 0))
            if mostrar_flecha:
                self.lbl_cont_arr.pack(side="left", padx=(0, 2))
            if mostrar_hoy:
                self.lbl_hoy.pack(side="left", padx=(4, 4), pady=4)
        return cambio

    def colocar(self):
        if getattr(self, "_colocando", False):
            return
        rc = _rect(self.hwnd_writer)
        if not rc:
            return
        self._colocando = True
        try:
            self.root.update_idletasks()
            eleva = 30 if (self.datos or {}).get("statusbar") else 10
            work = _area_trabajo_ventana(self.hwnd_writer)
            pagina = self._rect_pagina_actual(rc)
            sp_activo = bool((self.datos or {}).get("sprint"))
            x = y = w = h = 0
            confianza = False
            for _intento in range(3):
                w_req = self.root.winfo_reqwidth()
                if self.menu_abierto:
                    w_req = max(w_req, 300)
                    h_req = (self.menu_inner.winfo_reqheight()
                             + self.barra_wrap.winfo_reqheight() + 2)
                else:
                    h_req = self.root.winfo_reqheight()
                ancho_minimo = 240 if (self.menu_abierto or sp_activo) else 160
                x, y, w, h, confianza = calcular_layout_hud(
                    rc, pagina, work, w_req, h_req,
                    getattr(self, "posicion", "izquierda"), ancho_minimo, eleva)
                if not self._aplicar_ancho_disponible(w):
                    break
                self.root.update_idletasks()

            if self.menu_abierto and w < 240 and work:
                # Popup abierto por el usuario: aunque no haya gutter, conservar un
                # ancho útil y desplazable sin salir del monitor.
                wl, _wt, wr, _wb = work
                w = min(300, max(240, w), max(1, wr - wl - 12))
                if getattr(self, "posicion", "izquierda") == "derecha":
                    x = wr - w - 6
                elif getattr(self, "posicion", "izquierda") == "centro":
                    x = rc[0] + max(6, ((rc[2] - rc[0]) - w) // 2)
                else:
                    x = wl + 6
                x = max(wl + 6, min(int(x), wr - w - 6))
                self._aplicar_ancho_disponible(w)
                confianza = False

            self._layout_confianza = bool(confianza)
            self.root.geometry("%dx%d+%d+%d" % (w, h, x, y))
            self.root.update_idletasks()
            if self.menu_abierto:
                try:
                    alto_menu = max(1, int(h) - int(self.barra_wrap.winfo_reqheight()) - 2)
                    self.menu_canvas.configure(height=alto_menu)
                    self._actualizar_scroll_menu()
                except Exception:
                    pass
            hwnd_raiz = self._hwnd_raiz()
            try:
                user32.SetWindowPos(
                    wintypes.HWND(hwnd_raiz), wintypes.HWND(-1),
                    int(x), int(y), int(w), int(h), 0x0010,
                )
            except Exception:
                pass
            _aplicar_region_redondeada(hwnd_raiz, w, h, radio=(12 if self.menu_abierto else 16))
            self._dibujar_progreso()
        finally:
            self._colocando = False

    def _hwnd_raiz(self):
        h = self.root.winfo_id()
        try:
            while True:
                p = user32.GetParent(h)
                if not p:
                    break
                h = p
        except Exception:
            pass
        return h

    def sin_activate(self):
        h_raiz = self._hwnd_raiz()
        try:
            aplicar_noactivate(h_raiz)
        except Exception:
            pass
        if not hasattr(self, "_subclases"):
            self._subclases = {}
        if h_raiz and h_raiz not in self._subclases:
            try:
                self._subclases[h_raiz] = _SubclaseNoActivate(h_raiz)
            except Exception:
                pass
        borde = getattr(self, "ov", COLORES_OVERLAY).get("borde", "#2E5361")
        _aplicar_estetica_dwm(h_raiz, borde)

    def _devolver_foco(self):
        h = self.hwnd_writer
        if not h:
            return
        try:
            raiz = self._hwnd_raiz()
            if user32.GetForegroundWindow() != raiz:
                return
            user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
            user32.AttachThreadInput.restype = wintypes.BOOL
            user32.BringWindowToTop.argtypes = [wintypes.HWND]
            user32.BringWindowToTop.restype = wintypes.BOOL
            tid_fg = wintypes.DWORD()
            user32.GetWindowThreadProcessId(raiz, ctypes.byref(tid_fg))
            tid_actual = kernel32.GetCurrentThreadId()
            user32.AttachThreadInput(tid_actual, tid_fg.value, True)
            try:
                user32.BringWindowToTop(h)
                user32.SetForegroundWindow(h)
            finally:
                user32.AttachThreadInput(tid_actual, tid_fg.value, False)
        except Exception:
            pass

    # --- temas dinámicos y progreso -----------------------------------------
    def _aplicar_colores_tema(self, tema_id):
        if tema_id == self.tema_activo:
            return
        self.tema_activo = tema_id
        self.ov = _colores_overlay(tema_id)
        self.root.configure(bg=self.ov["borde"])
        self.cont.configure(bg=self.ov["fondo"])
        self.menu.configure(bg=self.ov["fondo"])
        if hasattr(self, "menu_inner"):
            self.menu_inner.configure(bg=self.ov["fondo"])
        if hasattr(self, "menu_canvas"):
            self.menu_canvas.configure(bg=self.ov["fondo"])
        if hasattr(self, "menu_barra"):
            try:
                self.menu_barra.configure(troughcolor=self.ov["fondo"], bg=self.ov["superficie"],
                                         activebackground=self.ov["hover"],
                                         highlightbackground=self.ov["borde"])
            except Exception:
                pass
        self.barra_wrap.configure(bg=self.ov["fondo"])
        self.fila_capsula.configure(bg=self.ov["fondo"])
        if hasattr(self, "frame_cont"):
            self.frame_cont.configure(bg=self.ov["fondo"])
            self.lbl_cont_arr.configure(fg=self.ov["muted"], bg=self.ov["fondo"])
            self.lbl_hoy.configure(
                fg=self.ov.get("progress_fg", self.ov["texto"]),
                bg=self.ov.get("accent_soft", self.ov["hover"]),
                highlightbackground=self.ov["borde"],
            )
            self.sep_1.configure(bg=self.ov["borde"])
            self.sep_2.configure(bg=self.ov["borde"])
        self.lbl_brand.configure(fg=self.ov["muted"], bg=self.ov["fondo"])
        self.sep_capsula.configure(bg=self.ov["borde"])
        self.etiqueta.configure(fg=self.ov["texto"], bg=self.ov["fondo"])
        self.btn_tts.configure(bg=self.ov["accent"])
        for _w in (getattr(self, "btn_sprint_ctl", None), getattr(self, "btn_sprint_cancel", None),
                   getattr(self, "btn_ocultar", None)):
            if _w is not None:
                _w.configure(bg=self.ov["fondo"])
        if hasattr(self, "btn_ocultar"):
            self.btn_ocultar.configure(fg=self.ov["muted"])
        if hasattr(self, "prog_wrap"):
            self.prog_wrap.configure(bg=self.ov["fondo"])
        self.prog_canvas.configure(bg=self.ov["progress_bg"])
        if self.menu_abierto:
            self._poblar_menu(self.subvista)
        self._actualizar_sprint_chip(forzar=True)
        self._actualizar_gdocs_chip(forzar=True)
        self._dibujar_progreso()

    def _hover_cont(self, entrando):
        bg = self.ov["hover"] if entrando else self.ov["fondo"]
        self.frame_cont.configure(bg=bg)
        self.etiqueta.configure(bg=bg)
        self.lbl_cont_arr.configure(bg=bg, fg=self.ov["texto"] if entrando else self.ov["muted"])

    def _estilo_sprint_actual(self):
        sp = (self.datos or {}).get("sprint")
        if isinstance(sp, dict) and sp:
            if sp.get("pausado"):
                return (self.ov.get("warn", "#FBBF24"), self.ov.get("warn_soft", self.ov["hover"]))
            return (self.ov.get("progress_fg", self.ov["texto"]), self.ov.get("accent_soft", self.ov["hover"]))
        return (self.ov["fila"], self.ov["fondo"])

    def _reaplicar_estilo_sprint(self):
        fg, bg = self._estilo_sprint_actual()
        self.btn_sprint.configure(fg=fg, bg=bg)
        if hasattr(self, "btn_sprint_ctl"):
            self.btn_sprint_ctl.configure(fg=fg, bg=bg)

    def _accion_rapida_sprint(self):
        acc = getattr(self, "_accion_ctl_sprint", None)
        if acc:
            self.despachar_comando({"accion": acc})

    def _estilo_gdocs_actual(self):
        gd = (self.datos or {}).get("gdocs") or {}
        if not gd or not gd.get("conectado"):
            return ("○  Docs", self.ov["muted"], self.ov["fondo"])
        est = str(gd.get("estado") or "")
        if est == "sincronizando":
            return ("↻  Docs", self.ov.get("progress_fg", self.ov["texto"]), self.ov.get("accent_soft", self.ov["hover"]))
        if est == "reconectar":
            return ("!  Reconectar", self.ov.get("warn", "#FBBF24"), self.ov.get("warn_soft", self.ov["hover"]))
        if est == "pendiente":
            return ("↓  Docs", self.ov.get("warn", "#FBBF24"), self.ov.get("warn_soft", self.ov["hover"]))
        if est in ("conflicto", "error"):
            return ("!  Docs", self.ov.get("warn", "#FBBF24"), self.ov.get("warn_soft", self.ov["hover"]))
        if gd.get("vinculado"):
            return ("●  Docs ✓", self.ov.get("ok", "#34D399"), self.ov.get("ok_soft", self.ov["hover"]))
        return ("○  Docs", self.ov["fila"], self.ov["fondo"])

    def _reaplicar_estilo_gdocs(self):
        txt, fg, bg = self._estilo_gdocs_actual()
        self.btn_gdocs.configure(text=txt, fg=fg, bg=bg)

    def _cambiar_posicion(self, nueva_pos=None):
        if nueva_pos is None:
            i = (POSICIONES_HUD.index(self.posicion) + 1) % len(POSICIONES_HUD) if self.posicion in POSICIONES_HUD else 0
            nueva_pos = POSICIONES_HUD[i]
        if nueva_pos in POSICIONES_HUD:
            self.posicion = nueva_pos
            if self.ruta_pos:
                try:
                    with open(self.ruta_pos, "w", encoding="utf-8") as fp:
                        fp.write(nueva_pos)
                except Exception:
                    pass
            if self.menu_abierto:
                self._poblar_menu(self.subvista)
            self.colocar()

    def _agregar_barra_grafica(self, parent, ratio, fg_col=None):
        ov = self.ov
        wrap = tk.Frame(parent, bg=ov["fondo"], padx=14, pady=4)
        wrap.pack(fill="x")
        cv = tk.Canvas(wrap, height=6, bg=ov["progress_bg"], highlightthickness=0, bd=0)
        cv.pack(fill="x")
        w = 326
        cv.configure(width=w)
        r = max(0.0, min(1.0, float(ratio or 0.0)))
        if r > 0:
            col = fg_col or (ov.get("ok", "#34D399") if r >= 1.0 else ov["progress_fg"])
            cv.create_rectangle(0, 0, max(6, int(w * r)), 6, fill=col, outline="")

    def _agregar_pills_horizontales(self, parent, titulo_sec, botones):
        ov = self.ov
        tk.Label(parent, text=titulo_sec, fg=ov["muted"], bg=ov["fondo"],
                 font=("Segoe UI", 7, "bold"), anchor="w", padx=14).pack(fill="x", pady=(6, 3))
        fila = tk.Frame(parent, bg=ov["fondo"], padx=12)
        fila.pack(fill="x", pady=(0, 6))
        for idx, (texto, fn, activo, col_alt) in enumerate(botones):
            bg0 = (ov.get("accent_soft") if activo else ov.get("superficie", ov["hover"]))
            fg0 = col_alt or (ov["texto"] if activo else ov["fila"])
            bd0 = ov["accent"] if activo else ov["borde"]
            b = tk.Label(fila, text=texto, fg=fg0, bg=bg0,
                         highlightthickness=1, highlightbackground=bd0,
                         font=("Segoe UI", 9, "bold" if activo else "normal"),
                         padx=9, pady=4, cursor="hand2")
            b.pack(side="left", expand=True, fill="x", padx=(0 if idx == 0 else 4, 0))
            b.bind("<Button-1>", lambda _e, f=fn: f())
            b.bind("<Enter>", lambda _e, w=b: w.configure(bg=ov["hover"], highlightbackground=ov.get("progress_fg", ov["accent"])))
            b.bind("<Leave>", lambda _e, w=b, bb=bg0, bdc=bd0: w.configure(bg=bb, highlightbackground=bdc))

    def _dibujar_progreso(self):
        try:
            cv = self.prog_canvas
            cv.delete("all")
            # Ancho real de la barra (fill x): fijarlo desde reqwidth realimentaba el
            # ancho de toda la cápsula y la estiraba de más.
            w = cv.winfo_width()
            if w <= 1:
                w = 180
            sp = (self.datos or {}).get("sprint")
            if isinstance(sp, dict) and sp:
                _txt, ratio, _paus = formatear_chip_sprint(sp)
                ratio = float(ratio or 0.0)
                col = self.ov.get("ok", "#34D399") if ratio >= 1.0 else self.ov["progress_fg"]
            else:
                pal_ses = int((self.datos or {}).get("palabras_sesion", 0))
                meta = max(1, int((self.datos or {}).get("meta_sesion", 500)))
                ratio = min(1.0, max(0.0, pal_ses / float(meta)))
                col = self.ov["progress_fg"]
            if ratio > 0:
                cv.create_rectangle(0, 0, max(4, int(w * ratio)), 2, fill=col, outline="")
        except Exception:
            pass

    # --- menú desplegable jerárquico Aquarius ▾ -----------------------------
    def _al_redimensionar_menu(self, event=None):
        try:
            if event is not None and event.width and event.widget is self.menu_canvas:
                self.menu_canvas.itemconfigure(self._menu_window, width=max(1, int(event.width)))
        except Exception:
            pass
        self._actualizar_scroll_menu()

    def _actualizar_scroll_menu(self):
        try:
            ancho = max(1, self.menu_inner.winfo_reqwidth(), self.menu_canvas.winfo_width())
            alto = max(1, self.menu_inner.winfo_reqheight())
            self.menu_canvas.configure(scrollregion=(0, 0, ancho, alto))
        except Exception:
            pass

    def _al_rueda_menu(self, event):
        try:
            if getattr(event, "num", 0) == 4:
                unidades = -3
            elif getattr(event, "num", 0) == 5:
                unidades = 3
            else:
                unidades = -int(int(getattr(event, "delta", 0) or 0) / 120)
            if unidades:
                self.menu_canvas.yview_scroll(unidades, "units")
        except Exception:
            pass
        return "break"

    def _vincular_rueda_menu(self, widget):
        try:
            widget.bind("<MouseWheel>", self._al_rueda_menu, add="+")
            widget.bind("<Button-4>", self._al_rueda_menu, add="+")
            widget.bind("<Button-5>", self._al_rueda_menu, add="+")
            for hijo in widget.winfo_children():
                self._vincular_rueda_menu(hijo)
        except Exception:
            pass

    def _clic_raiz(self, event):
        if event.widget in self.filas.values() or event.widget is getattr(self, "fila_sprint", None):
            return
        self.alternar_menu()

    def alternar_vista(self, vista):
        if self.menu_abierto and self.subvista == vista:
            self.menu.pack_forget()
            self.menu_abierto = False
            self.subvista = "principal"
            log("menu:cerrado")
        else:
            self.subvista = vista
            self._poblar_menu(vista)
            if not self.menu_abierto:
                self.menu.pack(side="top", fill="x")
                self.menu_abierto = True
            log("menu:abierto:" + vista)
        self.colocar()
        self.root.after(10, self._devolver_foco)

    def alternar_menu(self):
        self.alternar_vista("principal")

    def _agregar_cabecera_menu(self, titulo, subtitulo=""):
        ov = self.ov
        sup = ov.get("superficie", ov["fondo"])
        cab = tk.Frame(self.menu_inner, bg=sup, padx=14, pady=8)
        cab.pack(fill="x")
        tk.Label(cab, text=titulo, fg=ov["texto"], bg=sup,
                 font=("Segoe UI", 10, "bold"), anchor="w").pack(side="left")
        if subtitulo:
            tk.Label(cab, text=subtitulo, fg=ov["muted"], bg=sup,
                     font=("Segoe UI", 8), anchor="e").pack(side="right")

    def _agregar_fila_estadistica(self, etiqueta, valor, clave=None, activo=False):
        ov = self.ov
        bg0 = ov.get("accent_soft", ov["hover"]) if activo else ov["fondo"]
        fila = tk.Frame(self.menu_inner, bg=bg0, cursor="hand2" if clave else "arrow")
        fila.pack(fill="x", padx=6, pady=2)
        barra_izq = tk.Frame(fila, bg=ov["accent"] if activo else bg0, width=3)
        barra_izq.pack(side="left", fill="y", padx=(4, 6), pady=3)
        lbl = tk.Label(fila, text=etiqueta, fg=ov["texto"] if activo else ov["fila"], bg=bg0,
                       font=("Segoe UI", 9, "bold" if activo else "normal"), anchor="w", padx=4, pady=5)
        lbl.pack(side="left", fill="x", expand=True)
        val_lbl = tk.Label(fila, text=valor, fg=ov["texto"] if activo else ov["fila"], bg=bg0,
                           font=("Segoe UI", 10, "bold"), anchor="e", padx=10, pady=5)
        val_lbl.pack(side="right")
        if clave:
            widgets = [fila, lbl, val_lbl]
            for w in widgets:
                w.bind("<Button-1>", lambda _e, k=clave: self.elegir(k))
                w.bind("<Enter>", lambda _e, ws=widgets: [x.configure(bg=ov["hover"]) for x in ws])
                w.bind("<Leave>", lambda _e, ws=widgets, b=bg0: [x.configure(bg=b) for x in ws])
        return lbl

    def _agregar_item_menu(self, texto, cmd_fn, activo=False, swatch=None, sufijo=""):
        ov = self.ov
        fila = tk.Frame(self.menu_inner, bg=ov["fondo"], cursor="hand2")
        fila.pack(fill="x")
        widgets = [fila]
        if swatch is not None:
            sw = tk.Canvas(fila, width=22, height=12, bg=swatch[0], highlightthickness=1,
                           highlightbackground=swatch[2], bd=0)
            sw.create_rectangle(11, 1, 21, 11, fill=swatch[1], outline=swatch[2])
            sw.pack(side="left", padx=(10, 4), pady=4)
            widgets.append(sw)
        else:
            marca = tk.Label(fila, text="●" if activo else " ", fg=ov["texto"], bg=ov["fondo"],
                             font=("Segoe UI", 8), width=2, anchor="center")
            marca.pack(side="left", padx=(6, 0))
            widgets.append(marca)

        lbl = tk.Label(fila, text=texto, fg=ov["texto"] if activo else ov["fila"], bg=ov["fondo"],
                       font=("Segoe UI", 9, "bold" if activo else "normal"), anchor="w", padx=4, pady=4)
        lbl.pack(side="left", fill="x", expand=True)
        widgets.append(lbl)
        if sufijo:
            s_lbl = tk.Label(fila, text=sufijo, fg=ov["muted"], bg=ov["fondo"],
                             font=("Segoe UI", 9), padx=10, pady=4)
            s_lbl.pack(side="right")
            widgets.append(s_lbl)

        def _enter(_e):
            for w in widgets:
                if not isinstance(w, tk.Canvas):
                    w.configure(bg=ov["hover"])

        def _leave(_e):
            for w in widgets:
                if not isinstance(w, tk.Canvas):
                    w.configure(bg=ov["fondo"])

        for w in widgets:
            w.bind("<Button-1>", lambda _e, f=cmd_fn: f())
            w.bind("<Enter>", _enter)
            w.bind("<Leave>", _leave)
        return lbl

    def _agregar_separador(self):
        tk.Frame(self.menu_inner, bg=self.ov["borde"], height=1).pack(fill="x", padx=8, pady=3)

    def _poblar_menu(self, vista):
        self.subvista = vista
        fraccion_scroll = 0.0
        try:
            fraccion_scroll = float(self.menu_canvas.yview()[0])
        except Exception:
            fraccion_scroll = 0.0
        for w in self.menu_inner.winfo_children():
            if w is not self.fila_sprint:
                w.destroy()
        self.filas = {}
        d = self.datos or {}
        ws_act = d.get("workspace", "word")
        tema_act = d.get("theme", "word_gris_oscuro")

        if vista == "contador":
            self._agregar_cabecera_menu("Recuento de palabras", "clic para fijar")
            self._agregar_separador()
            pal_v = fmt_num(d.get("palabras", 0))
            car_v = fmt_num(d.get("caracteres", 0))
            sin_raw = d.get("sin_espacios")
            sin_v = fmt_num(sin_raw) if sin_raw is not None else "…"
            pag_v = fmt_num(d.get("paginas", 0))
            self.filas["paginas"] = self._agregar_fila_estadistica("Páginas", pag_v, "paginas", self.metrica == "paginas")
            self.filas["palabras"] = self._agregar_fila_estadistica("Palabras", pal_v, "palabras", self.metrica == "palabras")
            self.filas["caracteres"] = self._agregar_fila_estadistica("Caracteres", car_v, "caracteres", self.metrica == "caracteres")
            self.filas["sin_espacios"] = self._agregar_fila_estadistica("Caracteres sin espacios", sin_v, "sin_espacios", self.metrica == "sin_espacios")
            if d.get("sel_palabras"):
                self._agregar_separador()
                self._agregar_fila_estadistica("Selección actual", "%s pal. · %s car." % (fmt_num(d["sel_palabras"]), fmt_num(d.get("sel_caracteres", 0))))
            self._agregar_separador()
            self._agregar_fila_estadistica("Tiempo de lectura", formatear_tiempo_lectura(d.get("palabras", 0)))
            pal_hoy = int(d.get("palabras_hoy") or 0)
            meta_ses = max(1, int(d.get("meta_sesion") or 500))
            pct_hoy = min(999, int(round((pal_hoy * 100.0) / meta_ses)))
            self._agregar_fila_estadistica("Hoy / Meta diaria", "+%s / %s (%d %%)" % (fmt_num(pal_hoy), fmt_num(meta_ses), pct_hoy))
            self._agregar_barra_grafica(self.menu_inner, pal_hoy / float(meta_ses))
            self._agregar_pills_horizontales(
                self.menu_inner,
                "POSICIÓN DE LA CÁPSULA",
                [(POSICIONES_ETIQUETAS[p], lambda np=p: self._cambiar_posicion(np), self.posicion == p, None)
                 for p in POSICIONES_HUD],
            )
            self._agregar_separador()
            self.filas["oculto"] = self._agregar_item_menu("Ocultar cápsula flotante", lambda: self.elegir("oculto"), sufijo="Ctrl+Alt+Shift+C")

        elif vista == "sprint":
            sp = d.get("sprint")
            if isinstance(sp, dict) and sp:
                txt_sp, ratio_sp, paus = formatear_chip_sprint(sp)
                self._agregar_cabecera_menu("Sprint en curso", "En pausa" if paus else "Activo")
                self._agregar_separador()
                self._agregar_fila_estadistica("Progreso", txt_sp, activo=True)
                self._agregar_barra_grafica(self.menu_inner, ratio_sp)
                self._agregar_pills_horizontales(self.menu_inner, "CONTROLES", [
                    ("▶ Reanudar" if paus else "⏸ Pausar", lambda: self._accion_menu({"accion": "sprint_pausar"}), False, None),
                    ("✓ Terminar", lambda: self._accion_menu({"accion": "sprint_terminar"}), True, None),
                    ("✕ Cancelar", lambda: self._accion_menu({"accion": "sprint_cancelar"}), False, self.ov.get("warn", "#FBBF24")),
                ])
            else:
                self._agregar_cabecera_menu("Sprint de escritura", "1 clic, sin cortes")
                self._agregar_separador()
                self._agregar_pills_horizontales(self.menu_inner, "POR TIEMPO", [
                    (f"{m}m", lambda mm=m: self._accion_menu({"accion": "sprint_iniciar", "meta_min": mm, "meta_palabras": 0}), m == 25, None)
                    for m in (10, 15, 25, 45)
                ])
                self._agregar_pills_horizontales(self.menu_inner, "POR PALABRAS", [
                    (fmt_num(p), lambda pp=p: self._accion_menu({"accion": "sprint_iniciar", "meta_min": 0, "meta_palabras": pp}), False, None)
                    for p in (250, 500, 1000)
                ])
                self._agregar_separador()
                self._agregar_item_menu("⚙ Personalizado (min o pal.)…", self.abrir_dialogo_sprint, activo=True, sufijo="Enter")
            self._agregar_separador()
            self._agregar_item_menu("Estadísticas y racha de sprints…", lambda: self._accion_menu({"accion": "sprint_estadisticas"}))
            self._agregar_item_menu("Abrir panel de estadísticas (Calc)", lambda: self._accion_menu({"accion": "sprint_panel_calc"}))

        elif vista == "gdocs":
            gd = d.get("gdocs") or {}
            cuenta = gd.get("email") if gd.get("conectado") else ("OAuth listo" if gd.get("configurado") else "Sin conectar")
            self._agregar_cabecera_menu("Google Docs Sync", cuenta or "")
            self._agregar_separador()
            if gd.get("vinculado"):
                ult = (gd.get("last_sync_iso") or "pendiente")[:16].replace("T", " ")
                self._agregar_item_menu(f"Doc: {gd.get('doc_title') or gd.get('doc_id')}",
                                        lambda: self._accion_menu({"accion": "gdocs_abrir_web"}), sufijo=ult)
                self._agregar_item_menu("↻ Sincronizar ahora", lambda: self._accion_menu({"accion": "gdocs_sincronizar_ahora"}),
                                        activo=True, sufijo="Ctrl+Alt+Shift+G")
                auto_on = bool(gd.get("auto_sync_on_save", True))
                self._agregar_item_menu(
                    "Auto-sync al guardar (Ctrl+G): " + ("Activado" if auto_on else "Pausado"),
                    lambda v=(not auto_on): self._accion_menu({"accion": "gdocs_toggle_autosync", "valor": v}),
                    activo=auto_on,
                )
                self._agregar_item_menu("↗ Abrir en Google Docs (navegador)", lambda: self._accion_menu({"accion": "gdocs_abrir_web"}))
            else:
                self._agregar_item_menu("＋ Crear Google Doc y vincular este archivo",
                                        lambda: self._accion_menu({"accion": "gdocs_vincular_nuevo"}), activo=True)
            self._agregar_separador()
            self._agregar_item_menu("⚙ Gestor / Vincular o abrir desde Google Docs…",
                                    lambda: self._accion_menu({"accion": "gdocs_abrir_gestor"}))

        elif vista == "principal":
            ws_lbl = dict(ESPACIOS_ETIQUETAS).get(ws_act, ws_act)
            self._agregar_item_menu(f"Espacio: {ws_lbl}", lambda: self._cambiar_vista("espacios"), sufijo="▸")
            et = _cargar_estudio()
            t_lbl = tema_act
            sw = None
            if et is not None:
                try:
                    t_obj = et.resolver_tema(tema_act)
                    t_lbl = t_obj.get("label", tema_act)
                    ov_t = t_obj.get("overlay") or {}
                    sw = (ov_t.get("swatch_bg", "#242629"), ov_t.get("swatch_doc", "#F8F7F4"), ov_t.get("swatch_border", "#3B3F46"))
                except Exception:
                    pass
            self._agregar_item_menu(f"Tema: {t_lbl}", lambda: self._cambiar_vista("temas"), swatch=sw, sufijo="▸")
            self._agregar_item_menu("Estudio visual y página…", lambda: self._accion_menu({"accion": "abrir_estudio_visual"}))
            self._agregar_separador()
            self._agregar_item_menu("Auditor de prosa…", lambda: self._accion_menu({"accion": "abrir_auditor_prosa"}))
            self._agregar_item_menu("Pulir diálogos (— / «» / “”)", lambda: self._accion_menu({"accion": "pulir_dialogos"}))
            self._agregar_item_menu("Restablecer tinta automática", lambda: self._accion_menu({"accion": "restablecer_tinta"}))
            self._agregar_item_menu(
                "Detener lectura en voz" if d.get("tts_activo") else "Leer en voz alta (Play/Stop)",
                lambda: self._accion_menu({"accion": "leer_en_voz_toggle"}),
            )
            self._agregar_item_menu("Sprint de escritura", lambda: self._cambiar_vista("sprint"), sufijo="▸")
            self._agregar_item_menu("Google Docs Sync…", lambda: self._cambiar_vista("gdocs"), sufijo="▸")
            self._agregar_item_menu("Guardar snapshot y diff", lambda: self._accion_menu({"accion": "guardar_snapshot", "abrir_diff": True}))
            self._agregar_item_menu("Exportar limpio (AO3 / MD / DOCX)", lambda: self._cambiar_vista("exportar"), sufijo="▸")
            self._agregar_separador()
            self._agregar_item_menu("Paleta de comandos", self.abrir_paleta, sufijo="Ctrl+Alt+A")
            self._agregar_item_menu("Estadísticas del contador", lambda: self._cambiar_vista("contador"), sufijo="▸")
            self._agregar_item_menu(
                "Posición cápsula: %s" % POSICIONES_ETIQUETAS.get(getattr(self, "posicion", "izquierda"), "Izquierda"),
                lambda: self._cambiar_posicion(),
                sufijo="↻",
            )
            self.filas["oculto"] = self._agregar_item_menu("Ocultar HUD", lambda: self.elegir("oculto"))

        elif vista == "espacios":
            self._agregar_item_menu("← Volver", lambda: self._cambiar_vista("principal"))
            self._agregar_separador()
            for eid, elbl in ESPACIOS_ETIQUETAS:
                self._agregar_item_menu(
                    elbl,
                    lambda s=eid: self._accion_menu({"accion": "cambiar_espacio", "espacio": s}),
                    activo=(eid == ws_act),
                )

        elif vista == "temas":
            self._agregar_item_menu("← Volver", lambda: self._cambiar_vista("principal"))
            self._agregar_separador()
            et = _cargar_estudio()
            lista = et.listar_temas() if et is not None else []
            for t in lista[:14]:
                self._agregar_item_menu(
                    t["label"],
                    lambda tid=t["id"]: self._accion_menu({"accion": "cambiar_tema", "tema_id": tid}),
                    activo=(t["id"] == tema_act),
                    swatch=(t["swatch_bg"], t["swatch_doc"], t["swatch_border"]),
                )

        elif vista == "exportar":
            self._agregar_item_menu("← Volver", lambda: self._cambiar_vista("principal"))
            self._agregar_separador()
            for fmt, etq in (
                ("ao3_portapapeles", "HTML limpio AO3 → Portapapeles"),
                ("ao3_html", "HTML limpio AO3 → Archivo (.html)"),
                ("markdown", "Markdown limpio (.md)"),
                ("docx", "Microsoft Word (.docx)"),
                ("pdf", "PDF limpio (.pdf)"),
            ):
                self._agregar_item_menu(
                    etq, lambda fm=fmt: self._accion_menu({"accion": "exportar_limpio", "formato": fm})
                )

        elif vista == "metricas":
            self._agregar_item_menu("← Volver", lambda: self._cambiar_vista("principal"))
            self._agregar_separador()
            for clave, etiqueta in METRICAS:
                lbl = self._agregar_item_menu(etiqueta, lambda k=clave: self.elegir(k), activo=(clave == self.metrica))
                self.filas[clave] = lbl
            sp = d.get("sprint")
            if sp:
                txt_sp, _r_sp, _p = formatear_chip_sprint(sp)
                self.fila_sprint.configure(text=txt_sp)
                self.fila_sprint.pack(fill="x")
            self._agregar_separador()
            self.filas["oculto"] = self._agregar_item_menu("Ocultar HUD", lambda: self.elegir("oculto"))

        try:
            self._vincular_rueda_menu(self.menu_inner)
            self.root.update_idletasks()
            self.menu_canvas.configure(height=max(1, self.menu_inner.winfo_reqheight()))
            self._actualizar_scroll_menu()
            if fraccion_scroll > 0:
                self.menu_canvas.yview_moveto(max(0.0, min(1.0, fraccion_scroll)))
        except Exception:
            pass

    def _cambiar_vista(self, vista):
        self._poblar_menu(vista)
        self.colocar()

    def _accion_menu(self, payload):
        self.alternar_menu()
        self.despachar_comando(payload)

    def despachar_comando(self, payload):
        if not self.ruta_cmd:
            return
        try:
            p = dict(payload)
            p["nonce"] = str(int(time.time() * 1000))
            os.makedirs(os.path.dirname(os.path.abspath(self.ruta_cmd)), exist_ok=True)
            tmp = self.ruta_cmd + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(p, f, ensure_ascii=False)
            os.replace(tmp, self.ruta_cmd)
            log("cmd:%s" % p.get("accion", ""))
        except Exception as e:
            log("cmd_err:%s" % type(e).__name__)

    def abrir_paleta(self):
        if self.menu_abierto:
            self.alternar_menu()
        if self.paleta is not None:
            try:
                self.paleta.cerrar()
            except Exception:
                self.paleta = None
        self.paleta = PaletaComandos(self)

    def abrir_dialogo_sprint(self):
        if self.menu_abierto:
            self.alternar_menu()
        if self.paleta is not None:
            try:
                self.paleta.cerrar()
            except Exception:
                self.paleta = None
        self.paleta = DialogoSprintPersonalizado(self)

    def marcar_fila_actual(self):
        for clave, fila in self.filas.items():
            fila.configure(fg=self.ov["texto"] if clave == self.metrica else self.ov["fila"])

    def elegir(self, clave):
        if clave == "oculto":
            self.despachar_comando({"accion": "ocultar_hud"})
            log("oculto_por_usuario")
            self.cerrar()
            return
        self.metrica = clave
        try:
            with open(self.ruta_metrica, "w", encoding="utf-8") as f:
                f.write(clave)
        except Exception:
            pass
        log("metrica:%s" % clave)
        if self.menu_abierto:
            self.alternar_menu()
        self.refrescar_texto()

    # --- métricas -----------------------------------------------------------
    def formato(self, d):
        if self.metrica == "paginas":
            if d.get("sel_palabras"):
                return "%s de %s palabras" % (fmt_num(d["sel_palabras"]), fmt_num(d["palabras"]))
            n = d.get("paginas", 0)
            return "%s %s" % (fmt_num(n), plural(n, "página", "páginas"))
        if self.metrica == "caracteres":
            n, s = d.get("caracteres", 0), d.get("sel_caracteres", 0)
            return ("%s de %s caracteres" % (fmt_num(s), fmt_num(n)) if s
                    else "%s %s" % (fmt_num(n), plural(n, "carácter", "caracteres")))
        if self.metrica == "sin_espacios" and d.get("sin_espacios") is not None:
            n, s = d["sin_espacios"], d.get("sel_sin_espacios") or 0
            return ("%s de %s caracteres" % (fmt_num(s), fmt_num(n)) if s
                    else "%s %s" % (fmt_num(n), plural(n, "carácter", "caracteres")))
        n, s = d.get("palabras", 0), d.get("sel_palabras", 0)
        return ("%s de %s palabras" % (fmt_num(s), fmt_num(n)) if s
                else "%s %s" % (fmt_num(n), plural(n, "palabra", "palabras")))

    def _texto_sprint_actual(self, sp):
        if not sp:
            return "▸  Sprint"
        if getattr(self, "_modo_ancho", "full") in ("micro", "compact", "medium"):
            return formatear_chip_sprint_compacto(sp)
        txt_raw, _ratio, paus = formatear_chip_sprint(sp)
        if paus:
            return "⏸  " + txt_raw.lstrip("⏸ ").strip()
        return "●  " + txt_raw.lstrip("⏱🎯 ").strip()

    def _configurar_texto_sprint(self, forzar=False):
        btn_sp = getattr(self, "btn_sprint", None)
        if btn_sp is None or not self.datos:
            return False
        sp = self.datos.get("sprint")
        txt_sp = self._texto_sprint_actual(sp)
        fg, bg = self._estilo_sprint_actual()
        txt_ctl, accion_ctl, _cancelar = controles_sprint(sp)
        self._accion_ctl_sprint = accion_ctl
        cambiado = bool(forzar or txt_sp != getattr(self, "ultimo_sprint_texto", None))
        if cambiado:
            self.ultimo_sprint_texto = txt_sp
            btn_sp.configure(text=txt_sp, fg=fg, bg=bg)
        ctl = getattr(self, "btn_sprint_ctl", None)
        if ctl is not None and txt_ctl:
            if cambiado or ctl.cget("text") != txt_ctl:
                ctl.configure(text=txt_ctl, fg=fg, bg=bg)
                cambiado = True
        return cambiado

    def _actualizar_sprint_chip(self, forzar=False):
        btn_sp = getattr(self, "btn_sprint", None)
        if btn_sp is None or not self.datos:
            return
        sp = self.datos.get("sprint")
        # Empaquetado inmediato sin ancla "before": un separador oculto por el modo
        # compacto hacia que pack(before=...) lanzara TclError y abortara el tick.
        # El orden final lo normaliza _aplicar_ancho_disponible() en colocar().
        modo = getattr(self, "_modo_ancho", "full")
        # Con sprint activo se empaqueta aunque el modo previo sea micro: si no,
        # req_w nunca crece y colocar() no sale del modo compacto.
        if sp and modo != "edge":
            if not btn_sp.winfo_manager():
                btn_sp.pack(side="left", padx=1)
        elif btn_sp.winfo_manager():
            btn_sp.pack_forget()
        txt_ctl, _accion_ctl, _cancelar = controles_sprint(sp)
        ctl = getattr(self, "btn_sprint_ctl", None)
        if ctl is not None:
            if txt_ctl and modo != "edge":
                if not ctl.winfo_manager():
                    ctl.pack(side="left")
                if modo in ("medium", "full") and not self.btn_sprint_cancel.winfo_manager():
                    self.btn_sprint_cancel.pack(side="left", padx=(0, 2))
                self._ctl_sprint_visible = True
            elif ctl.winfo_manager():
                ctl.pack_forget()
                if self.btn_sprint_cancel.winfo_manager():
                    self.btn_sprint_cancel.pack_forget()
                self._ctl_sprint_visible = False
        if self._configurar_texto_sprint(forzar=forzar):
            if not getattr(self, "_colocando", False):
                self.colocar()
        elif sp:
            self._dibujar_progreso()

    def _actualizar_gdocs_chip(self, forzar=False):
        btn_gd = getattr(self, "btn_gdocs", None)
        if btn_gd is None or not self.datos:
            return
        if (self.datos.get("gdocs") or {}).get("configurado") and getattr(self, "_modo_ancho", "full") == "full":
            if not btn_gd.winfo_manager():
                btn_gd.pack(side="left", padx=1)
        elif btn_gd.winfo_manager():
            btn_gd.pack_forget()
        txt_gd, fg, bg = self._estilo_gdocs_actual()
        if forzar or txt_gd != getattr(self, "ultimo_gdocs_texto", None) or btn_gd.cget("fg") != fg or btn_gd.cget("bg") != bg:
            self.ultimo_gdocs_texto = txt_gd
            btn_gd.configure(text=txt_gd, fg=fg, bg=bg)
            if not getattr(self, "_colocando", False):
                self.colocar()

    def refrescar_texto(self):
        if not self.datos:
            return
        base = self.formato(self.datos)
        hoy = self.datos.get("palabras_hoy")
        if getattr(self, "toast_texto", "") and time.time() < getattr(self, "toast_hasta", 0.0):
            hoy_txt = self.toast_texto
            hoy_fg = self.ov.get("ok", self.ov["texto"])
            hoy_bg = self.ov.get("ok_soft", self.ov["hover"])
        else:
            self.toast_texto = ""
            # Sin avance hoy el badge no aporta y roba margen: se oculta.
            hoy_txt = ("+%s" % fmt_num(hoy)) if hoy else ""
            if hoy and int(hoy) > 0:
                hoy_fg = self.ov.get("progress_fg", self.ov["texto"])
                hoy_bg = self.ov.get("accent_soft", self.ov["hover"])
            else:
                hoy_fg = self.ov["muted"]
                hoy_bg = self.ov.get("superficie", self.ov["hover"])

        btn_tts = getattr(self, "btn_tts", None)
        if btn_tts is not None:
            if self.datos.get("tts_activo"):
                if not btn_tts.winfo_ismapped():
                    btn_tts.pack(side="left", padx=(0, 6))
            else:
                if btn_tts.winfo_ismapped():
                    btn_tts.pack_forget()

        cambio = False
        if base != self.ultimo_texto:
            self.ultimo_texto = base
            self.etiqueta.configure(text=base)
            log("label:%s" % base)
            cambio = True
        if hasattr(self, "lbl_hoy"):
            if hoy_txt:
                if not self.lbl_hoy.winfo_ismapped():
                    self.lbl_hoy.pack(side="left", padx=(4, 4), pady=4)
                if hoy_txt != getattr(self, "ultimo_hoy_texto", None) or self.lbl_hoy.cget("fg") != hoy_fg or self.lbl_hoy.cget("bg") != hoy_bg:
                    self.ultimo_hoy_texto = hoy_txt
                    self.lbl_hoy.configure(text=hoy_txt, fg=hoy_fg, bg=hoy_bg)
                    cambio = True
            else:
                if self.lbl_hoy.winfo_ismapped():
                    self.lbl_hoy.pack_forget()
                    self.ultimo_hoy_texto = ""
                    cambio = True

        self._actualizar_sprint_chip()
        self._actualizar_gdocs_chip()
        if self.menu_abierto and self.subvista == "contador" and time.time() - getattr(self, "_ultimo_contador_refresh", 0.0) >= 0.4:
            self._ultimo_contador_refresh = time.time()
            self._poblar_menu("contador")
            cambio = True

        if cambio:
            self.colocar()
        elif hasattr(self, "prog_canvas"):
            self._dibujar_progreso()

    def leer_datos(self):
        try:
            st = os.stat(self.ruta_json)
            clave = (st.st_mtime_ns, st.st_size)
        except Exception:
            return
        if clave == self.ultimo_mtime:
            return
        try:
            with open(self.ruta_json, encoding="utf-8") as f:
                datos = json.load(f)
        except Exception:
            return
        self.ultimo_mtime = clave
        self.datos = datos
        tema = datos.get("theme")
        if tema and hasattr(self, "lbl_brand"):
            self._aplicar_colores_tema(tema)
        pn = int(datos.get("palette_nonce", 0))
        if pn > getattr(self, "ultimo_palette_nonce", 0):
            self.ultimo_palette_nonce = pn
            if pn > 0 and hasattr(self, "root"):
                self.abrir_paleta()
        rn = int(datos.get("retarget_nonce", 0))
        if rn > getattr(self, "ultimo_retarget_nonce", 0):
            self.ultimo_retarget_nonce = rn
            dr = datos.get("doc_rect")
            if isinstance(dr, (list, tuple)) and len(dr) == 4:
                try:
                    ref = tuple(int(x) for x in dr)
                    nuevo_hw, _ = adquirir_writer(_candidatos_writer(self.pid), self.pid, ref)
                    if nuevo_hw and nuevo_hw != self.hwnd_writer:
                        self.hwnd_writer = nuevo_hw
                        self.rect_writer = None
                except Exception:
                    pass
        self.refrescar_texto()

    def _leer_respuesta(self):
        if not self.ruta_resp or not os.path.exists(self.ruta_resp):
            return
        try:
            mt = os.path.getmtime(self.ruta_resp)
            if mt == self.ultimo_resp_mtime:
                return
            with open(self.ruta_resp, encoding="utf-8") as f:
                resp = json.load(f)
            self.ultimo_resp_mtime = mt
            msg = str(resp.get("mensaje") or "").strip()
            if msg:
                self.toast_texto = msg[:44] + ("…" if len(msg) > 44 else "")
                self.toast_hasta = time.time() + 3.2
                self.refrescar_texto()
        except Exception:
            pass

    # --- bucle --------------------------------------------------------------
    def cerrar(self):
        log("cerrando")
        if self.paleta is not None:
            try:
                self.paleta.cerrar()
            except Exception:
                pass
        for sc in list(getattr(self, "_subclases", {}).values()):
            try:
                sc.restaurar()
            except Exception:
                pass
        if hasattr(self, "_subclases"):
            self._subclases.clear()
        try:
            self.root.destroy()
        except Exception:
            pass

    def tick(self):
        try:
            if not _pid_vivo(self.pid):
                log("sin_writer_cerrando")
                self.cerrar()
                return
            if not self.asegurar_writer():
                if self.visible_estado is True:
                    self.root.withdraw()
                    self.visible_estado = False
                    log("oculto_sin_writer")
                self._devolver_foco()
                self.root.after(300, self.tick)
                return
            if not user32.IsWindow(self.hwnd_writer):
                log("sin_writer_cerrando")
                self.cerrar()
                return
            if self.visible_estado is None:
                log("inicio pid=%d writer=%d" % (os.getpid(), self.hwnd_writer))
            fg = user32.GetForegroundWindow()
            if fg == self._hwnd_raiz() and self.hwnd_writer and not user32.IsIconic(self.hwnd_writer):
                self._devolver_foco()
                fg = user32.GetForegroundWindow()
            icono = bool(user32.IsIconic(self.hwnd_writer))
            hw_pal = self.paleta.hwnd_top() if self.paleta is not None else None
            ver = debe_verse(fg, self.hwnd_writer, self._hwnd_raiz(), icono, hwnd_paleta=hw_pal)
            rc = _rect(self.hwnd_writer)
            if ver:
                if self.visible_estado is not True:
                    self.sin_activate()
                    self.root.deiconify()
                    self.sin_activate()
                    if user32.GetForegroundWindow() == self._hwnd_raiz() and fg == self.hwnd_writer:
                        self._devolver_foco()
                    self.visible_estado = True
                    log("visible")
                if rc != self.rect_writer:
                    self.rect_writer = rc
                    self.colocar()
                self.leer_datos()
                self._leer_respuesta()
                ahora = time.time()
                if (self.datos or {}).get("sprint") and (ahora - getattr(self, "_ultimo_sprint_tick", 0.0)) >= 0.45:
                    self._ultimo_sprint_tick = ahora
                    self._actualizar_sprint_chip()
                if self.toast_texto and ahora >= self.toast_hasta:
                    self.refrescar_texto()
            else:
                if self.visible_estado is not False:
                    self.root.withdraw()
                    self.visible_estado = False
                    log("oculto_foco")
            self.root.after(120, self.tick)
        except Exception as e:
            log("tick_error:%s" % type(e).__name__)
            try:
                self.root.after(300, self.tick)
            except Exception:
                pass


def main():
    global LOG_RUTA
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--json", required=True)
    ap.add_argument("--metrica", required=True)
    ap.add_argument("--rect", default="")
    ap.add_argument("--log", default="")
    ap.add_argument("--perfil", default="")
    ap.add_argument("--cmd", default="")
    ap.add_argument("--resp", default="")
    a = ap.parse_args()
    LOG_RUTA = a.log or None
    rect_ref = None
    if a.rect:
        try:
            rect_ref = tuple(int(x) for x in a.rect.split(","))
        except Exception:
            rect_ref = None
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)  # PER_MONITOR_AWARE_V2
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    root = tk.Tk()
    Pildora(root, a.pid, rect_ref, a.json, a.metrica, ruta_cmd=a.cmd or None, ruta_resp=a.resp or None)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
