# -*- coding: utf-8 -*-
"""Interfaz Windows 10 nativa (Tkinter, bordes 1px) para el Auditor de Prosa y Visor de Snapshots.

Se lanza en un subproceso pythonw desacoplado de LibreOffice y se comunica con el motor
mediante archivos JSON (aquarius-cmd.json / auditor-datos.json). Clicar un hallazgo mueve
el cursor en Writer al párrafo/posición exacta sin editar el texto automáticamente.
"""
import argparse
import datetime
import json
import os
import sys
import tkinter as tk
from tkinter import ttk

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

import herramientas_prosa as hp  # noqa: E402

CATEGORIAS = (
    ("todas", "Todos"),
    ("eco", "Ecos léxicos"),
    ("adverbio_mente", "-mente"),
    ("muletilla", "Muletillas"),
    ("parrafo_largo", "Párrafos largos"),
    ("comillas", "Comillas / Diálogo"),
)

CAT_ETIQUETA = {
    "eco": "ECO",
    "adverbio_mente": "-MENTE",
    "muletilla": "MULETILLA",
    "parrafo_largo": "PÁRRAFO",
    "comillas": "COMILLAS",
}

CAT_COLOR = {
    "eco": "#F59E0B",
    "adverbio_mente": "#38BDF8",
    "muletilla": "#A78BFA",
    "parrafo_largo": "#FB7185",
    "comillas": "#F87171",
}


def _enviar_cmd(ruta_cmd, payload):
    if not ruta_cmd:
        return
    p = dict(payload)
    p["nonce"] = str(int(datetime.datetime.now().timestamp() * 1000))
    hp._atomico_escribir_json(ruta_cmd, p)


