# -*- coding: utf-8 -*-
r"""Píldora flotante de conteo para LibreOffice Writer (estilo Google Docs, estética AQUARIUS).

Ventana externa sin bordes (Tk), con estilos Win32 WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW para no
robar jamás el foco. No habla UNO: lee las métricas que el motor escribe en un JSON (sondeo) y
persigue la ventana de Writer tracked por HWND (solo marcos principales de Writer del PID dado;
hreposiciona al mover/redimensionar, se oculta si otro HWND —Calc, dialogo, Centro de inicio— toma
el foco o si Writer se minimiza, y se cierra sola si la ventana de Writer desaparece). Log acotado
con rotacion (256 KB a .1/.2) solo en la ruta pasada con --log.

Uso (lo lanza el motor al iniciar el contador):
  pythonw contador_overlay.py --pid <PID de soffice.bin> --json <ruta.json> --metrica <ruta.txt>
                              [--rect x,y,w,h] [--log <ruta.log>]
"""
import argparse, ctypes, json, os, sys, time
import tkinter as tk
from ctypes import wintypes

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
GWL_EXSTYLE = -20
GW_OWNER = 4  # GetWindow: ventana dueña de una ventana top-level (dialogos), no el padre (GetParent)

# HWNDs en 64 bits: sin restype HWND, ctypes devuelve c_int y trunca el identificador.
user32.GetWindow.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetParent.restype = wintypes.HWND
user32.GetParent.argtypes = [wintypes.HWND]

METRICAS = [("paginas", "Páginas"), ("palabras", "Palabras"),
            ("caracteres", "Caracteres"), ("sin_espacios", "Caracteres sin espacios")]

# F3.2: colores AQUARIUS desde aquarius_theme.json junto a este script (copia instalada en
# $(user)/Scripts/python). Si el JSON no se puede leer, valores por defecto = paleta A exacta.
_DEFECTO_OVERLAY = {"fondo": "#111C24", "borde": "#2E5361", "texto": "#9FE3D6",
                    "fila": "#D8E6E8", "hover": "#16222C", "sprint": "#8FA6AD"}


def _colores_overlay():
    try:
        ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "aquarius_theme.json")
        with open(ruta, encoding="utf-8") as f:
            ov = json.load(f).get("overlay") or {}
        return {k: ov.get(k) or v for k, v in _DEFECTO_OVERLAY.items()}
    except Exception:
        return dict(_DEFECTO_OVERLAY)


COLORES_OVERLAY = _colores_overlay()

LOG_RUTA = None
LOG_MAX_BYTES = 262144  # 256 KB por archivo; rota a .1/.2
LOG_COPIAS = 2
# DEUDA C18: tope duro. Un mensaje unico se trunca a LOG_MSG_MAX_BYTES al escribir; y si
# la rotacion falla (archivo bloqueado) y el log supera LOG_CAP_DURO_BYTES, el archivo se
# trunca a ese cap conservando la cola — el log nunca crece sin bound.
LOG_MSG_MAX_BYTES = 4096
LOG_CAP_DURO_BYTES = 1048576  # 1 MB


