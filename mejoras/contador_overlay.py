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
    "borde": "#2E5361",
    "texto": "#9FE3D6",
    "fila": "#D8E6E8",
    "muted": "#8FA6AD",
    "hover": "#16222C",
    "accent": "#175E68",
    "sprint": "#8FA6AD",
    "progress_bg": "#1B2A35",
    "progress_fg": "#8FD8B4",
    "swatch_bg": "#0D141B",
    "swatch_doc": "#111B24",
    "swatch_border": "#243B4A",
}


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
        res.update({k: ov.get(k) or v for k, v in _DEFECTO_OVERLAY.items() if k in ov or k in _DEFECTO_OVERLAY})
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
        _forzar_foco_a_hwnd(self.hwnd_top())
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
            fila = tk.Frame(self.lista_frame, bg=bg, cursor="hand2")
            fila.pack(fill="x", pady=1)
            cat_lbl = tk.Label(fila, text=it.get("categoria", ""), bg=bg, fg=self.ov["texto"],
                               font=("Segoe UI", 8, "bold"), width=10, anchor="w", padx=8, pady=4)
            cat_lbl.pack(side="left")
            tit_lbl = tk.Label(fila, text=it.get("titulo", ""), bg=bg, fg=self.ov["fila"],
                               font=("Segoe UI", 9), anchor="w")
            tit_lbl.pack(side="left", fill="x", expand=True)
            atajo = it.get("atajo", "")
            widgets = [fila, cat_lbl, tit_lbl]
            if atajo:
                at_lbl = tk.Label(fila, text=atajo, bg=bg, fg=self.ov["muted"],
                                  font=("Consolas", 8), padx=8)
                at_lbl.pack(side="right")
                widgets.append(at_lbl)
            for wg in widgets:
                wg.bind("<Button-1>", lambda _e, i=idx: self._clic_item(i))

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

