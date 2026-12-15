# -*- coding: utf-8 -*-
"""Pruebas unitarias offline (CI-ready, sin LibreOffice) de Aquarius Powerhouse v2.

Uso:
  python herramientas\\probar_powerhouse.py
Codigo de salida = numero de FAIL.
"""
import json
import os
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
MEJORAS = os.path.join(PROYECTO, "mejoras")
sys.path.insert(0, MEJORAS)

import contador_overlay as ov  # noqa: E402
import estudio_temas as et  # noqa: E402
import herramientas_prosa as hp  # noqa: E402
import motor_escritura as motor  # noqa: E402
import ui_guard  # noqa: E402

fallos = 0


def res(cond, tid, desc, detalle=""):
    global fallos
    if not cond:
        fallos += 1
    print("%-5s %-6s %s%s" % ("PASS" if cond else "FAIL", tid, desc, "" if cond else " -> " + str(detalle)), flush=True)


def main():
    # ---------------- PH01: Rescate desde respaldo XCU sin sobrescribir presets ----------------
    with tempfile.TemporaryDirectory(prefix="ph01-") as td:
        tmp_json = os.path.join(td, "theme.json")
        shutil.copy2(et.RUTA_THEME_DEFECTO, tmp_json)
        # Simular JSON sin rescued_schemes y con un preset propio del usuario
        d0 = et.cargar_temas_v2(tmp_json)
        d0["rescued_schemes"] = {}
        d0["custom_presets"] = {"mi_preset": {"label": "Mio", "scheme_name": "Mio", "palette": {"DocColor": "#112233"}}}
        et._escritura_atomica_json(tmp_json, d0)

        xcu_respaldo = r"D:\temp\aquarius-backup-20261214-014707\registrymodifications.xcu"
        if not os.path.exists(xcu_respaldo):
            # Fallback sintético para CI en la nube
            xcu_respaldo = os.path.join(td, "backup.xcu")
            with open(xcu_respaldo, "w", encoding="utf-8") as f:
                f.write(
                    '<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema">'
                    '<item oor:path="/org.openoffice.Office.UI/ColorScheme/ColorSchemes">'
                    '<node oor:name="AQUARIUS" oor:op="replace"><node oor:name="DocColor" oor:op="fuse"><prop oor:name="Color" oor:op="fuse"><value>857115</value></prop></node></node>'
                    '<node oor:name="Dark Castle" oor:op="replace"><node oor:name="DocColor" oor:op="fuse"><prop oor:name="Color" oor:op="fuse"><value>1315862</value></prop></node></node>'
                    '</item></oor:items>\n'
                )
        r1 = et.rescatar_esquemas_xcu(xcu_respaldo, tmp_json, guardar=True)
        r2 = et.rescatar_esquemas_xcu(xcu_respaldo, tmp_json, guardar=True)
        d1 = et.cargar_temas_v2(tmp_json)
        ok_ph01 = (
            "AQUARIUS" in r1["esquemas"] and "Dark Castle" in r1["esquemas"]
            and r2["importados"] == [] and "AQUARIUS" in r2["preservados"]
            and "mi_preset" in (d1.get("custom_presets") or {})
            and d1["custom_presets"]["mi_preset"]["palette"]["DocColor"] == "#112233"
        )
        res(ok_ph01, "PH01", "Rescate de respaldo XCU importa AQUARIUS/Dark Castle y preserva presets propios", (r1, r2))

    # ---------------- PH02: 6 paletas base v2 en aquarius_theme.json ----------------
    tema_v2 = et.cargar_temas_v2()
    paletas = tema_v2.get("palettes") or {}
    esperadas = ("word_claro", "word_gris_oscuro", "word_oscuro", "aquarius_abismo", "dark_castle", "papel_editorial")
    mal_ph02 = []
    for pid in esperadas:
        pobj = paletas.get(pid)
        if not pobj:
            mal_ph02.append("falta:" + pid)
            continue
        p = pobj.get("palette") or {}
        if p.get("AppBackground") == p.get("DocColor"):
            mal_ph02.append(pid + ":sin_separacion_hoja")
        if (pobj.get("visibles") or {}).get("Shadow") is not True:
            mal_ph02.append(pid + ":sin_sombra")
        if et.contraste_wcag(p["FontColor"], p["DocColor"]) < 4.5:
            mal_ph02.append(pid + ":contraste_doc")
        if et.contraste_wcag(p["WindowTextColor"], p["WindowColor"]) < 4.5:
            mal_ph02.append(pid + ":contraste_win")
        if pobj.get("symbol_style") not in ("colibre_svg", "colibre_dark_svg", "sifr_dark_svg"):
            mal_ph02.append(pid + ":iconos=" + str(pobj.get("symbol_style")))
    res(not mal_ph02, "PH02", "6 paletas base v2 con separación hoja/escritorio, sombra, iconos y WCAG >= 4.5:1", mal_ph02)

    # ---------------- PH03: Presets personalizados y geometría de página ----------------
    with tempfile.TemporaryDirectory(prefix="ph03-") as td:
        tmp_json = os.path.join(td, "theme.json")
        shutil.copy2(et.RUTA_THEME_DEFECTO, tmp_json)
        custom = et.construir_paleta_completa("#1A1D24", "#FAF8F2", "#222222", "#CBD5E1", "#0F766E", oscuro=True, label="Nocturno Papel")
        pid = et.guardar_preset_personalizado("nocturno_papel", custom, tmp_json)
        resuelto = et.resolver_tema(pid, tmp_json)
        borrado = et.eliminar_preset_personalizado(pid, tmp_json)
        pg_presets = tema_v2.get("page_presets") or {}
        ok_ph03 = (
            resuelto.get("label") == "Nocturno Papel"
            and len(resuelto.get("palette") or {}) == 71
            and borrado is True
            and "manuscrito_editorial" in pg_presets and "word_a4" in pg_presets
        )
        res(ok_ph03, "PH03", "Presets personalizados CRUD + presets de geometría de página", (pid, len(resuelto.get("palette") or {}), borrado))

    # ---------------- PH04: ui_guard v2 espacios no destructivos ----------------
    with tempfile.TemporaryDirectory(prefix="ph04-") as td:
        user = os.path.join(td, "user")
        os.makedirs(user, exist_ok=True)
        man = ui_guard.cargar_manifest()
        # Crear XCU mínimo con un esquema ajeno "MiEsquemaUsuario" y menubar válido
        xcu = os.path.join(user, "registrymodifications.xcu")
        with open(xcu, "w", encoding="utf-8") as f:
            f.write(
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema">'
                '<item oor:path="/org.openoffice.Office.UI/ColorScheme/ColorSchemes">'
                '<node oor:name="MiEsquemaUsuario" oor:op="replace"><node oor:name="DocColor" oor:op="fuse"><prop oor:name="Color" oor:op="fuse"><value>16777215</value></prop></node></node>'
                '</item>'
                '<item oor:path="/org.openoffice.Office.Views/Windows/org.openoffice.Office.Views:WindowType[\'swriter/10336\']/UserData">'
                '<prop oor:name="Data" oor:op="fuse"><value>V2,V,0,0,0,0</value></prop></item>'
                '</oor:items>\n'
            )
        mb = os.path.join(user, man["menubar_rel"].replace("/", os.sep))
        os.makedirs(os.path.dirname(mb), exist_ok=True)
        # Construir menubar sintético completo
        import probar_lanzador as pl  # reutilizar generador de menubar válido
        with open(mb, "w", encoding="utf-8") as f:
            f.write(pl._generar_menubar_sintetico_xml(man))

        orig_usa, orig_resp = ui_guard.soffice_usa_perfil, ui_guard.dir_respaldos
        ui_guard.soffice_usa_perfil = lambda _u: (False, [])
        ui_guard.dir_respaldos = lambda _u: os.path.join(td, "bk")
        try:
            # 1) Modo aquarius -> crea standardbar podada
            _f1, c1 = ui_guard.cambiar_espacio(user, espacio="aquarius", tema="aquarius_abismo", reglas=False)
            std_path = os.path.join(user, man["standardbar_rel"].replace("/", os.sep))
            aq_podada = os.path.exists(std_path) and ui_guard.es_standardbar_podada(std_path, man)

            # 2) Cambiar a word (default) -> retira standardbar podada, activa Tabbed, preserva MiEsquemaUsuario
            _f2, c2 = ui_guard.cambiar_espacio(user, espacio="word", tema="word_gris_oscuro", reglas=True)
            _fv, d_word = ui_guard.verificar(user)
            xcu_txt = open(xcu, encoding="utf-8").read()
            word_ok = (c1 == 0 and c2 == 0 and d_word == 0 and aq_podada
                       and not os.path.exists(std_path)
                       and "notebookbar.ui" in xcu_txt
                       and "MiEsquemaUsuario" in xcu_txt)

            # 3) Si el usuario crea SU propio standardbar.xml en modo word, NO se borra
            with open(std_path, "w", encoding="utf-8") as f:
                f.write('<?xml version="1.0" encoding="UTF-8"?>\n<toolbar:toolbar xmlns:toolbar="http://openoffice.org/2001/toolbar" xmlns:xlink="http://www.w3.org/1999/xlink"><toolbar:toolbaritem xlink:href=".uno:Save"/></toolbar:toolbar>\n')
            _fv_custom, d_custom = ui_guard.verificar(user)
            _f3, c3 = ui_guard.cambiar_espacio(user, espacio="word_compacto", tema="word_claro")
            user_bar_intacta = d_custom == 0 and c3 == 0 and os.path.exists(std_path)
            res(word_ok and user_bar_intacta, "PH04",
                "ui_guard v2 alterna espacios sin destruir barras/esquemas del usuario",
                (c1, c2, d_word, aq_podada, user_bar_intacta))
        finally:
            ui_guard.soffice_usa_perfil, ui_guard.dir_respaldos = orig_usa, orig_resp

    # ---------------- PH05: Auditor de Prosa ----------------
    texto_largo = " ".join(["palabra"] * 125)
    parrafos = [
        "El viejo faro iluminaba la costa oscura. Pocos pasos más allá, otro faro parpadeaba lentamente.",
        "En aquel momento, su mente analizaba el documento, pero básicamente dijo «hola sin cerrar.",
        texto_largo,
    ]
    aud = hp.auditar_prosa_detallada(parrafos, ventana_eco=35, umbral_parrafo=120)
    cats = aud["resumen"]["conteos"]
    # Verificar que "momento", "mente", "documento" NO cuenten como adverbios -mente (solo "lentamente")
    mentes = [h["fragmento"].lower() for h in aud["hallazgos"] if h["categoria"] == "adverbio_mente"]
    ok_ph05 = (
        cats["eco"] >= 1
        and mentes == ["lentamente"]
        and cats["muletilla"] >= 1
        and cats["parrafo_largo"] == 1
        and cats["comillas"] >= 1
        and aud["resumen"]["ritmo_oraciones"]["oraciones"] if "oraciones" in aud["resumen"]["ritmo_oraciones"] else aud["resumen"]["oraciones"] >= 3
    )
    res(ok_ph05, "PH05", "Auditor de Prosa: ecos, -mente sin falsos positivos, muletillas, párrafos >120 y comillas",
        (cats, mentes))

    # ---------------- PH06: Pulidor de diálogos en 3 estilos + UndoContext perezoso ----------------
    p_orig = '- !Hola! "mundo"   de 12" y `x = "a"`...—dijo él—.'
    r_raya, _ = hp.normalizar_dialogos_estilo(p_orig, "raya")
    r_ang, _ = hp.normalizar_dialogos_estilo('Ella dijo "hola" y “adios”...  `code="1"`', "angulares")
    r_ing, _ = hp.normalizar_dialogos_estilo('Ella dijo «hola» y "adios"...  12"', "inglesas")
    ok_estilos = (
        r_raya.startswith("—¡Hola!") and "«mundo»" in r_raya and '12"' in r_raya and '`x = "a"`' in r_raya and "…" in r_raya
        and "«hola»" in r_ang and "«adios»" in r_ang and '`code="1"`' in r_ang
        and "“hola”" in r_ing and "“adios”" in r_ing and '12"' in r_ing
    )

    # Lazy UndoContext en pulir_dialogos_doc
    class _UM:
        def __init__(self): self.enter = self.leave = 0
        def enterUndoContext(self, _t): self.enter += 1
        def leaveUndoContext(self): self.leave += 1

    class _P:
        def __init__(self, s): self._s = s; self.ParaStyleName = "Text body"; self.CharFontName = "Georgia"
        def createEnumeration(self): return _Enum([])
        def getString(self): return self._s
        def setString(self, v): self._s = v
        def getText(self): return self
        def getStart(self): return 0

    class _Enum:
        def __init__(self, xs): self.xs = xs; self.i = 0
        def hasMoreElements(self): return self.i < len(self.xs)
        def nextElement(self): self.i += 1; return self.xs[self.i - 1]

    class _D:
        def __init__(self, s):
            self._p = _P(s)
            self._um = _UM()
            self.Text = type("_T", (), {"createEnumeration": lambda _s: _Enum([self._p])})()
        def getUndoManager(self): return self._um
        def getTextTables(self): return type("_TT", (), {"getCount": lambda _s: 0})()
        def getFootnotes(self): return type("_FN", (), {"getCount": lambda _s: 0})()

    d_limpio = _D("Todo limpio.")
    motor.pulir_dialogos_doc(d_limpio, "angulares")
    d_sucio = _D('Dijo "hola"...')
    motor.pulir_dialogos_doc(d_sucio, "angulares")
    ok_undo = (d_limpio._um.enter == 0 and d_sucio._um.enter == 1 and d_sucio._um.leave == 1 and d_sucio._p._s == "Dijo «hola»…")
    res(ok_estilos and ok_undo, "PH06", "Pulidor de diálogos (raya/angulares/inglesas) + UndoContext perezoso",
        (ok_estilos, ok_undo, r_raya, r_ang, r_ing))

    # ---------------- PH07: Exportador limpio AO3 HTML y Markdown ----------------
    bloques = [
        {"tipo": "h1", "runs": [{"texto": "Capítulo 1"}]},
        {"tipo": "p", "runs": [{"texto": "Texto con "}, {"texto": "cursiva", "italic": True}, {"texto": " y "}, {"texto": "negrita", "bold": True}, {"texto": " <script>"}]},
        {"tipo": "hr", "runs": []},
        {"tipo": "quote", "runs": [{"texto": "Cita limpia"}]},
    ]
    ao3 = hp.bloques_a_html_ao3(bloques)
    md = hp.bloques_a_markdown_limpio(bloques)
    ok_ph07 = (
        "<h2>Capítulo 1</h2>" in ao3 and "<p>Texto con <em>cursiva</em> y <strong>negrita</strong> &lt;script&gt;</p>" in ao3
        and "<hr />" in ao3 and "<blockquote><p>Cita limpia</p></blockquote>" in ao3
        and "style=" not in ao3 and "<font" not in ao3 and "<span" not in ao3
        and "# Capítulo 1" in md and "*cursiva*" in md and "**negrita**" in md and "---" in md and "> Cita limpia" in md
    )
    res(ok_ph07, "PH07", "Exportador limpio HTML AO3 y Markdown sin estilos basura", (ao3, md))

    # ---------------- PH08: Snapshots locales + diff ----------------
    with tempfile.TemporaryDirectory(prefix="ph08-") as td:
        s1 = hp.guardar_snapshot(td, "Novela.odt", "Uno\nDos", nota="Borrador 1")
        s2 = hp.guardar_snapshot(td, "Novela.odt", "Uno\nDos\nTres cuatro", nota="Borrador 2")
        lista = hp.listar_snapshots(td, "Novela.odt")
        d_prev = hp.leer_snapshot(s1["ruta"])
        df = hp.diff_snapshot(d_prev["texto"], "Uno\nDos\nTres cuatro")
        ok_ph08 = (len(lista) == 2 and df["agregadas"] == 1 and df["delta_palabras"] == 2 and "+Tres cuatro" in df["unificado"])
        res(ok_ph08, "PH08", "Snapshots locales por documento y diff unificado", (len(lista), df))

    # ---------------- PH09: Telemetría local JSONL ----------------
    with tempfile.TemporaryDirectory(prefix="ph09-") as td:
        jsonl = os.path.join(td, "sesiones-escritura.jsonl")
        hp.registrar_sesion_escritura(jsonl, "Ensayo.odt", 320, 600, tipo="sesion", meta_palabras=500, fecha="2026-12-14")
        hp.registrar_sesion_escritura(jsonl, "Ensayo.odt", 180, 300, tipo="sprint", meta_palabras=500, fecha="2026-12-14")
        hp.registrar_sesion_escritura(jsonl, "Ensayo.odt", 900, 900, tipo="sesion", meta_palabras=500, fecha="2026-12-13")
        hoy = hp.resumen_sesiones_hoy(jsonl, fecha="2026-12-14")
        res(hoy["palabras_hoy"] == 500 and hoy["sesiones_hoy"] == 2, "PH09",
            "Telemetría local JSONL suma sesiones del día actual", hoy)

    # ---------------- PH10: Paleta fuzzy + formato cápsula HUD ----------------
    r_fuz1 = ov.filtrar_comandos_fuzzy("dialogos angulares")
    r_fuz2 = ov.filtrar_comandos_fuzzy("ao3")
    r_fuz3 = ov.filtrar_comandos_fuzzy("auditor")
    cap = ov.formatear_capsula_hud({"palabras_hoy": 320}, "palabras", "1.240 palabras")
    ok_ph10 = (
        bool(r_fuz1) and r_fuz1[0]["id"] == "pulir_angulares"
        and any(x["id"] == "exp_ao3_clip" for x in r_fuz2)
        and bool(r_fuz3) and r_fuz3[0]["id"] == "auditor"
        and cap == "1.240 palabras · +320 hoy"
    )
    res(ok_ph10, "PH10", "Paleta de comandos fuzzy y cápsula HUD (+hoy)", (r_fuz1[:1], cap))

    # ---------------- PH11: TTS degradación limpia ----------------
    tts = hp.ControladorTTS()
    r_vacio = tts.iniciar("")
    r_sim = tts.iniciar("Prueba de voz en español.", simular=True)
    r_det = tts.detener()
    ok_ph11 = (r_vacio["ok"] is False and r_sim["ok"] is True and r_sim["simulado"] is True and tts.esta_activo() is False and r_det["activo"] is False)
    res(ok_ph11, "PH11", "ControladorTTS degradación limpia y detener() idempotente", (r_vacio, r_sim, r_det))

    # ---------------- PH12: Auditoría WCAG AA de tokens secundarios en word_gris_oscuro ----------------
    wgo = (tema_v2.get("palettes") or {}).get("word_gris_oscuro", {}).get("palette", {})
    pares_wgo = [
        ("FontColor", "DocColor", 4.5), ("Links", "DocColor", 4.5), ("LinksVisited", "DocColor", 4.5),
        ("Spell", "DocColor", 4.5), ("Grammar", "DocColor", 4.5),
        ("DocBoundaries", "DocColor", 3.0), ("TableBoundaries", "DocColor", 3.0),
        ("WriterSectionBoundaries", "DocColor", 3.0), ("WriterPageBreaks", "DocColor", 3.0),
        ("WriterNonPrintChars", "DocColor", 3.0), ("WriterTextGrid", "DocColor", 3.0),
        ("FontColor", "WriterFieldShadings", 4.5), ("FontColor", "CalcNotesBackground", 4.5),
        ("WindowTextColor", "WindowColor", 4.5), ("ButtonTextColor", "ButtonColor", 4.5),
        ("ActiveTextColor", "ActiveColor", 4.5), ("SeparatorColor", "WindowColor", 3.0),
        ("ActiveBorderColor", "WindowColor", 3.0), ("MenuBorderColor", "MenuColor", 3.0),
        ("InactiveBorderColor", "WindowColor", 3.0),
    ] + [("Author%d" % i, "DocColor", 4.5) for i in range(1, 10)]
    bajos_wgo = []
    for fg, bg, mn in pares_wgo:
        r_c = et.contraste_wcag(wgo[fg], wgo[bg])
        if r_c < mn:
            bajos_wgo.append("%s/%s=%.2f<%.1f" % (fg, bg, r_c, mn))
    res(not bajos_wgo, "PH12",
        "WCAG AA en word_gris_oscuro (comentarios/autores, tablas, bordes, ortografía, gramática, selección)",
        bajos_wgo)

    # ---------------- PH13: Motor editorial incremental sobre manuscrito 42.000+ palabras ----------------
    import time as _time13
    manuscrito, total_pal_ms = hp.generar_manuscrito_sintetico(42000)
    inc = hp.AnalizadorIncrementalProsa(ventana_eco=35, radio_ventana=2, debounce_ms=150.0)
    idx_mid = len(manuscrito) // 2
    t0 = _time13.perf_counter()
    r_inc1 = inc.analizar_parrafo_activo(manuscrito, idx_mid, ahora_ts=100.0, forzar=True)
    ms_1 = (_time13.perf_counter() - t0) * 1000.0
    # Segunda llamada dentro del debounce -> debe devolver cache instantaneamente
    r_deb = inc.analizar_parrafo_activo(manuscrito, idx_mid, ahora_ts=100.05, forzar=False)
    # Edicion en vivo de un solo parrafo dentro de 42.000+ palabras (vecinos salen de cache por hash)
    manuscrito[idx_mid] = "El faro iluminaba la costa oscura; otro faro brillaba lentamente, básicamente sin pausa."
    t1 = _time13.perf_counter()
    r_inc2 = inc.analizar_parrafo_activo(manuscrito, idx_mid, ahora_ts=101.0, forzar=False)
    ms_2 = (_time13.perf_counter() - t1) * 1000.0
    cats2 = {h["categoria"] for h in r_inc2["hallazgos"]}
    ok_ph13 = (
        total_pal_ms >= 40000
        and ms_1 < 25.0 and ms_2 < 25.0
        and r_deb.get("debounced") is True
        and inc.cache_hits >= 4
        and {"eco", "adverbio_mente", "muletilla"}.issubset(cats2)
    )
    res(ok_ph13, "PH13",
        "Motor editorial incremental (42.000+ pal.): caché por hash, debounce y edición O(1) < 25 ms",
        "pal=%d ms1=%.2f ms2=%.2f hits=%d cats=%s" % (total_pal_ms, ms_1, ms_2, inc.cache_hits, sorted(cats2)))

    print("Resumen powerhouse: %d FAIL" % fallos)
    return fallos


if __name__ == "__main__":
    raise SystemExit(main())