def rotar_log(ruta, max_bytes=None, copias=None):
    """Acota el log: si supera max_bytes, rota ruta->ruta.1->ruta.2 (descarta lo mas viejo).
    Sin desborde no toca nada. Devuelve True si roto."""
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
    """DEUDA C18: si el archivo supera el cap duro, lo reescribe con su cola (ultimos
    `cap` bytes). Silencioso ante fallos: es red de seguridad del log, nunca debe romper
    el overlay. Devuelve True si truncó."""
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
    # Solo hora + transicion/tipo de error que pase el llamante: nunca texto del documento.
    if not LOG_RUTA:
        return
    try:
        carpeta = os.path.dirname(os.path.abspath(LOG_RUTA))
        if carpeta and not os.path.isdir(carpeta):
            os.makedirs(carpeta, exist_ok=True)
        rotar_log(LOG_RUTA)
        # DEUDA C18: mensaje truncado a N bytes (un error con traceback gigante no inunda).
        txt = str(msg).encode("utf-8", "ignore")[:LOG_MSG_MAX_BYTES].decode("utf-8", "ignore")
        with open(LOG_RUTA, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"), txt))
        _truncar_log_a_cap(LOG_RUTA)  # si la rotacion fallo, el cap duro manda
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
    """Rect de trabajo de la ventana: DWMWA_EXTENDED_FRAME_BOUNDS si está disponible
    (marco extendido del tema, sin la sombra invisible), si no el rect del cliente en pantalla."""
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
    """True si el proceso sigue vivo (OpenProcess seguro; jamas os.kill(pid, 0) en Windows:
    eso llamaria a TerminateProcess)."""
    try:
        kernel32 = ctypes.windll.kernel32
        h = kernel32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        codigo = wintypes.DWORD(0)
        ok = kernel32.GetExitCodeProcess(h, ctypes.byref(codigo))
        kernel32.CloseHandle(h)
        return bool(ok) and codigo.value == 259  # STILL_ACTIVE
    except Exception:
        return True  # ante la duda, no cerrar


user32.CallWindowProcW.restype = ctypes.c_ssize_t
user32.CallWindowProcW.argtypes = [ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                   ctypes.c_size_t, ctypes.c_ssize_t]


class _SubclaseNoActivate:
    """Subclasifica el WndProc para devolver MA_NOACTIVATE ante WM_MOUSEACTIVATE:
    clic en píldora o tarjeta nunca activa esta ventana ni roba el foco de Writer."""

    def __init__(self, hwnd):
        self.orig = user32.GetWindowLongPtrW(hwnd, -4)
        self.callback = _WNDPROC_TYPE(self._proc)
        # Con argtypes c_ssize_t (aplicar_noactivate), el callback debe ir como entero-puntero.
        ptr = ctypes.cast(self.callback, ctypes.c_void_p).value
        user32.SetWindowLongPtrW(hwnd, -4, ptr)

    def _proc(self, hwnd, msg, wp, lp):
        if msg == 0x0021:  # WM_MOUSEACTIVATE
            return 3  # MA_NOACTIVATE
        return user32.CallWindowProcW(self.orig, hwnd, msg, wp, lp)


# Separadores de titulo aceptados antes de "LibreOffice Writer": hyphen-minus, em dash,
# en dash, bullet (U+2022: el que usa LO 26.8 en vivo, medido en F3.4) y middot (U+00B7).
SEPARADORES_TITULO_WRITER = "-—–•·"


def es_ventana_writer(c):
    """True solo para un marco principal de Writer: sin dueno (no es dialogo), clase no de dialogo
    estandar y titulo exacto 'LibreOffice Writer' o terminado en '<separador> LibreOffice Writer'
    (separador en SEPARADORES_TITULO_WRITER; LO 26.8 usa bullet U+2022, versiones previas '-').
    Calc, el Centro de inicio y los dialogos del mismo PID no cumplen esto aunque compartan proceso."""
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
    """Elige el HWND de Writer entre candidatos simulados/reales (dicts con hwnd/pid/titulo/rect/
    visible/iconica/clase/dueno): solo Writer visible, no minimizado, de este PID y con rect valido.
    Con rect_ref (x,y,w,h del marco UNO) gana el mas parecido (empate: menor HWND); sin referencia,
    un solo Writer vale y varios es ambiguo (None)."""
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
        # Empate exacto (rects identicos): desempate determinista por menor HWND, nunca por orden de EnumWindows.
        def clave(c):
            dist = (abs(c["rect"][0] - rect_ref[0]) + abs(c["rect"][1] - rect_ref[1])
                    + abs((c["rect"][2] - c["rect"][0]) - rect_ref[2])
                    + abs((c["rect"][3] - c["rect"][1]) - rect_ref[3]))
            return (dist, c["hwnd"] or 0)
        return min(validos, key=clave)["hwnd"]
    if len(validos) != 1:
        return None  # varios Writer sin referencia: ambiguo; se oculta en vez de adivinar el mayor
    return validos[0]["hwnd"]


def adquirir_writer(candidatos, pid, rect_ref):
    """Primera adquisicion: usa rect_ref solo ahi. Devuelve (hwnd, rect_ref_restante):
    si encontro, el rect_ref se consume (None) para no reutilizarlo tras perder el tracked;
    si aun no hay Writer, se conserva para reintentar (p. ej. movido antes del primer find)."""
    hwnd = elegir_writer(candidatos, pid, rect_ref)
    if hwnd is None:
        return (None, rect_ref)
    return (hwnd, None)


def sigue_siendo_writer(c, pid):
    """Identidad del HWND tracked, revalidada en cada tick con los datos actuales de esa ventana:
    mismo PID y sigue siendo marco principal de Writer (titulo/dueno/clase). Ignora visible/iconica:
    un Writer minimizado conserva la identidad (lo oculta la visibilidad, no la re-busqueda).
    Si el handle fue reutilizado (Calc, otro PID, dialogo), devuelve False y hay que re-buscar."""
    if not c:
        return False
    try:
        return c.get("pid") == pid and es_ventana_writer(c)
    except Exception:
        return False


def _datos_ventana(hwnd):
    """Datos actuales de un HWND (Win32 real) con la misma forma que los candidatos simulados:
    pid/titulo/rect/visible/iconica/clase/dueno. El dueno sale de GetWindow(GW_OWNER), no de
    GetParent (padre de hijos; para top-level lo que distingue un dialogo es su dueña)."""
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
    """Enumera las ventanas visibles del PID (Win32 real) como dicts de _datos_ventana.

    DEUDA C19: el PID se filtra DURANTE la enumeracion (GetWindowThreadProcessId barato)
    antes de cualquier otra extraccion; _datos_ventana solo corre para las ventanas
    visibles del PID buscado. Los _*_fn son seam de prueba (None = fronteras reales,
    resueltas en el momento de la llamada)."""
    enum_windows = _enum_windows or user32.EnumWindows
    datos_fn = _datos_fn or _datos_ventana
    pid_fn = _pid_fn or _pid_de
    visible_fn = _visible_fn or (lambda h: bool(user32.IsWindowVisible(h)))
    candidatos = []

    def cb(hwnd, _):
        try:
            if pid_fn(hwnd) != pid:
                return True  # otro proceso: ni visibilidad ni datos se extraen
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


def debe_verse(fg, hwnd_writer, hwnd_pildora, iconica):
    """Visibilidad ligada al HWND concreto, nunca al PID: solo con foco en el Writer tracked o en la
    propia pildora, y nunca minimizado. Calc, dialogos u otra app (mismo PID o no) ocultan la pildora."""
    if iconica or not hwnd_writer:
        return False
    return fg == hwnd_writer or fg == hwnd_pildora


def buscar_writer(pid, rect_ref):
    """Enumera las ventanas del PID (Win32 real) y delega en elegir_writer: solo marcos principales
    de Writer visibles; con rect de referencia gana el mas parecido (desempate determinista por HWND);
    sin referencia y con varios Writer devuelve None (ambiguo, no se adivina)."""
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
    """Aplica esquinas redondeadas sutiles y color de borde Win11 (DWM).
    Degrada de forma silenciosa en Windows 10 (atributos 33/34 devuelven E_INVALIDARG
    sin escribir en log ni lanzar excepciones)."""
    if not hwnd:
        return
    try:
        dwm = _dwm if _dwm is not None else ctypes.windll.dwmapi
    except Exception:
        return
    try:
        # DWMWA_WINDOW_CORNER_PREFERENCE = 33; DWMWCP_ROUNDSMALL = 3 (esquinas sutiles 4px)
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
            # DWMWA_BORDER_COLOR = 34
            bcol = ctypes.c_uint32(cref)
            dwm.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                wintypes.DWORD(34),
                ctypes.byref(bcol),
                wintypes.DWORD(ctypes.sizeof(bcol)),
            )
        except Exception:
            pass