def formatear_capsula_hud(datos, metrica="palabras", formato_base=""):
    pal_hoy = datos.get("palabras_hoy")
    if pal_hoy is None:
        return formato_base
    return "%s · +%s hoy" % (formato_base, fmt_num(pal_hoy))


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
        self.subvista = "principal"
        self.paleta = None
        self.datos = None
        self.ultimo_mtime = None
        self.ultimo_resp_mtime = None
        self.ultimo_palette_nonce = 0
        self.tema_activo = None
        self.visible_estado = None
        self.ultimo_texto = None
        self.toast_texto = ""
        self.toast_hasta = 0.0
        self.metrica = "palabras"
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
        self.filas = {}
        self.fila_sprint = tk.Label(self.menu, text="", fg=self.ov["sprint"], bg=self.ov["fondo"],
                                    font=("Segoe UI", 9), anchor="w", padx=12, pady=3)

        # Cápsula inferior: [Aquarius ▾ | métricas | (Stop TTS)] + micro-barra de progreso
        self.barra_wrap = tk.Frame(self.cont, bg=self.ov["fondo"])
        self.barra_wrap.pack(side="bottom", fill="x")

        self.fila_capsula = tk.Frame(self.barra_wrap, bg=self.ov["fondo"])
        self.fila_capsula.pack(fill="x")

        self.lbl_brand = tk.Label(
            self.fila_capsula, text="Aquarius ▾", fg=self.ov["texto"], bg=self.ov["fondo"],
            font=("Segoe UI", 9, "bold"), padx=10, pady=5, cursor="hand2"
        )
        self.lbl_brand.pack(side="left")

        self.sep_capsula = tk.Frame(self.fila_capsula, bg=self.ov["borde"], width=1, height=14)
        self.sep_capsula.pack(side="left", pady=4)

        self.etiqueta = tk.Label(
            self.fila_capsula, text="…", fg=self.ov["fila"], bg=self.ov["fondo"],
            font=("Segoe UI", 9), padx=10, pady=5, cursor="hand2"
        )
        self.etiqueta.pack(side="left")

        self.btn_tts = tk.Label(
            self.fila_capsula, text="■ Voz", fg="#FFFFFF", bg=self.ov["accent"],
            font=("Segoe UI", 8, "bold"), padx=7, pady=2, cursor="hand2"
        )
        self.btn_tts.bind("<Button-1>", lambda _e: self.despachar_comando({"accion": "leer_en_voz_toggle"}))

        self.prog_canvas = tk.Canvas(self.barra_wrap, height=3, bg=self.ov["progress_bg"],
                                     highlightthickness=0, bd=0)
        self.prog_canvas.pack(fill="x", side="bottom")

        for wg in (self.lbl_brand, self.etiqueta, self.sep_capsula):
            wg.bind("<Button-1>", lambda _e: self.alternar_menu())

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

    def colocar(self):
        rc = _rect(self.hwnd_writer)
        if not rc:
            return
        self.root.update_idletasks()
        w = max(self.root.winfo_reqwidth(), 220 if not self.menu_abierto else 300)
        h = self.root.winfo_reqheight()
        eleva = 26 if (self.datos or {}).get("statusbar") else 6
        work = _area_trabajo_ventana(self.hwnd_writer)
        x = rc[0] + 18
        bottom_lim = min(rc[3], work[3]) if work else rc[3]
        y = max(rc[1] + 50, bottom_lim - 14 - eleva - h)
        if work:
            x = max(work[0] + 6, min(x, work[2] - w - 6))
            y = max(work[1] + 6, min(y, work[3] - h - 6))
        self.root.geometry("%dx%d+%d+%d" % (w, h, x, y))
        try:
            user32.SetWindowPos(
                wintypes.HWND(self._hwnd_raiz()), wintypes.HWND(-1),
                0, 0, 0, 0, 0x0002 | 0x0001 | 0x0010,
            )
        except Exception:
            pass
        self._dibujar_progreso()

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
        self.barra_wrap.configure(bg=self.ov["fondo"])
        self.fila_capsula.configure(bg=self.ov["fondo"])
        self.lbl_brand.configure(fg=self.ov["texto"], bg=self.ov["fondo"])
        self.sep_capsula.configure(bg=self.ov["borde"])
        self.etiqueta.configure(fg=self.ov["fila"], bg=self.ov["fondo"])
        self.btn_tts.configure(bg=self.ov["accent"])
        self.prog_canvas.configure(bg=self.ov["progress_bg"])
        if self.menu_abierto:
            self._poblar_menu(self.subvista)
        self._dibujar_progreso()

    def _dibujar_progreso(self):
        try:
            cv = self.prog_canvas
            cv.delete("all")
            w = max(120, self.root.winfo_reqwidth() - 2)
            cv.configure(width=w)
            pal_ses = int((self.datos or {}).get("palabras_sesion", 0))
            meta = max(1, int((self.datos or {}).get("meta_sesion", 500)))
            ratio = min(1.0, max(0.0, pal_ses / float(meta)))
            if ratio > 0:
                cv.create_rectangle(0, 0, max(4, int(w * ratio)), 3, fill=self.ov["progress_fg"], outline="")
        except Exception:
            pass

    # --- menú desplegable jerárquico Aquarius ▾ -----------------------------
    def _clic_raiz(self, event):
        if event.widget in self.filas.values() or event.widget is getattr(self, "fila_sprint", None):
            return
        self.alternar_menu()

    def alternar_menu(self):
        if self.menu_abierto:
            self.menu.pack_forget()
            self.menu_abierto = False
            self.subvista = "principal"
            log("menu:cerrado")
        else:
            self.subvista = "principal"
            self._poblar_menu("principal")
            self.menu.pack(side="top", fill="x")
            self.menu_abierto = True
            log("menu:abierto")
        self.colocar()
        self.root.after(10, self._devolver_foco)

    def _agregar_item_menu(self, texto, cmd_fn, activo=False, swatch=None, sufijo=""):
        ov = self.ov
        fila = tk.Frame(self.menu, bg=ov["fondo"], cursor="hand2")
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
        tk.Frame(self.menu, bg=self.ov["borde"], height=1).pack(fill="x", padx=8, pady=3)

    def _poblar_menu(self, vista):
        self.subvista = vista
        for w in self.menu.winfo_children():
            if w is not self.fila_sprint:
                w.destroy()
        self.filas = {}
        d = self.datos or {}
        ws_act = d.get("workspace", "word")
        tema_act = d.get("theme", "word_gris_oscuro")

        if vista == "principal":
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
            self._agregar_item_menu("Sprint de escritura", lambda: self._accion_menu({"accion": "sprint_toggle"}))
            self._agregar_item_menu("Guardar snapshot y diff", lambda: self._accion_menu({"accion": "guardar_snapshot", "abrir_diff": True}))
            self._agregar_item_menu("Exportar limpio (AO3 / MD / DOCX)", lambda: self._cambiar_vista("exportar"), sufijo="▸")
            self._agregar_separador()
            self._agregar_item_menu("Paleta de comandos", self.abrir_paleta, sufijo="Ctrl+Alt+A")
            self._agregar_item_menu("Métricas del contador", lambda: self._cambiar_vista("metricas"), sufijo="▸")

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
                if sp.get("meta_palabras"):
                    self.fila_sprint.configure(text="Sprint: +%d / %d pal." % (sp["ganadas"], sp["meta_palabras"]))
                else:
                    self.fila_sprint.configure(text="Sprint: +%d pal." % sp["ganadas"])
                self.fila_sprint.pack(fill="x")
            self._agregar_separador()
            self.filas["oculto"] = self._agregar_item_menu("Ocultar HUD", lambda: self.elegir("oculto"))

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

    def marcar_fila_actual(self):
        for clave, fila in self.filas.items():
            fila.configure(fg=self.ov["texto"] if clave == self.metrica else self.ov["fila"])

    def elegir(self, clave):
        if clave == "oculto":
            try:
                with open(self.ruta_metrica, "w", encoding="utf-8") as f:
                    f.write("oculto")
            except Exception:
                pass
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

    def refrescar_texto(self):
        if not self.datos:
            return
        if getattr(self, "toast_texto", "") and time.time() < getattr(self, "toast_hasta", 0.0):
            txt = self.toast_texto
        else:
            self.toast_texto = ""
            base = self.formato(self.datos)
            txt = formatear_capsula_hud(self.datos, getattr(self, "metrica", "palabras"), base)
        btn_tts = getattr(self, "btn_tts", None)
        if btn_tts is not None:
            if self.datos.get("tts_activo"):
                if not btn_tts.winfo_ismapped():
                    btn_tts.pack(side="left", padx=(0, 8))
            else:
                if btn_tts.winfo_ismapped():
                    btn_tts.pack_forget()
        if txt != self.ultimo_texto:
            self.ultimo_texto = txt
            self.etiqueta.configure(text=txt)
            log("label:%s" % txt)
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
                self.toast_hasta = time.time() + 2.6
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
                if self.toast_texto and time.time() >= self.toast_hasta:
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