class AuditorProsaApp:
    def __init__(self, root, ruta_datos, ruta_cmd=None, oscuro=True):
        self.root = root
        self.ruta_datos = ruta_datos
        self.ruta_cmd = ruta_cmd
        self.oscuro = bool(oscuro)
        self.ultimo_mtime = None
        self.datos = {"resumen": {}, "hallazgos": [], "documento": "Documento"}
        self.filtro = "todas"
        self.botones_filtro = {}

        if self.oscuro:
            self.c = {
                "bg": "#15181D", "panel": "#1E2228", "borde": "#353C49",
                "fg": "#EEF1F6", "muted": "#9AA4B4", "hover": "#2B3240",
                "accent": "#3B82F6", "bar_corta": "#34D399", "bar_media": "#60A5FA", "bar_larga": "#F472B6",
            }
        else:
            self.c = {
                "bg": "#F3F4F6", "panel": "#FFFFFF", "borde": "#D0D7DE",
                "fg": "#1F2328", "muted": "#57606A", "hover": "#EFF3F8",
                "accent": "#185ABD", "bar_corta": "#059669", "bar_media": "#2563EB", "bar_larga": "#DB2777",
            }

        self._construir()
        self.cargar_datos(forzar=True)
        self.root.after(400, self._poll_datos)

    def _construir(self):
        c = self.c
        self.root.title("Aquarius — Auditor de Prosa (No destructivo)")
        self.root.configure(bg=c["bg"])
        self.root.geometry("760x610")
        self.root.minsize(640, 480)

        try:
            st = ttk.Style(self.root)
            st.theme_use("clam")
            st.configure(
                "Vertical.TScrollbar",
                troughcolor=c["panel"],
                background=c["borde"],
                bordercolor=c["panel"],
                arrowcolor=c["muted"],
                lightcolor=c["borde"],
                darkcolor=c["borde"],
            )
            st.map("Vertical.TScrollbar", background=[("active", c["muted"])])
        except Exception:
            pass

        marco = tk.Frame(self.root, bg=c["bg"], highlightbackground=c["borde"], highlightthickness=1)
        marco.pack(fill="both", expand=True, padx=8, pady=8)

        # Cabecera
        hdr = tk.Frame(marco, bg=c["panel"], highlightbackground=c["borde"], highlightthickness=1, padx=12, pady=8)
        hdr.pack(fill="x", padx=6, pady=(6, 4))
        self.lbl_titulo = tk.Label(hdr, text="Auditor de Prosa", bg=c["panel"], fg=c["fg"],
                                   font=("Segoe UI", 12, "bold"))
        self.lbl_titulo.pack(side="left")
        tk.Button(hdr, text="Re-analizar", bg=c["accent"], fg="#FFFFFF", relief="flat",
                  padx=10, pady=3, cursor="hand2", font=("Segoe UI", 9, "bold"),
                  command=self._solicitar_reanalisis).pack(side="right")

        # Tarjeta de métricas + Ritmo oracional
        tarj = tk.Frame(marco, bg=c["panel"], highlightbackground=c["borde"], highlightthickness=1, padx=12, pady=8)
        tarj.pack(fill="x", padx=6, pady=4)
        self.lbl_resumen = tk.Label(tarj, text="Analizando…", bg=c["panel"], fg=c["fg"],
                                    font=("Segoe UI", 9), anchor="w", justify="left")
        self.lbl_resumen.pack(fill="x")
        leg = tk.Frame(tarj, bg=c["panel"])
        leg.pack(fill="x", pady=(6, 2))
        tk.Label(leg, text="Ritmo por oración:", bg=c["panel"], fg=c["muted"],
                 font=("Segoe UI", 7, "bold")).pack(side="left", padx=(0, 8))
        for col_l, txt_l in ((c["bar_corta"], "■ ≤8 cortas"),
                             (c["bar_media"], "■ 9–20 medias"),
                             (c["bar_larga"], "■ >20 largas")):
            tk.Label(leg, text=txt_l, bg=c["panel"], fg=col_l,
                     font=("Segoe UI", 7, "bold")).pack(side="left", padx=(0, 10))
        self.canvas_ritmo = tk.Canvas(tarj, height=44, bg=c["panel"], highlightthickness=0, bd=0)
        self.canvas_ritmo.pack(fill="x", pady=(2, 0))

        # Barra de filtros
        filt = tk.Frame(marco, bg=c["bg"])
        filt.pack(fill="x", padx=6, pady=4)
        for key, etq in CATEGORIAS:
            b = tk.Button(filt, text=etq, bg=c["panel"], fg=c["fg"], relief="flat",
                          highlightbackground=c["borde"], highlightthickness=1,
                          padx=8, pady=3, cursor="hand2", font=("Segoe UI", 8),
                          command=lambda k=key: self._elegir_filtro(k))
            b.pack(side="left", padx=(0, 4))
            self.botones_filtro[key] = b

        # Lista scrolleable de hallazgos
        cont_lista = tk.Frame(marco, bg=c["panel"], highlightbackground=c["borde"], highlightthickness=1)
        cont_lista.pack(fill="both", expand=True, padx=6, pady=(2, 6))

        self.canvas_lista = tk.Canvas(cont_lista, bg=c["panel"], highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(cont_lista, orient="vertical", command=self.canvas_lista.yview)
        self.inner = tk.Frame(self.canvas_lista, bg=c["panel"])
        self.inner.bind("<Configure>", lambda _e: self.canvas_lista.configure(scrollregion=self.canvas_lista.bbox("all")))
        self.win_id = self.canvas_lista.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas_lista.bind("<Configure>", lambda e: self.canvas_lista.itemconfigure(self.win_id, width=e.width))
        self.canvas_lista.configure(yscrollcommand=sb.set)
        self.canvas_lista.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.canvas_lista.bind_all("<MouseWheel>", lambda e: self.canvas_lista.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        pie = tk.Label(marco, text="Haz clic en cualquier hallazgo para saltar al párrafo exacto en Writer (no modifica el texto).",
                       bg=c["bg"], fg=c["muted"], font=("Segoe UI", 8), anchor="w")
        pie.pack(fill="x", padx=8, pady=(0, 4))

    def _solicitar_reanalisis(self):
        _enviar_cmd(self.ruta_cmd, {"accion": "reanalizar_prosa", "ruta_datos": self.ruta_datos})

    def _elegir_filtro(self, key):
        self.filtro = key
        self._repintar()

    def _poll_datos(self):
        self.cargar_datos(forzar=False)
        self.root.after(400, self._poll_datos)

    def cargar_datos(self, forzar=False):
        if not self.ruta_datos or not os.path.exists(self.ruta_datos):
            return
        try:
            mt = os.path.getmtime(self.ruta_datos)
            if not forzar and mt == self.ultimo_mtime:
                return
            with open(self.ruta_datos, encoding="utf-8") as f:
                self.datos = json.load(f)
            self.ultimo_mtime = mt
            self._repintar()
        except Exception:
            pass

    def _repintar(self):
        c = self.c
        res = self.datos.get("resumen") or {}
        doc_nom = self.datos.get("documento") or "Documento"
        self.lbl_titulo.configure(text=f"Auditor de Prosa — {doc_nom}")

        pal = res.get("palabras", 0)
        orr = res.get("oraciones", 0)
        dens = res.get("densidad_mente_pct", 0.0)
        ritmo = res.get("ritmo_oraciones") or {}
        prom = ritmo.get("promedio_palabras", 0.0)
        mx = ritmo.get("max_palabras", 0)
        conteos = res.get("conteos") or {}

        self.lbl_resumen.configure(
            text=(
                f"{pal:,} palabras · {orr} oraciones (media {prom} pal., máx {mx}) · "
                f"Adverbios -mente: {res.get('adverbios_mente', 0)} ({dens}%)\n"
                f"Ritmo: {ritmo.get('cortas', 0)} cortas (≤8) · {ritmo.get('medias', 0)} medias (9–20) · "
                f"{ritmo.get('largas', 0)} largas (>20)"
            ).replace(",", ".")
        )

        # Actualizar botones de filtro con conteo
        for key, etq in CATEGORIAS:
            n = res.get("total_hallazgos", 0) if key == "todas" else conteos.get(key, 0)
            activo = key == self.filtro
            self.botones_filtro[key].configure(
                text=f"{etq} ({n})",
                bg=c["accent"] if activo else c["panel"],
                fg="#FFFFFF" if activo else c["fg"],
            )

        # Dibujar gráfico de barras de ritmo
        cv = self.canvas_ritmo
        cv.delete("all")
        w = max(300, cv.winfo_width() or 680)
        muestra = ritmo.get("muestra") or []
        if muestra:
            max_v = max(max(muestra), 1)
            n_b = len(muestra)
            bw = max(3, min(14, (w - 8) // max(1, n_b)))
            for idx, val in enumerate(muestra):
                x0 = 4 + idx * bw
                if x0 + bw > w - 4:
                    break
                bh = max(4, int((val / max_v) * 34))
                col = c["bar_corta"] if val <= 8 else (c["bar_media"] if val <= 20 else c["bar_larga"])
                cv.create_rectangle(x0, 40 - bh, x0 + max(2, bw - 2), 40, fill=col, outline="")
        else:
            cv.create_text(8, 22, anchor="w", text="Sin oraciones analizadas aún.", fill=c["muted"], font=("Segoe UI", 8))

        # Lista de hallazgos
        for w_child in self.inner.winfo_children():
            w_child.destroy()

        lista = self.datos.get("hallazgos") or []
        visibles = [h for h in lista if self.filtro == "todas" or h.get("categoria") == self.filtro]
        if not visibles:
            tk.Label(self.inner, text="Sin hallazgos en esta categoría.", bg=c["panel"], fg=c["muted"],
                     font=("Segoe UI", 10), pady=24).pack()
            return

        for h in visibles[:250]:
            cat = h.get("categoria", "eco")
            badge_col = CAT_COLOR.get(cat, c["accent"])
            fila = tk.Frame(self.inner, bg=c["panel"], highlightbackground=c["borde"],
                            highlightthickness=1, cursor="hand2")
            fila.pack(fill="x", padx=6, pady=3)
            badge = tk.Label(fila, text=CAT_ETIQUETA.get(cat, cat.upper()), bg=badge_col, fg="#111827",
                             font=("Segoe UI", 7, "bold"), padx=6, pady=2, width=10)
            badge.pack(side="left", padx=8, pady=6)
            txt = f"Párrafo {int(h.get('parrafo', 0)) + 1}: {h.get('mensaje', '')}"
            frag = str(h.get("fragmento", "") or "").strip()
            frag_corta = (frag[:20] + "…") if len(frag) > 20 else frag
            lbl_f = None
            if frag_corta:
                lbl_f = tk.Label(fila, text=frag_corta, bg=c["panel"], fg=c["muted"],
                                 font=("Consolas", 8), anchor="e", width=21)
                lbl_f.pack(side="right", padx=(6, 10))
            lbl = tk.Label(fila, text=txt, bg=c["panel"], fg=c["fg"], font=("Segoe UI", 9),
                           anchor="w", justify="left", wraplength=430)
            lbl.pack(side="left", fill="x", expand=True, padx=(0, 6), pady=4)
            widgets = (fila, badge, lbl, lbl_f) if lbl_f is not None else (fila, badge, lbl)
            for wg in widgets:
                wg.bind("<Button-1>", lambda _e, item=h: self._ir_a(item))
                wg.bind("<Enter>", lambda _e, f=fila, ws=widgets[1:]: (
                    f.configure(bg=c["hover"], highlightbackground=c["accent"]),
                    [w.configure(bg=c["hover"]) for w in ws if w is not badge],
                ))
                wg.bind("<Leave>", lambda _e, f=fila, ws=widgets[1:]: (
                    f.configure(bg=c["panel"], highlightbackground=c["borde"]),
                    [w.configure(bg=c["panel"]) for w in ws if w is not badge],
                ))

    def _ir_a(self, item):
        _enviar_cmd(self.ruta_cmd, {
            "accion": "ir_a_hallazgo",
            "parrafo": int(item.get("parrafo", 0)),
            "inicio": int(item.get("inicio", 0)),
            "fin": int(item.get("fin", 0)),
        })


class VisorDiffApp:
    """Visor rápido de Snapshots y Diff unificado."""

    def __init__(self, root, ruta_datos, oscuro=True):
        self.root = root
        with open(ruta_datos, encoding="utf-8") as f:
            self.datos = json.load(f)
        bg = "#15181D" if oscuro else "#F3F4F6"
        panel = "#1E2228" if oscuro else "#FFFFFF"
        borde = "#353C49" if oscuro else "#D0D7DE"
        fg = "#EEF1F6" if oscuro else "#1F2328"

        root.title(f"Aquarius — Diff de Snapshot ({self.datos.get('documento', '')})")
        root.configure(bg=bg)
        root.geometry("760x540")
        marco = tk.Frame(root, bg=bg, highlightbackground=borde, highlightthickness=1)
        marco.pack(fill="both", expand=True, padx=8, pady=8)

        info = (
            f"Comparando: {self.datos.get('etiqueta_a', 'Anterior')}  →  "
            f"{self.datos.get('etiqueta_b', 'Actual')}   |   "
            f"+{self.datos.get('agregadas', 0)} líneas · -{self.datos.get('eliminadas', 0)} líneas · "
            f"Δ {self.datos.get('delta_palabras', 0):+d} palabras"
        )
        tk.Label(marco, text=info, bg=panel, fg=fg, highlightbackground=borde, highlightthickness=1,
                 font=("Segoe UI", 9, "bold"), padx=10, pady=8, anchor="w").pack(fill="x", padx=6, pady=6)

        txt = tk.Text(marco, bg=panel, fg=fg, insertbackground=fg, relief="flat",
                      highlightbackground=borde, highlightthickness=1, font=("Consolas", 9), wrap="word")
        txt.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        txt.tag_configure("add", foreground="#34D399" if oscuro else "#047857")
        txt.tag_configure("del", foreground="#F87171" if oscuro else "#B91C1C")
        txt.tag_configure("hdr", foreground="#60A5FA" if oscuro else "#1D4ED8")

        unif = self.datos.get("unificado") or "(Sin diferencias respecto al último snapshot guardado)"
        for ln in unif.splitlines():
            tag = None
            if ln.startswith(("+++", "---", "@@")):
                tag = "hdr"
            elif ln.startswith("+"):
                tag = "add"
            elif ln.startswith("-"):
                tag = "del"
            txt.insert("end", ln + "\n", tag)
        txt.configure(state="disabled")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Auditor de Prosa y Visor Diff Aquarius")
    ap.add_argument("--modo", choices=("auditor", "diff"), default="auditor")
    ap.add_argument("--datos", required=True)
    ap.add_argument("--cmd", default="")
    ap.add_argument("--claro", action="store_true")
    a = ap.parse_args(argv)

    try:
        import ctypes
        ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

    root = tk.Tk()
    if a.modo == "diff":
        VisorDiffApp(root, a.datos, oscuro=not a.claro)
    else:
        AuditorProsaApp(root, a.datos, ruta_cmd=a.cmd or None, oscuro=not a.claro)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