def aplicar_noactivate(hwnd):
    # Ojo 64-bit: sin restype c_ssize_t, ctypes trunca el LONG_PTR y el estilo queda mal.
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    estilo = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, estilo | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)


def fmt_num(n):
    return "{:,}".format(int(n)).replace(",", ".")


def plural(n, sing, plu):
    return sing if int(n) == 1 else plu


class Pildora:
    def __init__(self, root, pid, rect_ref, ruta_json, ruta_metrica):
        self.root = root
        # F3.4 fix round 1 (foco): NOACTIVATE/subclase sobre la toplevel real desde el primer
        # momento (Tk() ya la creo y activo antes de este __init__; los attributes restylean,
        # por eso tambien antes de withdraw). Sin esto la raiz queda foreground al arrancar.
        self.sin_activate()
        self.pid = pid
        self.rect_ref = rect_ref
        self.ruta_json = ruta_json
        self.ruta_metrica = ruta_metrica
        self.hwnd_writer = None
        self.rect_writer = None
        self.menu_abierto = False
        self.datos = None
        self.ultimo_mtime = None
        self.visible_estado = None
        self.ultimo_texto = None
        self.metrica = "palabras"
        try:
            with open(ruta_metrica, encoding="utf-8") as f:
                m0 = f.read().strip()
                if m0 in ("paginas", "palabras", "caracteres", "sin_espacios"):
                    self.metrica = m0
        except Exception:
            pass
        ov = COLORES_OVERLAY
        root.title("AQUARIUSContador")
        root.overrideredirect(True)
        root.configure(bg=ov["borde"])
        self.cont = tk.Frame(root, bg=ov["fondo"], bd=0)
        self.cont.pack(fill="both", expand=True, padx=1, pady=1)
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        try:
            root.attributes("-alpha", 0.94)
        except Exception:
            pass
        try:
            root.attributes("-toolwindow", True)
        except Exception:
            pass
        self.menu = tk.Frame(self.cont, bg=ov["fondo"])
        self.filas = {}
        for clave, etiqueta in METRICAS + [("oculto", "Ocultar contador")]:
            fila = tk.Label(self.menu, text=etiqueta, fg=ov["fila"], bg=ov["fondo"],
                            font=("Segoe UI", 10), anchor="w", padx=12, pady=3, cursor="hand2")
            fila.pack(fill="x")
            fila.bind("<Button-1>", lambda e, k=clave: self.elegir(k))
            fila.bind("<Enter>", lambda e, f=fila: f.configure(bg=ov["hover"]))
            fila.bind("<Leave>", lambda e, f=fila: f.configure(bg=ov["fondo"]))
            self.filas[clave] = fila
        self.fila_sprint = tk.Label(self.menu, text="", fg=ov["sprint"], bg=ov["fondo"],
                                    font=("Segoe UI", 10), anchor="w", padx=12, pady=3)
        self.etiqueta = tk.Label(self.cont, text="…", fg=ov["texto"], bg=ov["fondo"],
                                 font=("Segoe UI", 10), padx=12, pady=5, cursor="hand2")
        self.etiqueta.pack(side="bottom")
        # Bind unico en la raiz (los bindtags de cada widget incluyen al toplevel):
        # clic en etiqueta/marco alterna; clic en una fila solo elige (guarda por widget).
        root.bind("<Button-1>", self._clic_raiz)
        self.sin_activate()
        root.withdraw()
        self.root.after(120, self.tick)

    # --- ventana Writer -----------------------------------------------------
    def asegurar_writer(self):
        # Cada tick: IsWindow no basta (el handle puede reciclarse). Se revalidan PID/titulo/dueno/clase
        # actuales del HWND tracked; si ya no es ese Writer, se limpia y se re-busca (rect_ref ya consumido
        # tras la primera adquisicion, asi que varios Writer sin referencia no se adivinan).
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
        w = self.root.winfo_reqwidth()
        h = self.root.winfo_reqheight()
        eleva = 24 if (self.datos or {}).get("statusbar") else 0
        self.root.geometry("%dx%d+%d+%d" % (w, h, rc[0] + 18, rc[3] - 18 - eleva - h))

    def _hwnd_raiz(self):
        """HWND top-level real de la raiz Tk (el ancestro sin padre). F3.4 fix round 1: winfo_id()
        de Tk es una ventana hija; la que Windows activa (y la titulada AQUARIUSContador) es el
        ancestro. Comparar/forzar sobre winfo_id() nunca ve el foreground real (medido: fg
        constante != winfo_id en cada tick de arranque). Sin cache: Tk recrea el HWND al aplicar
        overrideredirect/attributes, un hwnd cacheado quedaria obsoleto (medido tambien)."""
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
        # NOACTIVATE sobre la toplevel real (ancestro) y tambien sobre winfo_id (hija): la
        # activacion de Windows va a la toplevel; el clic llega a la hija. La subclase se
        # reinstala si Tk recreo el HWND (overrideredirect): si no, queda sobre una ventana muerta.
        h_raiz = self._hwnd_raiz()
        for _h in (h_raiz, self.root.winfo_id()):
            try:
                aplicar_noactivate(_h)
            except Exception:
                pass
        if getattr(self, "_subclase_hwnd", None) != h_raiz:
            try:
                self._subclase = _SubclaseNoActivate(h_raiz)
                self._subclase_hwnd = h_raiz
            except Exception:
                self._subclase = None
                self._subclase_hwnd = h_raiz
        _aplicar_estetica_dwm(h_raiz, COLORES_OVERLAY["borde"])
        # SIN propietario (GWLP_HWNDPARENT) a proposito: con dueno Writer, Windows entrega
        # el clic a la activacion del dueno y la pildora nunca recibe el Button-1 (verificado).
        # El atributo topmost ya la mantiene sobre Writer sin necesidad de dueno.

    def _devolver_foco(self):
        """Si la raiz de la pildora quedo foreground (activacion de Tk al crear/mostrar pese a
        NOACTIVATE), devuelve el foco a Writer. AttachThreadInput al hilo del foreground:
        sin el, SetForegroundWindow desde este proceso puede fallar en silencio (medido en
        F3.4: fg=pildora persistente >=20 s con el SetForegroundWindow directo del tick)."""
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

    # --- menú ---------------------------------------------------------------
    def _clic_raiz(self, event):
        if event.widget in self.filas.values() or event.widget is getattr(self, "fila_sprint", None):
            return
        self.alternar_menu()

    def alternar_menu(self):
        if self.menu_abierto:
            self.menu.pack_forget()
            self.menu_abierto = False
            log("menu:cerrado")
        else:
            self.marcar_fila_actual()
            sp = (self.datos or {}).get("sprint")
            if sp:
                if sp.get("meta_palabras"):
                    self.fila_sprint.configure(text="Sprint: +%d / %d pal." % (sp["ganadas"], sp["meta_palabras"]))
                else:
                    self.fila_sprint.configure(text="Sprint: +%d pal." % sp["ganadas"])
                self.fila_sprint.pack(fill="x", before=self.filas["oculto"])
            else:
                self.fila_sprint.pack_forget()
            self.menu.pack(side="top", fill="x")
            self.menu_abierto = True
            log("menu:abierto")
        self.colocar()

    def marcar_fila_actual(self):
        for clave, fila in self.filas.items():
            fila.configure(fg=COLORES_OVERLAY["texto"] if clave == self.metrica else COLORES_OVERLAY["fila"])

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
        txt = self.formato(self.datos)
        if txt != self.ultimo_texto:
            self.ultimo_texto = txt
            self.etiqueta.configure(text=txt)
            log("label:%s" % txt)
            self.colocar()

    def leer_datos(self):
        try:
            mt = os.path.getmtime(self.ruta_json)
        except Exception:
            return
        if mt == self.ultimo_mtime:
            return
        try:
            with open(self.ruta_json, encoding="utf-8") as f:
                datos = json.load(f)
        except Exception:
            # Lectura a medias (os.replace del motor en curso, o bloqueo momentaneo en Windows):
            # no se marca el mtime como leido, asi el siguiente tick lo reintenta. Antes se
            # marcaba antes de leer y la pildora se quedaba con la cifra vieja hasta otro cambio.
            return
        self.ultimo_mtime = mt
        self.datos = datos
        self.refrescar_texto()

    # --- bucle --------------------------------------------------------------
    def cerrar(self):
        log("cerrando")
        try:
            self.root.destroy()
        except Exception:
            pass

    def tick(self):
        try:
            if not _pid_vivo(self.pid):
                # soffice murio del todo: salir limpio (antes asegurar_writer reintentaba para siempre)
                log("sin_writer_cerrando")
                self.cerrar()
                return
            if not self.asegurar_writer():
                # soffice vivo pero sin ventana de Writer (p. ej. Inicio rápido en la bandeja): la píldora no
                # debe quedarse flotando con la última cifra; se oculta y sigue buscando ventana.
                if self.visible_estado is True:
                    self.root.withdraw()
                    self.visible_estado = False
                    log("oculto_sin_writer")
                # F3.4 fix round 1: si la raiz quedo foreground buscando, devolver el foco si hay Writer.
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
                # Tk puede activar la ventana al mostrarla pese a NOACTIVATE: devolver el foco a Writer
                # (AttachThreadInput; el SetForegroundWindow directo fallaba en silencio en el arranque).
                self._devolver_foco()
                fg = user32.GetForegroundWindow()
            icono = bool(user32.IsIconic(self.hwnd_writer))
            # Solo el HWND tracked (o la propia pildora): otra ventana del mismo PID ya no mantiene la pildora.
            ver = debe_verse(fg, self.hwnd_writer, self._hwnd_raiz(), icono)
            rc = _rect(self.hwnd_writer)
            if ver:
                if self.visible_estado is not True:
                    # NOACTIVATE/subclase ANTES y DESPUES de mostrar: Tk puede restylear
                    # la ventana en deiconify y sin el segundo pase la pildora roba el foco.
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
    a = ap.parse_args()
    LOG_RUTA = a.log or None
    rect_ref = None
    if a.rect:
        try:
            rect_ref = tuple(int(x) for x in a.rect.split(","))
        except Exception:
            rect_ref = None
    try:
        ctypes.windll.shcore.SetProcessDpiAwarenessContext(-4)  # PER_MONITOR_AWARE_V2
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    root = tk.Tk()
    Pildora(root, a.pid, rect_ref, a.json, a.metrica)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
