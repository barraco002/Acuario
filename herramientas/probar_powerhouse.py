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
import gdocs_sync as gd  # noqa: E402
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

    # ---------------- PH14: Google Docs OAuth2 PKCE + Drive v3 sync state machine (mock HTTP) ----------------
    with tempfile.TemporaryDirectory() as tmp14:
        cfg_json14 = json.dumps({
            "installed": {
                "client_id": "123-abc.apps.googleusercontent.com",
                "client_secret": "sec_123",
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        })
        parsed14 = gd.parsear_credenciales_google(cfg_json14)
        gd.guardar_client_config(cfg_json14, base_dir=tmp14)
        ver14, chal14 = gd.generar_pkce()
        url_auth14 = gd.construir_url_autorizacion(parsed14["client_id"], "http://127.0.0.1:9999/callback", "st1", chal14)

        estado_remoto14 = {"mtime": "2026-12-16T10:00:00Z", "docx": b"DOCX_REMOTE_V1"}

        def _mock_http14(method, url, headers=None, body=None, timeout=25):
            if "oauth2.googleapis.com/token" in url:
                bstr = (body or b"").decode("utf-8", "replace")
                if "grant_type=authorization_code" in bstr:
                    return (200, {}, json.dumps({
                        "access_token": "tok_a1", "refresh_token": "ref_1", "expires_in": 3600
                    }).encode("utf-8"))
                return (200, {}, json.dumps({
                    "access_token": "tok_a2", "expires_in": 3600
                }).encode("utf-8"))
            if "googleapis.com/upload/drive/v3/files" in url and method == "POST":
                return (200, {}, json.dumps({
                    "id": "gdoc_1", "name": "Capitulo 1",
                    "modifiedTime": estado_remoto14["mtime"],
                    "webViewLink": "https://docs.google.com/document/d/gdoc_1/edit",
                }).encode("utf-8"))
            if "googleapis.com/upload/drive/v3/files/gdoc_1" in url and method == "PATCH":
                estado_remoto14["mtime"] = "2026-12-16T10:05:00Z"
                return (200, {}, json.dumps({
                    "id": "gdoc_1", "name": "Capitulo 1",
                    "modifiedTime": estado_remoto14["mtime"],
                    "webViewLink": "https://docs.google.com/document/d/gdoc_1/edit",
                }).encode("utf-8"))
            if "/files/gdoc_1/export" in url:
                return (200, {}, estado_remoto14["docx"])
            if "/files/gdoc_1" in url and method == "GET":
                return (200, {}, json.dumps({
                    "id": "gdoc_1", "name": "Capitulo 1",
                    "modifiedTime": estado_remoto14["mtime"],
                    "webViewLink": "https://docs.google.com/document/d/gdoc_1/edit",
                    "trashed": False,
                }).encode("utf-8"))
            return (404, {}, b'{"error":{"message":"not found"}}')

        tok14 = gd.intercambiar_codigo_oauth("code1", ver14, "http://127.0.0.1:9999/callback", parsed14, _http_fn=_mock_http14)
        tok14["expires_at"] = 0  # forzar refresh
        tok14["email"] = "joseph@example.com"
        gd.guardar_token(tok14, base_dir=tmp14)
        tok_ref14 = gd.asegurar_token_valido(base_dir=tmp14, _http_fn=_mock_http14)

        doc_local14 = os.path.join(tmp14, "Capitulo 1.odt")
        with open(doc_local14, "wb") as fl14:
            fl14.write(b"ODT_V1")
        cre14 = gd.crear_google_doc_desde_docx("Capitulo 1", b"DOCX_V1", base_dir=tmp14, _http_fn=_mock_http14)
        gd.guardar_vinculo(doc_local14, {
            "local_path": doc_local14,
            "doc_id": cre14["id"],
            "doc_title": cre14["name"],
            "doc_url": cre14["webViewLink"],
            "auto_sync": True,
            "last_remote_mtime": cre14["modifiedTime"],
            "last_local_sha256": "sha_v1",
            "last_status": "sincronizado",
        }, base_dir=tmp14)

        r_eq14 = gd.sincronizar_documento_datos(doc_local14, "Capitulo 1", b"DOCX_V1", local_content_sha256="sha_v1", base_dir=tmp14, _http_fn=_mock_http14)
        r_push14 = gd.sincronizar_documento_datos(doc_local14, "Capitulo 1", b"DOCX_V2", local_content_sha256="sha_v2", base_dir=tmp14, _http_fn=_mock_http14)
        estado_remoto14["mtime"] = "2026-12-16T10:10:00Z"
        r_pull14 = gd.sincronizar_documento_datos(doc_local14, "Capitulo 1", b"DOCX_V2", local_content_sha256="sha_v2", base_dir=tmp14, _http_fn=_mock_http14)
        r_conf14 = gd.sincronizar_documento_datos(doc_local14, "Capitulo 1", b"DOCX_V3", local_content_sha256="sha_v3", base_dir=tmp14, _http_fn=_mock_http14)
        bk14 = gd.respaldar_archivo_local(doc_local14, base_dir=tmp14)
        hud14 = gd.resumen_estado_para_hud(doc_local14, base_dir=tmp14)

        ok_ph14 = (
            "code_challenge_method=S256" in url_auth14
            and ver14 and chal14 and ver14 != chal14
            and tok_ref14["access_token"] == "tok_a2"
            and r_eq14["estado"] == "sin_cambios"
            and r_push14["estado"] == "sincronizado"
            and r_pull14["estado"] == "pull" and r_pull14["remote_bytes"] == b"DOCX_REMOTE_V1"
            and r_conf14["estado"] == "conflicto"
            and os.path.isfile(bk14)
            and hud14["conectado"] and hud14["vinculado"] and hud14["estado"] == "conflicto"
        )
        res(ok_ph14, "PH14",
            "Google Docs Sync: PKCE OAuth2 + refresh + crear + in_sync/push/pull/conflicto + respaldo",
            "eq=%s push=%s pull=%s conf=%s hud=%s" % (
                r_eq14.get("estado"), r_push14.get("estado"), r_pull14.get("estado"),
                r_conf14.get("estado"), hud14.get("estado")))

    # ---------------- PH15: Chips visuales del HUD (Sprint por tiempo/palabras + pausa + Google Docs) ----------------
    sp_t, rat_t, pau_t = ov.formatear_chip_sprint({
        "inicio_ts": 1000.0, "ganadas": 120, "meta_min": 25, "meta_palabras": 0,
        "pausado": False, "pausado_acum": 0.0,
    }, ahora=1300.0)
    sp_p, rat_p, pau_p = ov.formatear_chip_sprint({
        "inicio_ts": 1000.0, "ganadas": 400, "meta_min": 0, "meta_palabras": 1000,
        "pausado": True, "pausado_acum": 0.0, "pausa_desde_ts": 1240.0,
    }, ahora=1500.0)
    gd_ok = ov.formatear_chip_gdocs({"conectado": True, "vinculado": True, "estado": "sincronizado"})
    gd_cf = ov.formatear_chip_gdocs({"conectado": True, "vinculado": True, "estado": "conflicto"})
    gd_sy = ov.formatear_chip_gdocs({"conectado": True, "vinculado": True, "estado": "sincronizando"})
    ok_ph15 = (
        ov.formatear_tiempo_sprint(125) == "02:05"
        and "20:00" in sp_t and "+120 pal." in sp_t and "24 ppm" in sp_t
        and abs(rat_t - 0.2) < 1e-6 and not pau_t
        and sp_p.startswith("⏸") and "+400/1000 pal." in sp_p and "100 ppm" in sp_p
        and abs(rat_p - 0.4) < 1e-6 and pau_p
        and gd_ok == ("☁ ✓", "ok") and gd_cf == ("☁ !", "warn") and gd_sy == ("☁ ↻", "ok")
    )
    res(ok_ph15, "PH15",
        "HUD Sprint (cuenta regresiva, meta palabras, pausa, ppm) + chips estado Google Docs",
        "t=%r p=%r gd=%r/%r/%r" % (sp_t, sp_p, gd_ok, gd_cf, gd_sy))

    # ---------------- PH16: Migracion untitled->disco, autodeteccion OAuth, tiempo lectura, sprint custom y ui_guard events ----------------
    with tempfile.TemporaryDirectory() as tmp16:
        dl16 = os.path.join(tmp16, "Downloads")
        os.makedirs(dl16, exist_ok=True)
        cred_dl16 = os.path.join(dl16, "client_secret_999.apps.googleusercontent.com.json")
        with open(cred_dl16, "w", encoding="utf-8") as fc16:
            json.dump({"installed": {"client_id": "999.apps.googleusercontent.com"}}, fc16)
        hallado16 = gd.buscar_credenciales_en_descargas([dl16])

        gd.guardar_vinculo("untitled:Sin título 1", {
            "local_path": "", "doc_id": "doc_mig_1", "doc_title": "Borrador", "auto_sync": True,
        }, base_dir=tmp16)
        ruta_fin16 = os.path.join(tmp16, "Capitulo Final.odt")
        mig16 = gd.migrar_vinculo("untitled:Sin título 1", ruta_fin16, base_dir=tmp16)
        v_old16 = gd.obtener_vinculo("untitled:Sin título 1", base_dir=tmp16)
        v_new16 = gd.obtener_vinculo(ruta_fin16, base_dir=tmp16)

        p_min16 = ov.parsear_entrada_sprint("30")
        p_pal16 = ov.parsear_entrada_sprint("1200w")
        p_err16 = ov.parsear_entrada_sprint("abc")
        tl_0 = ov.formatear_tiempo_lectura(0)
        tl_c = ov.formatear_tiempo_lectura(80)
        tl_m = ov.formatear_tiempo_lectura(620)

        man16 = ui_guard.construir_manifiesto_efectivo(ui_guard.cargar_manifest(), ui_guard.estado_workspace_defecto())
        root16 = ET.fromstring(
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<oor:items xmlns:oor="http://openoffice.org/2001/registry"/>'
        )
        drifts_pre16 = [k for (k, a, e) in ui_guard._valor_efectivo(root16, man16) if k.startswith("ApplicationEvent") and a != e]
        ui_guard._aplicar_xcu(root16, man16)
        drifts_post16 = [k for (k, a, e) in ui_guard._valor_efectivo(root16, man16) if k.startswith("ApplicationEvent") and a != e]

        ok_ph16 = (
            hallado16 == cred_dl16
            and mig16 is not None and v_old16 is None
            and v_new16 is not None and v_new16["doc_id"] == "doc_mig_1" and v_new16["local_path"] == ruta_fin16
            and p_min16 == (30, 0, None) and p_pal16 == (0, 1200, None) and p_err16[2] is not None
            and tl_0 == "0 min" and tl_c == "< 1 min" and tl_m == "~3 min"
            and len(drifts_pre16) == 4 and len(drifts_post16) == 0
        )
        res(ok_ph16, "PH16",
            "Migracion vinculo Sin titulo->ODT, auto-deteccion OAuth en Descargas, parser Sprint/lectura y ui_guard ApplicationEvents",
            "dl=%s mig=%s sp=%s/%s tl=%s ev=%d->%d" % (
                bool(hallado16), bool(v_new16), p_min16[:2], p_pal16[:2], tl_m, len(drifts_pre16), len(drifts_post16)))

    # ---------------- PH17: progreso del dia (+N hoy) exacto, persistente y sin negativos ----------------
    with tempfile.TemporaryDirectory(prefix="ph17-") as td17:
        f17 = getattr(hp, "actualizar_progreso_hoy", None)
        try:
            e0, p0 = f17(None, 500, "2026-12-16", rebasar=True)
            e1, p1 = f17(e0, 620, "2026-12-16")
            e2, p2 = f17(e1, 590, "2026-12-16")
            e3, p3 = f17(e2, 10, "2026-12-16")
            e4, p4 = f17(e3, 2000, "2026-12-16", rebasar=True)
            e5, p5 = f17(e4, 2005, "2026-12-16")
            e6, p6 = f17(e5, 2005, "2026-12-17", palabras_hist=0)
            e7, p7 = f17(None, 1000, "2026-12-17", palabras_hist=300)
            ok_ph17 = (
                (p0, p1, p2, p3, p4, p5) == (0, 120, 90, 0, 0, 5)
                and p6 == 0 and e6["fecha"] == "2026-12-17"
                and p7 == 300 and e7["ultimo_total"] == 1000
            )
        except Exception as e17:
            ok_ph17 = False
            e6 = repr(e17)[:160]
            p7 = None
        res(ok_ph17, "PH17",
            "Progreso del dia: abrir no suma, delta neto, sin negativos, persiste al reabrir y se reinicia al cambiar la fecha",
            "e6=%r p7=%r" % (e6, p7))

    # ---------------- PH18: la primera edicion de un dia nuevo conserva el delta vivo ----------------
    f18 = getattr(hp, "actualizar_progreso_hoy", None)
    try:
        ayer18 = {"fecha": "2026-12-16", "palabras": 64, "ultimo_total": 1000}
        e18a, p18a = f18(ayer18, 1005, "2026-12-17", rebasar=False, palabras_hist=0)
        e18b, p18b = f18(ayer18, 2000, "2026-12-17", rebasar=False, palabras_hist=0)
        e18c, p18c = f18(ayer18, 1000, "2026-12-17", rebasar=True, palabras_hist=12)
        hoy18 = {"fecha": "2026-12-17", "palabras": 35, "ultimo_total": 1000}
        e18d, p18d = f18(hoy18, 1100, "2026-12-17", rebasar=True, palabras_hist=0)
        e18e, p18e = f18(None, 1000, "2026-12-17", rebasar=True, palabras_hist=25)
        ok_ph18 = (
            (p18a, p18b, p18c, p18d, p18e) == (5, 1000, 12, 35, 25)
            and e18a["ultimo_total"] == 1005
            and e18b["palabras"] == 1000
            and e18c["ultimo_total"] == 1000
        )
    except Exception as e18:
        ok_ph18 = False
        e18a = repr(e18)[:160]
        p18a = None
    res(ok_ph18, "PH18",
        "Cambio de fecha en listener vivo suma la primera edicion/paste, pero listener nuevo solo baselinea texto previo",
        "delta=%r paste=%r fresh_hist=%r same_day_restart=%r missing_state_hist=%r" % (
            p18a, p18b if "p18b" in locals() else None,
            p18c if "p18c" in locals() else None,
            p18d if "p18d" in locals() else None,
            p18e if "p18e" in locals() else None))

    # ---------------- PH19: IDs rescatados round-trip + agrupación/filtro del catálogo ----------------
    try:
        temas19 = et.listar_temas()
        mal19 = []
        for item19 in temas19:
            resuelto19 = et.resolver_tema(item19["id"])
            pal19 = resuelto19.get("palette") or {}
            if resuelto19.get("scheme_name") != item19["scheme_name"]:
                mal19.append((item19["id"], "scheme", resuelto19.get("scheme_name"), item19["scheme_name"]))
            if pal19.get("DocColor") != item19["swatch_doc"]:
                mal19.append((item19["id"], "doc", pal19.get("DocColor"), item19["swatch_doc"]))
            if item19["origen"] == "rescued" and resuelto19.get("_origen") != "rescued":
                mal19.append((item19["id"], "origin", resuelto19.get("_origen")))
        agrupado19 = et.agrupar_filtrar_temas(temas19, "dark")
        ids_agrupados19 = [x["id"] for xs in agrupado19.values() for x in xs]
        grupos19_ok = (
            [x["id"] for x in agrupado19.get("Incluidos", [])] == ["dark_castle"]
            and agrupado19.get("Mis presets") == []
            and [x["id"] for x in agrupado19.get("Rescatados", [])] == ["rescatado:Dark Castle"]
            and "rescatado:AQUARIUS" not in ids_agrupados19
        )
        ok_ph19 = not mal19 and grupos19_ok
    except Exception as e19:
        ok_ph19 = False
        mal19 = repr(e19)[:180]
    res(ok_ph19, "PH19",
        "Catálogo de temas: todo ID listado (incluido rescatado:<nombre>) resuelve a su esquema real y se agrupa/filtra sin acentos",
        mal19)

    # ---------------- PH20: apariencia/iconos efectivos independientes del tema ----------------
    try:
        tema_claro20 = et.resolver_tema("word_claro")
        estado20 = ui_guard.estado_workspace_defecto()
        estado20["theme"] = "word_claro"
        estado20["application_appearance_override"] = 2
        estado20["symbol_style_override"] = "sifr_dark_svg"
        man20 = ui_guard.construir_manifiesto_efectivo(ui_guard.cargar_manifest(), estado20)
        hojas20 = {(x["path"], x["name"]): x["value"] for x in man20.get("xcu_leaf") or []}
        hijos20 = {x["node"]: x["value"] for x in (man20.get("xcu_scheme") or {}).get("hijos") or []}
        doc_claro20 = str(int(str(tema_claro20["palette"]["DocColor"]).lstrip("#"), 16))
        ap20 = et.apariencia_efectiva(estado20, tema_claro20)
        ic20 = et.icono_efectivo(estado20, tema_claro20)
        estado20b = dict(estado20, application_appearance_override=None, symbol_style_override=None)
        man20b = ui_guard.construir_manifiesto_efectivo(ui_guard.cargar_manifest(), estado20b)
        hojas20b = {(x["path"], x["name"]): x["value"] for x in man20b.get("xcu_leaf") or []}
        ok_ph20 = (
            ap20 == 2 and ic20 == "sifr_dark_svg"
            and hojas20.get(("/org.openoffice.Office.Common/Appearance", "ApplicationAppearance")) == "2"
            and hojas20.get(("/org.openoffice.Office.Common/Misc", "SymbolStyle")) == "sifr_dark_svg"
            and hojas20.get(("/org.openoffice.Office.UI/ColorScheme", "CurrentColorScheme")) == "Aquarius Word Claro"
            and hijos20.get("DocColor") == doc_claro20
            and et.apariencia_efectiva(estado20b, tema_claro20) == 1
            and et.icono_efectivo(estado20b, tema_claro20) == "colibre_svg"
            and hojas20b.get(("/org.openoffice.Office.Common/Appearance", "ApplicationAppearance")) == "1"
            and hojas20b.get(("/org.openoffice.Office.Common/Misc", "SymbolStyle")) == "colibre_svg"
        )
        det20 = (ap20, ic20, hojas20.get(("/org.openoffice.Office.Common/Appearance", "ApplicationAppearance")),
                 hojas20.get(("/org.openoffice.Office.Common/Misc", "SymbolStyle")), hijos20.get("DocColor"), doc_claro20)
    except Exception as e20:
        ok_ph20 = False
        det20 = repr(e20)[:180]
    res(ok_ph20, "PH20",
        "Overrides de apariencia/iconos: se aplican sin tocar DocColor del tema; sin override vuelve la recomendación del tema",
        det20)

    # ---------------- PH21: Google Docs operaciones únicas + respuesta final correlacionada ----------------
    try:
        tr21 = gd.RastreadorOperaciones()
        op21 = tr21.iniciar("sincronizar")
        duplicada21 = tr21.iniciar("crear")
        ack21 = {"op_id": op21, "accion": "gdocs_sincronizar_ahora", "ok": True,
                 "mensaje": "Sincronizando con Google Docs…", "pendiente": True}
        final21 = {"op_id": op21, "accion": "gdocs_sincronizar_ahora", "ok": True,
                   "mensaje": "☁ Sincronizado con Google Docs (Capitulo 1)."}
        ajena21 = {"op_id": "otra-op", "ok": True, "mensaje": "☁ Sincronizado"}
        marc21 = motor._marcar_respuesta_cmd(
            {"accion": "gdocs_sincronizar_ahora", "op_id": op21, "nonce": "999"},
            {"ok": True, "mensaje": "Sincronizando con Google Docs…"})
        with tempfile.TemporaryDirectory(prefix="ph21-") as td21:
            ruta21 = os.path.join(td21, "aquarius-resp.json")
            with open(ruta21, "w", encoding="utf-8") as f:
                json.dump(final21, f)
            leida21 = gd.leer_respuesta_si_final(ruta21, op21)
            stale21 = gd.leer_respuesta_si_final(ruta21, "otra-op")
            with open(ruta21, "w", encoding="utf-8") as f:
                f.write("{roto")
            corrupta21 = gd.leer_respuesta_si_final(ruta21, op21)
        term_falsa21 = tr21.terminar((op21 or 0) + 999)
        term_ok21 = tr21.terminar(op21)
        op22_21 = tr21.iniciar("crear")
        ok_ph21 = (
            op21 is not None and duplicada21 is None
            and not gd.es_respuesta_final(ack21, op21)
            and gd.es_respuesta_final(final21, op21)
            and not gd.es_respuesta_final(ajena21, op21)
            and gd.es_respuesta_final({"op_id": op21, "ok": False, "mensaje": "☁ Error: sin permiso"}, op21)
            and marc21.get("op_id") == op21 and marc21.get("pendiente") is True
            and leida21 == final21 and stale21 is None and corrupta21 is None
            and term_falsa21 is False and term_ok21 is True and op22_21 is not None
        )
        det21 = (op21, duplicada21, leida21, stale21, corrupta21, marc21)
    except Exception as e21:
        ok_ph21 = False
        det21 = repr(e21)[:180]
    res(ok_ph21, "PH21",
        "Google Docs UI: una sola operación activa y solo la respuesta final con op_id correcto la cierra",
        det21)

    # ---------------- PH22: invalid_grant → «reconectar» sin bucle de HTTP 400 (F0.2) ----------------
    try:
        with tempfile.TemporaryDirectory(prefix="ph22-") as tmp22:
            gd.guardar_client_config(json.dumps({"installed": {
                "client_id": "123-abc.apps.googleusercontent.com", "client_secret": "sec_x",
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token"}}), base_dir=tmp22)
            gd.guardar_token({"access_token": "viejo", "refresh_token": "ref_revocado",
                              "expires_at": 0, "email": "x@example.com"}, base_dir=tmp22)
            llamadas22 = []

            def _mock22(method, url, headers=None, body=None, timeout=25):
                llamadas22.append((method, url))
                if "oauth2.googleapis.com/token" in url:
                    return (400, {}, b'{"error":"invalid_grant","error_description":"Token has been expired or revoked."}')
                return (200, {}, b"{}")

            local22 = os.path.join(tmp22, "Cap.odt")
            gd.guardar_vinculo(local22, {"local_path": local22, "doc_id": "gdoc_22", "doc_title": "Cap",
                                         "auto_sync": True, "last_remote_mtime": "t0",
                                         "last_local_sha256": "s0", "last_status": "sincronizado"}, base_dir=tmp22)
            r1_22 = gd.sincronizar_documento_datos(local22, "Cap", b"D", local_content_sha256="s1",
                                                   base_dir=tmp22, _http_fn=_mock22)
            n1_22 = len(llamadas22)
            r2_22 = gd.sincronizar_documento_datos(local22, "Cap", b"D", local_content_sha256="s1",
                                                   base_dir=tmp22, _http_fn=_mock22)
            n2_22 = len(llamadas22)
            try:
                gd.asegurar_token_valido(base_dir=tmp22, _http_fn=_mock22)
                lanza22 = False
            except gd.ReconexionRequerida:
                lanza22 = True
            n3_22 = len(llamadas22)
            hud22 = gd.resumen_estado_para_hud(local22, base_dir=tmp22)
            flag22 = gd.requiere_reconexion(base_dir=tmp22)
            gd.guardar_token({"access_token": "nuevo", "refresh_token": "ref_2",
                              "expires_at": 9e12, "email": "x@example.com"}, base_dir=tmp22)
            flag_tras22 = gd.requiere_reconexion(base_dir=tmp22)
            ok_ph22 = (
                r1_22.get("estado") == "reconectar" and r1_22.get("ok") is False
                and n1_22 == 1 and n2_22 == n1_22 and n3_22 == n1_22
                and r2_22.get("estado") == "reconectar" and lanza22
                and hud22.get("estado") == "reconectar" and flag22 is True and flag_tras22 is False
                and "Reconectar" in str(r1_22.get("mensaje", ""))
                and ov.formatear_chip_gdocs({"conectado": True, "estado": "reconectar"})[1] == "warn"
            )
            det22 = (r1_22.get("estado"), r2_22.get("estado"), n1_22, n2_22, n3_22, lanza22,
                     hud22.get("estado"), flag22, flag_tras22)
    except Exception as e22:
        ok_ph22 = False
        det22 = repr(e22)[:180]
    res(ok_ph22, "PH22",
        "Token revocado/caducado (invalid_grant): estado «reconectar», 1 sola llamada HTTP y luego ninguna; "
        "reconectar limpia la marca", det22)

    # ---------------- PH23: alcance mínimo drive.file y «Abrir por enlace» (F0.3) ----------------
    try:
        url23 = gd.construir_url_autorizacion("cid", "http://127.0.0.1:1/cb", "st", "chal")
        ids23 = {
            "https://docs.google.com/document/d/1AbC_d-9xyz/edit?usp=sharing": "1AbC_d-9xyz",
            "https://docs.google.com/document/u/0/d/1AbC_d-9xyz/edit": "1AbC_d-9xyz",
            "  1AbC_d-9xyzLONGIDxxxxxxxxxxxx  ": "1AbC_d-9xyzLONGIDxxxxxxxxxxxx",
            "https://example.com/otra/cosa": "",
            "hola mundo": "",
            "": "",
        }
        mal23 = {k: gd.extraer_id_google_doc(k) for k, v in ids23.items() if gd.extraer_id_google_doc(k) != v}
        ok_ph23 = (
            "https://www.googleapis.com/auth/drive.file" in gd.SCOPES_DEFECTO
            and "https://www.googleapis.com/auth/drive" not in gd.SCOPES_DEFECTO
            and not any("auth/documents" in s for s in gd.SCOPES_DEFECTO)
            and "drive.file" in url23
            and not mal23
            and not hasattr(gd.GoogleDocsSyncUI, "_cargar_lista_docs")
            and hasattr(gd.GoogleDocsSyncUI, "_abrir_por_enlace")
            and "permiso limitado" in gd.mensaje_error_amigable(RuntimeError("HTTP 404: File not found: x"))
        )
        det23 = (gd.SCOPES_DEFECTO, mal23)
    except Exception as e23:
        ok_ph23 = False
        det23 = repr(e23)[:180]
    res(ok_ph23, "PH23",
        "Permisos mínimos: solo drive.file (sin drive ni documents), gestor sin lista y «Abrir por enlace» con ID extraído",
        det23)

    # ---------------- PH24: bajada destructiva en segundo plano queda «pendiente» (F0.5) ----------------
    try:
        cl24 = [
            (("C:\\Libros\\Cap 1.odt", "poller"), "pendiente"),
            (("C:\\Libros\\Cap 1.odt", "autosave"), "pendiente"),
            (("C:\\Libros\\Cap 1.odt", "manual"), "confirmar"),
            (("C:\\Libros\\Cap 1.docx", "poller"), "pendiente"),
            (("C:\\Libros\\Cap 1.docx", "manual"), "confirmar"),
            (("untitled:sin título 1", "poller"), "aplicar"),
            (("untitled:sin título 1", "manual"), "aplicar"),
        ]
        mal24 = [(a, gd.clasificar_bajada(*a)) for a, esp in cl24 if gd.clasificar_bajada(*a) != esp]
        with tempfile.TemporaryDirectory(prefix="ph24-") as tmp24:
            gd.guardar_client_config(json.dumps({"installed": {
                "client_id": "c", "client_secret": "s",
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token"}}), base_dir=tmp24)
            gd.guardar_token({"access_token": "ok", "refresh_token": "r", "expires_at": 9e12}, base_dir=tmp24)
            llam24 = []

            def _mock24(method, url, headers=None, body=None, timeout=25):
                llam24.append(url)
                if "/export" in url:
                    return (200, {}, b"DOCX_REMOTO")
                return (200, {}, json.dumps({"id": "g24", "name": "Cap", "modifiedTime": "t1",
                                             "webViewLink": "u", "trashed": False}).encode("utf-8"))

            loc24 = os.path.join(tmp24, "Cap.odt")
            gd.guardar_vinculo(loc24, {"local_path": loc24, "doc_id": "g24", "doc_title": "Cap", "auto_sync": True,
                                       "last_remote_mtime": "t0", "last_local_sha256": "s0",
                                       "last_status": "sincronizado"}, base_dir=tmp24)
            rp24 = gd.sincronizar_documento_datos(loc24, "Cap", b"D", local_content_sha256="s0",
                                                  bajada_permitida=False, base_dir=tmp24, _http_fn=_mock24)
            vin24 = gd.obtener_vinculo(loc24, base_dir=tmp24)
            exporto24 = any("/export" in u for u in llam24)
            ra24 = gd.sincronizar_documento_datos(loc24, "Cap", b"D", local_content_sha256="s0",
                                                  base_dir=tmp24, _http_fn=_mock24)
            pend_hud24 = gd.resumen_estado_para_hud(loc24, base_dir=tmp24)
            gd.marcar_bajada_pendiente(loc24, base_dir=tmp24)
            vin_m24 = gd.obtener_vinculo(loc24, base_dir=tmp24)
        ok_ph24 = (
            not mal24
            and rp24.get("estado") == "pendiente" and rp24.get("ok") is True and "remote_bytes" not in rp24
            and not exporto24 and vin24.get("last_status") == "pendiente" and vin24.get("last_remote_mtime") == "t0"
            and ra24.get("estado") == "pull" and ra24.get("remote_bytes") == b"DOCX_REMOTO"
            and vin_m24.get("last_status") == "pendiente" and vin_m24.get("last_remote_mtime") == "t0"
            and pend_hud24.get("estado") == "pendiente"
            and ov.formatear_chip_gdocs({"conectado": True, "vinculado": True, "estado": "pendiente"}) == ("☁ ↓", "warn")
        )
        det24 = (mal24, rp24.get("estado"), exporto24, (vin24 or {}).get("last_status"), ra24.get("estado"))
    except Exception as e24:
        ok_ph24 = False
        det24 = repr(e24)[:180]
    res(ok_ph24, "PH24",
        "Bajada que sobrescribe .odt/.docx: en segundo plano queda «pendiente» sin descargar; manual pide confirmación",
        det24)

    print("Resumen powerhouse: %d FAIL" % fallos)
    return fallos


if __name__ == "__main__":
    raise SystemExit(main())
