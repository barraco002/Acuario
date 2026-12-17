# -*- coding: utf-8 -*-
r"""Pruebas integrales de las herramientas avanzadas de escritura v3 sobre el perfil clon.

Uso (Python de LibreOffice):
  D:\LibreOffice\program\python.exe herramientas\probar_avanzadas.py [--perfil clon] [--pipe loavanzadas]

Valida:
  A01  Puente Obsidian ⇄ Writer de alta fidelidad (YAML, [[wikienlaces]], [[nota|alias]], ![[incrustados]],
       #etiquetas, > [!callouts], citas multilínea, [^1] notas al pie, --- separadores, bloques ```python
       y saltos de línea simples; estabilidad exacta vuelta 1 == vuelta 2).
  A02  Normalizador tipográfico y de diálogos RAE quirúrgico: corrige rayas, incisos, ¡apertura!, puntos tras ?,
       puntos suspensivos …, espacios dobles y N.° con espacio duro SIN perder cursivas ni negritas, y revierte
       todo en 1 solo paso de Deshacer (Ctrl+Z / UndoManager).
  A03  Radiografía y auditoría de prosa (palabras, % diálogo, ecos léxicos cercanos, adverbios -mente, escenas
       e informe Markdown).
  A04  Inserción de separador de escena (* * *) con estilo 'Separador de escena' y cursor en Cuerpo de texto.
  A05  Recuperación anti-bloqueo de ModoConcentracion (cuando menubar y statusbar quedaron ocultos tras reinicio)
       y alternancia de Lienzo continuo (HideWhitespace).
  A06  Adaptación de contraste de estilos al cambiar a Tema Claro y vuelta a AQUARIUS sin ensuciar Modified,
       más limpieza de colores en formato directo en QuitarColoresTema.
  A07  Monitor en vivo de Sprint (S2), meta diaria, racha de días y panel Calc con gráfico PalabrasPorDia (S3).
  A08  Exportación limpia a EPUB 3 sin colores del tema oscuro, lista para Lunaria / Calibre (S4).
  A09  Revisor de Tesis UNFV sobre instantánea temporal .docx sin tocar la copia del documento (S5).
"""
import argparse
import datetime
import html
import json
import os
import re
import sys
import zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
import lo  # noqa: E402
import uno  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

TMP_DIR = r"D:\temp\lo-pruebas\avanzadas-tmp"
fallos = 0


def res(cond, ident, desc, detalle=""):
    global fallos
    if not cond:
        fallos += 1
    print("%-5s %-4s %s%s" % ("PASS" if cond else "FAIL", ident, desc, "" if cond else "  -> " + str(detalle)))


def py_user(ctx, fn, *args):
    prov = lo.servicio(ctx, "com.sun.star.script.provider.MasterScriptProviderFactory").createScriptProvider("")
    uri = "vnd.sun.star.script:motor_escritura.py$%s?language=Python&location=user" % fn
    return prov.getScript(uri).invoke(tuple(args), (), ())[0]


def datos_instalados(perfil):
    # DATOS del perfil bajo prueba, leido del Escritura.xba instalado: el clon de un
    # worktree apunta a <worktree>\datos, pero el real apunta a los datos canonicos
    # de produccion (D:\Claude\libreoffice-dark-castle\datos). El snapshot de
    # concentracion lo escribe el producto en SU DATOS; asumir siempre el del
    # worktree rompe A32/A48/A49 contra el perfil real.
    # Fallback SOLO para clon: para cualquier otro perfil (incl. real) un xba
    # ilegible o sin Const DATOS es RuntimeError ruidoso — caer en silencio al
    # datos del worktree apuntaria las aserciones (y los os.remove) al snapshot
    # del perfil equivocado y ocultaria el fallo de parseo.
    ruta_xba = None
    causa = "Const DATOS no encontrada"
    try:
        ruta_xba = os.path.join(lo.carpeta_user(perfil), "basic", "Escritura", "Escritura.xba")
        with open(ruta_xba, encoding="utf-8") as f:
            texto = f.read()
        m = re.search(r'Const\s+DATOS\s*=\s*&quot;(.*?)&quot;', texto, re.IGNORECASE) \
            or re.search(r'Const\s+DATOS\s*=\s*"(.*?)"', texto, re.IGNORECASE)
        if m:
            return html.unescape(m.group(1))
    except Exception as e:
        causa = "%s: %s" % (type(e).__name__, e)
    if perfil == "clon":
        return os.path.join(PROYECTO, "datos")
    raise RuntimeError("datos_instalados: sin DATOS para perfil %r (xba=%s): %s"
                       % (perfil, ruta_xba, causa))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", default="clon")
    ap.add_argument("--pipe", default="loavanzadas")
    a = ap.parse_args()
    os.makedirs(TMP_DIR, exist_ok=True)
    m = lambda nombre, *args: lo.ejecutar_macro(ctx, nombre, args)  # noqa: E731

    with lo.Sesion(a.perfil, a.pipe) as ctx:
        # ---------------- A60: arranque liviano (va primero: con el proceso recién abierto) ----------------
        # Un documento oculto dispara OnViewCreated -> aquarius_eventos.py, que debe salir sin
        # cargar el motor; la primera llamada a motor_escritura.py (puente) lo carga desde
        # Scripts\python\pythonpath con el .pyc del instalador.
        det60 = {}
        ok60 = False
        try:
            prov60 = lo.servicio(ctx, "com.sun.star.script.provider.MasterScriptProviderFactory").createScriptProvider("")
            cargado60 = lambda: prov60.getScript(  # noqa: E731
                "vnd.sun.star.script:aquarius_eventos.py$motor_cargado?language=Python&location=user").invoke((), (), ())[0]
            doc60 = lo.abrir_oculto(ctx, "private:factory/swriter")
            try:
                det60["tras_doc_oculto"] = cargado60()
            finally:
                doc60.close(True)
            ruta60 = py_user(ctx, "ruta_modulo_motor")
            det60["ruta"] = ruta60
            det60["tras_llamada"] = cargado60()
            ok60 = (det60["tras_doc_oculto"] is False and det60["tras_llamada"] is True
                    and str(ruta60).lower().endswith("\\scripts\\python\\pythonpath\\motor_escritura.py")
                    and os.path.exists(os.path.join(os.path.dirname(ruta60), "__pycache__",
                                                    "motor_escritura.cpython-%d%d.pyc" % sys.version_info[:2])))
        except Exception as e60:
            det60["excepcion"] = repr(e60)[:160]
        res(ok60, "A60", "Arranque liviano: un documento oculto no carga el motor; el motor sale de pythonpath con su .pyc",
            det60)

        # ---------------- A01: Puente Obsidian de alta fidelidad + idempotencia ----------------
        nota_orig = os.path.join(TMP_DIR, "nota_obsidian_completa.md")
        md_entrada = (
            "---\n"
            "titulo: Relato del umbral\n"
            "etiquetas: [terror, borrador]\n"
            "---\n"
            "# Capítulo I\n\n"
            "Enlace simple a [[Biblia de la Novela]] y con alias [[Haerin Teufel|la Avatar]].\n\n"
            "Incrustado visual: ![[Pasted image 20261107033956.png]]\n\n"
            "Etiquetas sueltas: #terror #borrador/escena1\n\n"
            "> [!nota] Advertencia del archivo\n"
            "> Segunda línea del callout.\n\n"
            "> Primera línea de cita normal\n"
            "> Segunda línea de la misma cita\n\n"
            "Primer parlamento con salto simple\n"
            "—Es un grano —respondió él.\n\n"
            "---\n\n"
            "Escena tras separador con nota al pie[^1].\n\n"
            "```python\n"
            "x = 42\n"
            "```\n\n"
            "[^1]: Texto de la nota al pie.\n"
        )
        with open(nota_orig, "w", encoding="utf-8", newline="\n") as f:
            f.write(md_entrada)

        v1 = os.path.join(TMP_DIR, "nota_vuelta1.md")
        v2 = os.path.join(TMP_DIR, "nota_vuelta2.md")
        doc_obs = py_user(ctx, "abrir_markdown_obsidian", nota_orig, True, TMP_DIR)
        try:
            err1 = m("ExportarMarkdown", doc_obs, v1)
        finally:
            doc_obs.close(True)
        doc_obs2 = py_user(ctx, "abrir_markdown_obsidian", v1, True, TMP_DIR)
        try:
            err2 = m("ExportarMarkdown", doc_obs2, v2)
        finally:
            doc_obs2.close(True)

        t_v1 = open(v1, encoding="utf-8").read() if os.path.exists(v1) else ""
        t_v2 = open(v2, encoding="utf-8").read() if os.path.exists(v2) else ""
        rasgos_esperados = [
            "---\ntitulo: Relato del umbral\netiquetas: [terror, borrador]\n---",
            "[[Biblia de la Novela]]",
            "[[Haerin Teufel|la Avatar]]",
            "![[Pasted image 20261107033956.png]]",
            "#terror #borrador/escena1",
            "> [!nota] Advertencia del archivo\n> Segunda línea del callout.",
            "> Primera línea de cita normal\n> Segunda línea de la misma cita",
            "Primer parlamento con salto simple\n—Es un grano —respondió él.",
            "\n---\n",
            "nota al pie[^1].",  # la REFERENCIA en el texto (antes «[^1]» lo cumplía la definición sola)
            "```python",
            "[^1]: Texto de la nota al pie.",
        ]
        faltan_obs = [r for r in rasgos_esperados if r not in t_v1]
        res(err1 == "" and err2 == "" and not faltan_obs and t_v1 == t_v2,
            "A01", "Puente Obsidian: conserva los 12 rasgos y es 100 % estable en 2.ª vuelta (v1 == v2)",
            "err1=%r err2=%r faltan=%r v1==v2:%s" % (err1, err2, faltan_obs, t_v1 == t_v2))

        # ---------------- A02: Normalizador tipográfico quirúrgico + preservación de cursivas + 1 Ctrl+Z ----------------
        doc_tip = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            t = doc_tip.Text
            c = t.createTextCursor()
            # Párrafo 1 con una palabra en cursiva en medio + errores de raya, inciso, ¡apertura!, puntos y espacios
            t.insertString(c, "-!SARA!—Ella miró la ", False)
            c.CharPosture = uno.Enum("com.sun.star.awt.FontSlant", "ITALIC")
            t.insertString(c, "sombra", False)
            c.CharPosture = uno.Enum("com.sun.star.awt.FontSlant", "NONE")
            t.insertString(c, "  en silencio...—dijo él—. ¿Qué pasó?.", False)
            t.insertControlCharacter(c, 0, False)
            t.insertString(c, "Según la Ley Nº 30201 y Casación N.° 2195.", False)

            texto_antes = t.getString()
            msg_tip = m("NormalizarTipografiaEn", doc_tip)
            texto_despues = t.getString()

            # Verificar que la palabra "sombra" sigue en cursiva
            enum_p = t.createEnumeration()
            p1 = enum_p.nextElement()
            sombra_cursiva = False
            enum_r = p1.createEnumeration()
            while enum_r.hasMoreElements():
                run = enum_r.nextElement()
                if "sombra" in run.getString() and run.CharPosture.value == "ITALIC":
                    sombra_cursiva = True

            esperado_p1 = "—¡SARA! —Ella miró la sombra en silencio… —dijo él—. ¿Qué pasó?"
            esperado_p2 = "Según la Ley N.°\u00a030201 y Casación N.°\u00a02195."
            ok_texto = esperado_p1 in texto_despues and esperado_p2 in texto_despues

            # Probar 1 solo Undo (Ctrl+Z)
            doc_tip.getUndoManager().undo()
            texto_undo = t.getString()
            res(ok_texto and sombra_cursiva and texto_undo == texto_antes and "Tipografía normalizada" in msg_tip,
                "A02", "Normalizador RAE: corrige rayas/incisos/¡/…/N.°, conserva cursivas y deshace con 1 Ctrl+Z",
                "despues=%r cursiva=%s undo_ok=%s" % (texto_despues, sombra_cursiva, texto_undo == texto_antes))
        finally:
            doc_tip.close(True)

        # ---------------- A03 y A04: Separador de escena + Radiografía de prosa ----------------
        doc_pr = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            doc_pr.Text.setString(
                "—No entiendo nada —dijo Haerin rápidamente mientras miraba la sombra oscura de aquella sombra.\n"
                "El pasillo estaba completamente vacío y silencioso."
            )
            r_sep = m("InsertarSeparadorEscenaEn", doc_pr)
            doc_pr.CurrentController.ViewCursor.getText().insertString(
                doc_pr.CurrentController.ViewCursor, "Segunda escena después del separador.", False
            )
            ruta_inf = os.path.join(TMP_DIR, "analisis-prueba.md")
            rep = m("AnalizarProsaEn", doc_pr, ruta_inf)
            res(r_sep == "* * *" and "2 escena(s)" in rep and "sombra" in rep and "rápidamente" in rep
                and "INFLESZ" in rep and "Palabras más usadas" in rep and os.path.exists(ruta_inf),
                "A03", "Separador de escena + Radiografía de prosa (escenas, diálogo %, ecos, INFLESZ y frecuencia)",
                rep[:200])
        finally:
            doc_pr.close(True)

        # ---------------- A05: Recuperación anti-bloqueo de ModoConcentracion + Lienzo continuo ----------------
        # Nota: LayoutManager de barras existe en ventanas con marco visible o inicializado; probamos Lienzo continuo
        # en documento oculto y comprobamos la lógica de AlternarLienzoEn.
        doc_lz = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            antes_hw = doc_lz.CurrentController.ViewSettings.HideWhitespace
            nuevo_hw = m("AlternarLienzoEn", doc_lz)
            vuelta_hw = m("AlternarLienzoEn", doc_lz)
            res(nuevo_hw is (not antes_hw) and vuelta_hw is antes_hw,
                "A05", "AlternarLienzoEn activa y restaura HideWhitespace (lienzo continuo tipo Obsidian)",
                (antes_hw, nuevo_hw, vuelta_hw))
        finally:
            doc_lz.close(True)

        # ---------------- A06: Adaptación de estilos en Tema Claro/Oscuro + QuitarColoresTema directo ----------------
        # F3.2: AQUARIUS.ott, H1 #7DD3C7 <-> claro #0F766E, sin ensuciar Modified y de vuelta en AQUARIUS oscuro.
        url_aq = uno.systemPathToFileUrl(os.path.join(lo.carpeta_user(a.perfil), "template", "AQUARIUS.ott"))
        doc_tm = lo.abrir_oculto(ctx, url_aq, lo.pv("AsTemplate", True))
        _cs0 = lo.leer(ctx, "/org.openoffice.Office.UI/ColorScheme", "CurrentColorScheme")
        _sym0 = lo.leer(ctx, "/org.openoffice.Office.Common/Misc", "SymbolStyle")
        _app0 = lo.leer(ctx, "/org.openoffice.Office.Common/Appearance", "ApplicationAppearance")
        _wh0 = lo.leer(ctx, "/org.openoffice.Office.Common/Appearance", "UseOnlyWhiteDocBackground")
        try:
            doc_tm.setModified(False)
            h1 = doc_tm.StyleFamilies.getByName("ParagraphStyles").getByName("Heading 1")
            c_osc0 = h1.CharColor
            m("CambiarTema", False)
            c_claro = h1.CharColor
            mod_claro = doc_tm.isModified()
            m("CambiarTema", True)
            c_osc1 = h1.CharColor
            # Color directo AQUARIUS #D8E6E8 (FontColor del cuerpo) sobre un párrafo:
            # QuitarColoresTema (misma limpieza que PDF/EPUB) lo debe dejar en Automatico.
            doc_tm.Text.setString("Texto con color directo del tema")
            cur_d = doc_tm.Text.createTextCursor()
            cur_d.gotoStart(False)
            cur_d.gotoEnd(True)
            cur_d.CharColor = 0xD8E6E8
            m("QuitarColoresTema", doc_tm)
            enum_d = doc_tm.Text.createEnumeration()
            p_d = enum_d.nextElement()
            res(c_osc0 == 0x7DD3C7 and c_claro == 0x0F766E and c_osc1 == 0x7DD3C7 and (not mod_claro)
                and p_d.CharColor == -1,
                "A06", "CambiarTema adapta estilos abiertos (#7DD3C7 <-> #0F766E sin ensuciar, vuelta a AQUARIUS) y QuitarColoresTema limpia formato directo AQUARIUS",
                (hex(c_osc0), hex(c_claro), hex(c_osc1), mod_claro, p_d.CharColor))
        finally:
            doc_tm.close(True)
            try:
                _c_cs = lo.config(ctx, "/org.openoffice.Office.UI/ColorScheme", escribir=True)
                _c_cs.setPropertyValue("CurrentColorScheme", _cs0)
                _c_cs.commitChanges()
                _c_mi = lo.config(ctx, "/org.openoffice.Office.Common/Misc", escribir=True)
                _c_mi.setPropertyValue("SymbolStyle", _sym0)
                _c_mi.commitChanges()
                _c_ap = lo.config(ctx, "/org.openoffice.Office.Common/Appearance", escribir=True)
                _c_ap.setPropertyValue("ApplicationAppearance", _app0)
                _c_ap.setPropertyValue("UseOnlyWhiteDocBackground", _wh0)
                _c_ap.commitChanges()
            except Exception:
                pass

        # ---------------- A07: Monitor Sprint (S2), Meta diaria, Racha y Panel Calc (S3) ----------------
        datos_sp = os.path.join(TMP_DIR, "datos-sprints")
        if os.path.isdir(datos_sp):
            import shutil
            shutil.rmtree(datos_sp)
        os.makedirs(datos_sp, exist_ok=True)
        ayer_basic = (datetime.date.today() - datetime.timedelta(days=1) - datetime.date(1899, 12, 30)).days + 0.5
        hoy_basic = (datetime.date.today() - datetime.date(1899, 12, 30)).days + 0.6
        m("RegistrarSprint", datos_sp, ayer_basic, 20.0, 450, "Magos")
        m("RegistrarSprint", datos_sp, hoy_basic, 25.0, 650, "Biblia")
        py_user(ctx, "fijar_meta_diaria", datos_sp, 1000)

        doc_sp = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            r_ini = py_user(ctx, "iniciar_monitor_sprint", doc_sp, 0, 25)
            doc_sp.Text.setString("Palabras escritas durante el sprint con monitor activo.")
            r_fin = py_user(ctx, "detener_monitor_sprint")
        finally:
            doc_sp.close(True)

        est_txt = py_user(ctx, "resumen_estadisticas_sprints", datos_sp)
        ruta_ods = py_user(ctx, "generar_panel_calc_sprints", datos_sp, False)
        ok_ods = os.path.exists(ruta_ods) and zipfile.is_zipfile(ruta_ods)
        res(r_ini == "OK" and r_fin == "OK" and "650 / 1000 palabras (65 %)" in est_txt
            and "2 día(s)" in est_txt and ok_ods,
            "A07", "Sprint en vivo (S2) + meta diaria (65 %) + racha (2 días) + panel Calc .ods con gráfico (S3)",
            "ini=%r fin=%r ods=%s est=%r" % (r_ini, r_fin, ok_ods, est_txt[:140]))

        # ---------------- A08: Exportación limpia a EPUB 3 (S4) ----------------
        doc_ep = lo.abrir_oculto(ctx, os.path.join(PROYECTO, "Muestra Dark Castle.odt"))
        ruta_epub = os.path.join(TMP_DIR, "muestra-limpia.epub")
        if os.path.exists(ruta_epub):
            os.remove(ruta_epub)
        try:
            err_ep = m("ExportarEPUBEn", doc_ep, ruta_epub)
        finally:
            doc_ep.close(True)
        ok_ep = False
        sin_verde = False
        if os.path.exists(ruta_epub) and zipfile.is_zipfile(ruta_epub):
            with zipfile.ZipFile(ruta_epub) as z:
                ok_ep = z.read("mimetype") == b"application/epub+zip"
                xhtmls = [z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.endswith((".xhtml", ".html", ".css"))]
                sin_verde = bool(xhtmls) and not any("bae67e" in x.lower() for x in xhtmls)
        res(err_ep == "" and ok_ep and sin_verde,
            "A08", "ExportarEPUBEn genera EPUB 3 válido sin colores de fondo oscuro (#BAE67E eliminado)",
            "err=%r ok_ep=%s sin_verde=%s" % (err_ep, ok_ep, sin_verde))

        # ---------------- A09: Revisor de Tesis UNFV sobre copia temporal (S5) ----------------
        copia_tesis = r"D:\temp\lo-pruebas\docs\tesis-copia.docx"
        if os.path.exists(copia_tesis):
            mtime_antes = os.path.getmtime(copia_tesis)
            doc_ts = lo.abrir_oculto(ctx, copia_tesis)
            try:
                rep_ts = m("RevisarTesisEn", doc_ts)
            finally:
                doc_ts.close(True)
            mtime_despues = os.path.getmtime(copia_tesis)
            res("APROBADO: 0 FALLOS" in rep_ts and mtime_antes == mtime_despues,
                "A09", "RevisarTesisEn ejecuta el gate UNFV (0 FALLOS) sin tocar el archivo .docx abierto",
                rep_ts[:180])
        else:
            res(False, "A09", "No existe tesis-copia.docx en D:\\temp\\lo-pruebas\\docs")

        # ---------------- A10: Tipografía del cuerpo (fuente de estilos, sin tocar formato directo) ----------------
        doc_tp = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            t_tp = doc_tp.Text
            cur_tp = t_tp.createTextCursor()
            t_tp.insertString(cur_tp, "Texto normal del cuerpo. ", False)
            cur_tp.CharFontName = "Courier New"
            cur_tp.CharHeight = 17
            t_tp.insertString(cur_tp, "Texto con formato directo.", False)
            cur_tp.CharFontName = "Segoe UI"
            cur_tp.CharHeight = 12
            t_tp.insertString(cur_tp, " Fin.", False)
            doc_tp.setModified(False)
            n_tp = m("CambiarFuenteCuerpoEn", doc_tp, "Georgia")
            fam_tp = doc_tp.StyleFamilies.getByName("ParagraphStyles")
            fuentes_ok = all(fam_tp.getByName(x).CharFontName == "Georgia"
                             for x in ("Standard", "Text body", "Heading 1", "Title"))
            directo_ok = False
            enum_tp = t_tp.createEnumeration()
            while enum_tp.hasMoreElements():
                for run in enum_tp.nextElement().createEnumeration():
                    if "formato directo" in run.getString():
                        directo_ok = run.CharFontName == "Courier New" and abs(run.CharHeight - 17) < 0.01
            mod_ok = doc_tp.isModified()
            n_tp2 = m("CambiarFuenteCuerpoEn", doc_tp, "Georgia")
            fuentes_py = py_user(ctx, "fuentes_disponibles")
            georgia_py = any(f[0] == "Georgia" for f in fuentes_py)
            res(n_tp >= 1 and n_tp2 == 0 and fuentes_ok and directo_ok and mod_ok and georgia_py,
                "A10", "Elegir tipografía: cambia estilos (Georgia), respeta el formato directo, marca modificado y es idempotente",
                "n=%r n2=%r fuentes=%s directo=%s modificado=%s py=%s"
                % (n_tp, n_tp2, fuentes_ok, directo_ok, mod_ok, georgia_py))
        finally:
            doc_tp.close(True)

        # ---------------- A11: Puente v3.1 (tareas, cercas adyacentes, setext, glifo de separador) ----------------
        md11 = ("# Puente v3.1\n\nSubtítulo setext\n---\n\n- [ ] tarea pendiente\n- [x] tarea hecha\n\n"
                "~~~python\nx = 1\n~~~\n\n```\nsin lenguaje\n```\n\n***\n\nFin.\n")
        orig11 = os.path.join(TMP_DIR, "puente-v31-orig.md")
        v11 = os.path.join(TMP_DIR, "puente-v31-v1.md")
        v12 = os.path.join(TMP_DIR, "puente-v31-v2.md")
        with open(orig11, "w", encoding="utf-8", newline="\n") as f:
            f.write(md11)

        def vuelta11(ruta_in, ruta_out):
            d = py_user(ctx, "abrir_markdown_obsidian", ruta_in, True, TMP_DIR)
            try:
                return m("ExportarMarkdown", d, ruta_out)
            finally:
                d.close(True)

        e11a = vuelta11(orig11, v11)
        e11b = vuelta11(v11, v12) if os.path.exists(v11) else "sin-v1"
        t11 = open(v11, encoding="utf-8").read() if os.path.exists(v11) else ""
        t12 = open(v12, encoding="utf-8").read() if os.path.exists(v12) else ""
        res(e11a == "" and e11b == "" and "- [ ] tarea pendiente" in t12 and "- [x] tarea hecha" in t12
            and "## Subtítulo setext" in t12 and "x = 1" in t12 and "sin lenguaje" in t12
            and t12.count("```") >= 4 and "***" in t12 and t11 == t12,
            "A11", "Puente v3.1: tareas, setext, cercas adyacentes y separador *** sobreviven 2 vueltas estables",
            "v1==v2:%s t2=%r" % (t11 == t12, t12[:300]))

        # ---------------- A12: lista de tipografias instaladas (motor + Basic coinciden) ----------------
        try:
            nombres_bas = m("NombresTipografiasEn")
            lista_py = py_user(ctx, "lista_tipografias") or ""
            nombres_py = lista_py.split("\n")[0].split("|") if lista_py else []
            nombres_bas_l = [str(x) for x in list(nombres_bas)] if nombres_bas else []
            ok12 = len(nombres_py) >= 10 and set(nombres_bas_l) == set(nombres_py) \
                and "Georgia" in nombres_py and "Segoe UI" in nombres_py
            det12 = "bas=%r py=%d" % (nombres_bas_l[:3], len(nombres_py))
        except Exception as e:
            ok12, det12 = False, repr(e)
        res(ok12, "A12", "Tipografía: NombresTipografiasEn (Basic) y lista_tipografias (motor) coinciden",
            det12)

        # ---------------- A13: Normalizador tambien en tablas y notas al pie (1 solo Ctrl+Z) ----------------
        doc_nt = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            t_nt = doc_nt.Text
            c_nt = t_nt.createTextCursor()
            t_nt.insertString(c_nt, "!Hola cuerpo!", False)
            c_nt.gotoEnd(False)
            fn_nt = doc_nt.createInstance("com.sun.star.text.Footnote")
            t_nt.insertTextContent(c_nt, fn_nt, False)
            fn_nt.getText().setString("!Nota al pie!")
            c_fin = t_nt.createTextCursor()
            c_fin.gotoEnd(False)
            tbl_nt = doc_nt.createInstance("com.sun.star.text.TextTable")
            tbl_nt.initialize(1, 1)
            t_nt.insertTextContent(c_fin, tbl_nt, False)
            tbl_nt.getCellByName("A1").setString("!Hola amigo!")
            msg_nt = m("NormalizarTipografiaEn", doc_nt)
            ok13 = ("¡Hola cuerpo!" in t_nt.getString() and "¡Nota al pie!" in fn_nt.getText().getString()
                    and "¡Hola amigo!" in tbl_nt.getCellByName("A1").getString())
            doc_nt.getUndoManager().undo()
            ok13 = ok13 and "!Hola cuerpo!" in t_nt.getString() \
                and "!Hola amigo!" in tbl_nt.getCellByName("A1").getString() \
                and "!Nota al pie!" in fn_nt.getText().getString()
            res(ok13, "A13", "Normalizador: corrige tablas y notas al pie, y todo se deshace con 1 Ctrl+Z",
                msg_nt[:160])
        finally:
            doc_nt.close(True)

        # ---------------- A14: Rotacion de respaldos-notas (maximo 50, sin bloquear) ----------------
        carpeta_resp = os.path.join(TMP_DIR, "respaldos-rotacion")
        if os.path.isdir(carpeta_resp):
            import shutil
            shutil.rmtree(carpeta_resp)
        os.makedirs(carpeta_resp)
        for k in range(55):
            with open(os.path.join(carpeta_resp, "nota-%02d-20260101-0000%02d.md" % (k, k)), "w", encoding="utf-8") as f:
                f.write("respaldo viejo %d" % k)
        nota_rot = os.path.join(carpeta_resp, "nota-actual.md")
        with open(nota_rot, "w", encoding="utf-8") as f:
            f.write("contenido actual")
        r_resp = m("RespaldarNota", nota_rot, carpeta_resp)
        quedan = sorted(os.listdir(carpeta_resp))
        ok14 = r_resp == "" and len(quedan) == 50 and quedan[0].startswith("nota-07-") \
            and any(x.startswith("nota-actual-") for x in quedan)
        res(ok14, "A14", "RespaldarNota rota a 50 respaldos (conserva los mas recientes) sin bloquear la copia",
            "quedan=%d primero=%r err=%r" % (len(quedan), quedan[:1], r_resp))

        # ---------------- A15: Leer en voz alta (modo simular: sin audio) ----------------
        doc_tts = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            frase_tts = "Hola mundo, esto es una prueba."
            r_tts = py_user(ctx, "leer_en_voz", doc_tts, True, frase_tts)
            res(r_tts.startswith("SIMULADO") and ("%d caracteres" % len(frase_tts)) in r_tts,
                "A15", "Leer en voz alta: modo simular construye la orden SAPI sin sonar",
                repr(r_tts)[:160])
        finally:
            doc_tts.close(True)

        # ---------------- A16: Modo inmersivo (concentracion + lienzo, ida y vuelta) ----------------
        doc_in = lo.abrir_oculto(ctx, "private:factory/swriter")  # oculto: cerrar un marco "visible" en sesion invisible tras concentrar tumba el puente (crash nativo reproducido)
        try:
            vs_in = doc_in.CurrentController.ViewSettings
            antes_hw = vs_in.HideWhitespace
            r_in1 = m("InmersivoEn", doc_in)
            tras_hw = vs_in.HideWhitespace
            r_in2 = m("InmersivoEn", doc_in)
            vuelta_hw = vs_in.HideWhitespace
            res(bool(r_in1) is True and tras_hw is True and bool(r_in2) is False and vuelta_hw == antes_hw,
                "A16", "Inmersivo: activa lienzo continuo y al salir lo restaura",
                "in1=%r hw=%r in2=%r hw_vuelta=%r" % (r_in1, tras_hw, r_in2, vuelta_hw))
        finally:
            doc_in.close(True)

        # ---------------- A17: Columna centrada (estilo de pagina reversible, ancho util 15 cm) ----------------
        url_dc17 = uno.systemPathToFileUrl(os.path.join(lo.carpeta_user(a.perfil), "template", "Dark Castle.ott"))
        doc_col = lo.abrir_oculto(ctx, url_dc17, lo.pv("AsTemplate", True))
        try:
            def estilo_pagina(docu):
                en = docu.Text.createEnumeration()
                while en.hasMoreElements():
                    p = en.nextElement()
                    if p.supportsService("com.sun.star.text.Paragraph") and p.PageDescName:
                        return p.PageDescName
                return "Standard"
            orig_col = estilo_pagina(doc_col)
            r_col1 = py_user(ctx, "alternar_columna_centrada", doc_col)
            fam_col = doc_col.StyleFamilies.getByName("PageStyles")
            est_col = fam_col.getByName("Escritura centrada")
            ancho_util = est_col.Width - est_col.LeftMargin - est_col.RightMargin
            r_col2 = py_user(ctx, "alternar_columna_centrada", doc_col)
            vuelta_col = estilo_pagina(doc_col)
            res(r_col1 == "activada" and estilo_pagina(doc_col) == orig_col and r_col2 == "desactivada"
                and 14900 <= ancho_util <= 15100 and orig_col != "",
                "A17", "Columna centrada: activa estilo de pagina (ancho util ~15 cm) y restaura el original",
                "orig=%r util=%s vuelta=%r r1=%r r2=%r" % (orig_col, ancho_util, vuelta_col, r_col1, r_col2))
        finally:
            doc_col.close(True)

        # ---------------- A18: Radiografia v2 (anafóras, nombres propios, muletillas propias) ----------------
        carpeta_mu = os.path.join(TMP_DIR, "muletillas-test")
        os.makedirs(carpeta_mu, exist_ok=True)
        with open(os.path.join(carpeta_mu, "muletillas.txt"), "w", encoding="utf-8") as f:
            f.write("# propias\nsorprendentemente\n")
        texto18 = ("El pasillo estaba oscuro y frío. El pasillo estaba lleno de polvo. El pasillo estaba en silencio. "
                   "Con calma, Sara miró a Haerin. Después, Sara guardó silencio. Haerin sonrió con tristeza. "
                   "sorprendentemente, Sara volvió a mirar a Haerin. sorprendentemente, nada cambió. sorprendentemente, todo quedó igual.")
        res18, md18 = py_user(ctx, "analizar_texto_prosa", texto18, 0, 1, [45], carpeta_mu)
        res("Arranques repetidos" in res18 and "Sara" in res18 and "## 2c." in md18 and "## 2d." in md18
            and "Muletillas: sorprendentemente" in res18,
            "A18", "Radiografía v2: anáforas, nombres propios frecuentes y muletillas desde datos\\muletillas.txt",
            res18[:200])

        # ---------------- A19: Comillas rectas balanceadas -> « » (y pulgadas intactas) ----------------
        doc_com = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            doc_com.Text.setString('Ella dijo "ven aquí" y se fue. El precio es 12" exacto.')
            m("NormalizarTipografiaEn", doc_com)
            txt_com = doc_com.Text.getString()
            res("«ven aquí»" in txt_com and '12"' in txt_com,
                "A19", "Normalizador: comillas rectas balanceadas a «» y medida en pulgadas intacta",
                repr(txt_com[:120]))
        finally:
            doc_com.close(True)

        # ---------------- A20: PDF de manuscrito para enviar ----------------
        url_man = uno.systemPathToFileUrl(os.path.join(lo.carpeta_user(a.perfil), "template", "Manuscrito literario.ott"))
        doc_man = lo.abrir_oculto(ctx, url_man, lo.pv("AsTemplate", True))
        try:
            doc_man.Text.setString("Capítulo de prueba del manuscrito literario para exportar a PDF de envío.")
            ruta_man = os.path.join(TMP_DIR, "manuscrito-prueba.pdf")
            if os.path.exists(ruta_man):
                os.remove(ruta_man)
            r_man = m("ExportarManuscritoEn", doc_man, ruta_man)
            with open(ruta_man, "rb") as f:
                cabecera = f.read(4)
            res(r_man == "" and cabecera == b"%PDF", "A20",
                "ExportarManuscritoEn genera un PDF valido en la ruta pedida", repr(r_man)[:120])
        finally:
            doc_man.close(True)

        # ---------------- A21: Autotextos de escritura (finsep expande con F3 y reaplicar no choca) ----------------
        import importlib.util
        ruta_mod21 = os.path.join(PROYECTO, "mejoras", "aplicar_autotexto_escritura.py")
        spec21 = importlib.util.spec_from_file_location("autoesc", ruta_mod21)
        mod21 = importlib.util.module_from_spec(spec21)
        spec21.loader.exec_module(mod21)
        import json as _json21
        ruta_reg21 = os.path.join(PROYECTO, "datos", "aplicado-autotexto-escritura-%s.json" % a.perfil)
        reg21 = _json21.load(open(ruta_reg21, encoding="utf-8")) if os.path.exists(ruta_reg21) else {}
        hechas21, choques21 = mod21.aplicar(ctx, reg21)
        # Si las entradas ya existian de una corrida anterior sin registro en disco, adoptarlas como propias
        _atc21b = lo.servicio(ctx, "com.sun.star.text.AutoTextContainer")
        _g21b = _atc21b.getByName([n for n in _atc21b.ElementNames if n.startswith("mytexts")][0])
        _exist21 = [x for x in ("finsep", "notasesc", "findoc") if _g21b.hasByName(x)]
        if set(_exist21) - set(reg21.get("entradas", [])):
            reg21["entradas"] = sorted(set(reg21.get("entradas", [])) | set(_exist21))
            hechas21, choques21 = mod21.aplicar(ctx, reg21)
        with open(ruta_reg21, "w", encoding="utf-8") as f_reg21:
            _json21.dump(reg21, f_reg21, ensure_ascii=False, indent=1)
        atc21 = lo.servicio(ctx, "com.sun.star.text.AutoTextContainer")
        g21 = atc21.getByName([n for n in atc21.ElementNames if n.startswith("mytexts")][0])
        ok21 = set(hechas21) >= {"finsep", "notasesc", "findoc"} \
            and all(g21.hasByName(x) for x in ("finsep", "notasesc", "findoc"))
        doc21 = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            doc21.Text.setString("finsep")
            doc21.CurrentController.ViewCursor.gotoEnd(False)
            lo.servicio(ctx, "com.sun.star.frame.DispatchHelper").executeDispatch(
                doc21.CurrentController.getFrame(), ".uno:ExpandGlossary", "", 0, ())
            ok21 = ok21 and "* * *" in doc21.Text.getString()
            hechas21b, choques21b = mod21.aplicar(ctx, reg21)
            ok21 = ok21 and not choques21b and set(hechas21b) >= {"finsep", "notasesc", "findoc"}
        finally:
            doc21.close(True)
        res(ok21, "A21", "Autotextos de escritura: finsep/notasesc/findoc en mytexts, F3 expande y reaplicar no choca",
            "hechas=%r choques=%r/%r" % (hechas21, choques21, choques21b))

        # ---------------- A22: Sprint por palabras (auto-stop al llegar a la meta) ----------------
        doc_spw = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            r_ini22 = py_user(ctx, "iniciar_monitor_sprint", doc_spw, 0, 0, 5)
            activo22a = py_user(ctx, "monitor_sprint_activo")
            doc_spw.Text.setString("uno dos tres cuatro cinco seis")
            activo22b = py_user(ctx, "monitor_sprint_activo")
            res(r_ini22 == "OK" and activo22a is True and activo22b is False,
                "A22", "Sprint por palabras: arranca en modo palabras y se auto-detiene al cumplirlas",
                "ini=%r activo=%r/%r" % (r_ini22, activo22a, activo22b))
        finally:
            py_user(ctx, "detener_monitor_sprint")
            doc_spw.close(True)

        # ---------------- A23: Contador flotante (motor: metricas JSON sin lanzar la pildora) ----------------
        doc_cont = lo.abrir_oculto(ctx, "private:factory/swriter")
        ruta_json_c = os.path.join(TMP_DIR, "contador-metricas.json")
        ruta_met_c = os.path.join(TMP_DIR, "contador-metrica.txt")
        with open(ruta_met_c, "w", encoding="utf-8") as f:
            f.write("palabras")
        try:
            r_ini_c = py_user(ctx, "iniciar_contador", doc_cont, ruta_json_c, ruta_met_c, False)
            activo_c1 = py_user(ctx, "contador_activo")
            doc_cont.Text.setString("uno dos tres cuatro cinco seis siete ocho nueve diez")
            vc23 = doc_cont.CurrentController.ViewCursor
            vc23.gotoStart(False)
            vc23.goRight(8, True)
            import time as _time23
            _time23.sleep(0.6)
            curf23 = doc_cont.Text.createTextCursor()
            curf23.gotoEnd(False)
            doc_cont.Text.insertString(curf23, " once", False)
            import json as _json23
            datos23 = _json23.load(open(ruta_json_c, encoding="utf-8"))
            r_det_c = py_user(ctx, "detener_contador")
            activo_c2 = py_user(ctx, "contador_activo")
            res(r_ini_c == "OK" and activo_c1 is True and datos23.get("palabras", 0) >= 10
                and datos23.get("sel_palabras") == 2 and activo_c2 is False,
                "A23", "Contador (motor): emite palabras/seleccion a JSON con throttle y detener limpia",
                "ini=%r act=%r/%r datos=%r" % (r_ini_c, activo_c1, activo_c2, datos23))
        finally:
            doc_cont.close(True)

        # ---------------- A24: Radiografia de solo lectura (no toca formato ni Deshacer) ----------------
        doc24 = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            t24 = doc24.Text
            t24.setString("Texto de prueba para la radiografia sin tocar.")
            c24 = t24.createTextCursor()
            c24.gotoStart(False)
            c24.goRight(5, True)
            c24.CharColor = 0x0000FF
            c24 = t24.createTextCursor()
            c24.gotoStart(False)
            c24.goRight(9, False)
            c24.goRight(6, True)
            c24.CharPosture = uno.Enum("com.sun.star.awt.FontSlant", "ITALIC")
            c24b = t24.createTextCursor()
            c24b.gotoStart(False)
            c24b.goRight(24, False)
            c24b.goRight(11, True)
            c24b.CharBackColor = 0xFFFF00
            doc24.setModified(False)
            texto24 = t24.getString()
            try:
                n_undo_a = len(doc24.getUndoManager().getElements())
            except Exception:
                n_undo_a = None
            ruta_md24 = os.path.join(TMP_DIR, "analisis-intocable.md")
            r24 = m("AnalizarProsaEn", doc24, ruta_md24)
            cursiva_ok = fondo_ok = color_ok = False
            en24 = t24.createEnumeration()
            while en24.hasMoreElements():
                p24 = en24.nextElement()
                if not p24.supportsService("com.sun.star.text.Paragraph"):
                    continue
                for run24 in p24.createEnumeration():
                    if "prueba" in run24.getString():
                        cursiva_ok = getattr(run24.CharPosture, "value", str(run24.CharPosture)) == "ITALIC"
                    if "radiografia" in run24.getString():
                        fondo_ok = run24.CharBackColor == 0xFFFF00
                    if "Texto" in run24.getString():
                        color_ok = run24.CharColor == 0x0000FF
                break
            try:
                n_undo_d = len(doc24.getUndoManager().getElements())
            except Exception:
                n_undo_d = None
            ok24 = (not doc24.isModified()) and t24.getString() == texto24 and cursiva_ok and fondo_ok and color_ok \
                and (n_undo_a is None or n_undo_a == n_undo_d) and os.path.exists(ruta_md24)
            res(ok24, "A24", "Radiografia: no modifica texto/formato (CharColor/CharPosture/CharBackColor) ni ensucia Modified/Deshacer",
                "mod=%s cursiva=%s fondo=%s color=%s undo=%r/%r" % (doc24.isModified(), cursiva_ok, fondo_ok, color_ok, n_undo_a, n_undo_d))
        finally:
            doc24.close(True)

        # ---------------- A25: Comillas en los bordes (anidadas, codigo, abiertas sin cerrar) ----------------
        doc25 = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            t25 = doc25.Text
            cur25 = t25.createTextCursor()
            paras25 = ['Ella dijo «ven "aquí" ahora» y se fue.',
                       'Usa `print("hola")` en código y di "ven".',
                       'Este discurso empieza aquí',
                       'sigue sin cerrar en este párrafo.']
            # la tercera lleva comilla inicial recta de cita abierta
            paras25[2] = '"' + paras25[2]
            for i25, p25 in enumerate(paras25):
                if i25:
                    t25.insertControlCharacter(cur25, 0, False)
                t25.insertString(cur25, p25, False)
            m("NormalizarTipografiaEn", doc25)
            txt25 = t25.getString()
            ok25 = ("«ven “aquí” ahora»" in txt25 and '`print("hola")`' in txt25 and "«ven»" in txt25
                    and '"Este discurso empieza aquí' in txt25)
            res(ok25, "A25", "Comillas: anidadas a nivel 2, codigo intacto, abiertas sin cerrar intactas",
                repr(txt25[:220]))
        finally:
            doc25.close(True)

        # ---------------- A26: Informe HTML v3 (ecos 50 por raiz + ritmo) ----------------
        doc26 = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            texto26 = ("El gato duerme junto al fuego. La niña lee un libro viejo. "
                       "El viento mueve las hojas secas. Mi abuela canta una canción dulce. "
                       "El silencio llenaba la casa oscura. El silencio pesaba sobre cada rincón. "
                       "El silencio volvía cada noche más hondo. "
                       "Durante aquellos años largos " + ("muy " * 45) + "difíciles seguimos adelante sin apenas descansar jamás.")
            doc26.Text.setString(texto26)
            ruta_md26 = os.path.join(TMP_DIR, "informe-v3.md")
            ruta_html26 = ruta_md26[:-3] + ".html"  # el nombre que abre Basic (AnalizarProsa)
            for r26p in (ruta_md26, ruta_html26):
                if os.path.exists(r26p):
                    os.remove(r26p)
            m("AnalizarProsaEn", doc26, ruta_md26)
            html26 = open(ruta_html26, encoding="utf-8").read() if os.path.exists(ruta_html26) else ""
            res(os.path.exists(ruta_html26) and "ventana de 50 palabras" in html26
                and "Ritmo sintáctico" in html26 and "silen" in html26 and "extensas" in html26,
                "A26", "Informe HTML v3: ecos ventana-50 por raiz, ritmo y oraciones extensas, documento intacto",
                "html=%d bytes" % len(html26))
        finally:
            doc26.close(True)

        # ---------------- A27: Cortar a descartes (Scrapbook con capitulo y Ctrl+Z) ----------------
        doc27 = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            t27 = doc27.Text
            cur27 = t27.createTextCursor()
            for i27, p27 in enumerate(["Capítulo uno", "Texto que sobra aquí.", "Párrafo que se queda."]):
                if i27:
                    t27.insertControlCharacter(cur27, 0, False)
                t27.insertString(cur27, p27, False)
            en27 = t27.createEnumeration()
            paras27 = []
            while en27.hasMoreElements():
                pp27 = en27.nextElement()
                if pp27.supportsService("com.sun.star.text.Paragraph"):
                    paras27.append(pp27)
            paras27[0].ParaStyleName = "Heading 1"
            vc27 = doc27.CurrentController.ViewCursor
            vc27.gotoRange(paras27[1].getStart(), False)
            vc27.gotoRange(paras27[1].getEnd(), True)
            carpeta27 = os.path.join(TMP_DIR, "descartes-test")
            r27 = py_user(ctx, "cortar_a_descartes", doc27, carpeta27)
            cont27 = open(os.path.join(carpeta27, "descartes.md"), encoding="utf-8").read()
            ok27 = r27.startswith("OK") and "Capítulo uno" in cont27 and "Texto que sobra aquí." in cont27 \
                and "Texto que sobra" not in t27.getString()
            doc27.getUndoManager().undo()
            ok27 = ok27 and "Texto que sobra" in t27.getString()
            res(ok27, "A27", "Cortar a descartes: guarda con capitulo en descartes.md, borra y Ctrl+Z lo devuelve",
                "r=%r cont=%r" % (r27[:80], cont27[:120]))
        finally:
            doc27.close(True)

        # ---------------- A28: Cierre de sprint con registro JSONL + respaldo fechado ----------------
        doc28 = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            doc28.Text.setString("Documento para la copia de respaldo del cierre de sprint.")
            ruta_doc28 = os.path.join(TMP_DIR, "doc-sprint-cierre.odt")
            doc28.storeToURL(uno.systemPathToFileUrl(ruta_doc28),
                             (lo.pv("FilterName", "writer8"), lo.pv("Overwrite", True)))
            carpeta28 = os.path.join(TMP_DIR, "sprint-cierre")
            r28 = py_user(ctx, "registrar_cierre_sprint", doc28, carpeta28, 12.5, 300)
            import json as _json28
            lineas28 = open(os.path.join(carpeta28, "sprints.jsonl"), encoding="utf-8").read().strip().splitlines()
            reg28 = _json28.loads(lineas28[-1])
            bk28 = os.listdir(os.path.join(carpeta28, "backups"))
            res(r28 == "OK" and reg28.get("palabras_netas") == 300 and reg28.get("respaldo") and len(bk28) >= 1,
                "A28", "Cierre de sprint: linea JSONL (fecha/minutos/palabras/archivo) + copia fechada en backups/",
                "reg=%r bk=%r" % (reg28, bk28))
        finally:
            doc28.close(True)

        # ---------------- A29: Paleta AQUARIUS en xcu (F3.1: valores desde aquarius_theme.json,
        # acotados al nodo AQUARIUS porque el legacy Dark Castle se conserva para reversion) ----------------
        try:
            import re as _re29
            _tema29 = json.load(open(os.path.join(PROYECTO, "mejoras", "aquarius_theme.json"), encoding="utf-8"))
            _pal29 = _tema29["palette"]
            _dec_hex29 = lambda h: int(h.lstrip("#"), 16)
            _xcu29 = open(os.path.join(lo.carpeta_user(a.perfil), "registrymodifications.xcu"), encoding="utf-8", errors="replace").read()
            _mb29 = _re29.search(r'ColorSchemes"><node oor:name="AQUARIUS"[^>]*>(.*?)</node>\s*</item>', _xcu29, _re29.S)
            _bloque_aq29 = _mb29.group(1) if _mb29 else ""
            def _seg29(clave):
                # forma replace (un nodo con hijos) o forma de item por propiedad ya reserializada por LO
                mm = _re29.search(r'oor:name="%s"[^>]*>(.*?)</node>' % clave, _bloque_aq29, _re29.S)
                if mm:
                    return mm.group(1)
                mm = _re29.search(r"ColorScheme\['AQUARIUS'\]/%s\"[^>]*>(.{0,600})" % clave, _xcu29, _re29.S)
                return mm.group(1) if mm else ""
            def _dec29(clave):
                mm = _re29.search(r'oor:name="Color"[^>]*><value>(\d+)</value>', _seg29(clave))
                return int(mm.group(1)) if mm else None
            def _bloque29(clave):
                return _seg29(clave)
            _doc29, _app29, _font29 = _dec29("DocColor"), _dec29("AppBackground"), _dec29("FontColor")
            _bnd29c = _dec29("DocBoundaries")
            _shad29 = _bloque29("Shadow")
            def _lum29(v):
                r_, g_, b_ = ((v >> 16) & 255) / 255.0, ((v >> 8) & 255) / 255.0, (v & 255) / 255.0
                f_ = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
                return 0.2126 * f_(r_) + 0.7152 * f_(g_) + 0.0722 * f_(b_)
            _ratio29 = ((_lum29(_font29) + 0.05) / (_lum29(_doc29) + 0.05)) if None not in (_doc29, _font29) else 0
            res(_doc29 == _dec_hex29(_pal29["DocColor"]) and _app29 == _dec_hex29(_pal29["AppBackground"]) and "false" in _shad29 and _bnd29c == _dec_hex29(_pal29["DocBoundaries"]) and _ratio29 >= 7.0,
                "A29", "Paleta AQUARIUS (JSON): Doc/App %s, Shadow invisible, DocBoundaries %s, FontColor ratio >= 7" % (_pal29["DocColor"], _pal29["DocBoundaries"]),
                "doc=%r app=%r bnd=%r ratio=%.2f" % (_doc29, _app29, _bnd29c, _ratio29))
        except Exception as e29:
            res(False, "A29", "Paleta AQUARIUS en xcu", repr(e29)[:160])

        # ---------------- A30: Barra estandar (segun espacio activo: nativo en word/clasico, podada en aquarius) ----------------
        try:
            import re as _re30
            sys.path.insert(0, os.path.join(PROYECTO, "mejoras"))
            import ui_guard as _ug30  # noqa: E402
            _ws30 = _ug30.cargar_estado_workspace(lo.carpeta_user(a.perfil))
            _ruta30 = os.path.join(lo.carpeta_user(a.perfil), "config", "soffice.cfg", "modules", "swriter", "toolbar", "standardbar.xml")
            if _ws30.get("workspace") == "aquarius":
                _xml30 = open(_ruta30, encoding="utf-8").read()
                _hrefs30 = _re30.findall(r'xlink:href="([^"]*)"', _xml30)
                _orden30 = [h.rsplit("Escritura.Escritura.", 1)[-1].split("?")[0] if "Escritura.Escritura." in h else h for h in _hrefs30]
                _esperado30 = ["ModoConcentracion", "SprintDeEscritura", "NormalizarTipografia", "AnalizarProsa",
                               ".uno:Save", ".uno:Undo", ".uno:Redo", ".uno:ControlCodes"]
                _seps30 = _xml30.count("toolbarseparator")
                res(_orden30 == _esperado30 and _seps30 == 1,
                    "A30", "Barra estandar podada (modo aquarius): 8 controles y 1 separador",
                    "orden=%r seps=%d" % (_orden30, _seps30))
            else:
                _no_podada30 = not _ug30.es_standardbar_podada(_ruta30, _ug30.cargar_manifest())
                res(_no_podada30,
                    "A30", "Espacio %s: standardbar nativa preservada (sin poda destructiva)" % _ws30.get("workspace"),
                    "ruta=%r existe=%s" % (_ruta30, os.path.exists(_ruta30)))
        except Exception as e30:
            res(False, "A30", "Barra estandar segun espacio activo", repr(e30)[:160])

        # ---------------- A31: Geometria limpia por defecto (sin reglas; lateral si se puede) ----------------
        doc31 = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            vs31 = doc31.CurrentController.ViewSettings
            _rulers31 = vs31.ShowRulers
            try:
                _sb31 = doc31.CurrentController.getSidebar().isVisible()
            except Exception:
                _sb31 = None
            res(_rulers31 is False and _sb31 in (False, None),
                "A31", "Geometria limpia: documento nuevo abre sin reglas (y sin lateral si aplica)",
                "ShowRulers=%r sidebar=%r" % (_rulers31, _sb31))
        finally:
            doc31.close(True)

        # ---------------- A32: Concentracion como maquina de estados (spell + persistencia + recuperacion) ----------------
        doc32 = lo.abrir_oculto(ctx, "private:factory/swriter")
        doc32b = None
        ruta_est32 = os.path.join(datos_instalados(a.perfil), "concentracion_state.json")
        RUTA_SPELL = "/org.openoffice.Office.Linguistic/SpellChecking"

        def _mostrar_barras(d_doc):
            try:
                _lm = d_doc.CurrentController.getFrame().LayoutManager
                for _u in ("private:resource/menubar/menubar", "private:resource/statusbar/statusbar"):
                    try:
                        _lm.createElement(_u)
                    except Exception:
                        pass
                    _lm.showElement(_u)
            except Exception:
                pass

        try:
            cfg32 = lo.config(ctx, RUTA_SPELL, escribir=True)
            cfg32.replaceByName("IsSpellAuto", True)
            cfg32.commitChanges()
            if os.path.exists(ruta_est32):
                os.remove(ruta_est32)
            doc32.setModified(False)
            _mostrar_barras(doc32)
            r32in = m("ConcentracionEn", doc32)
            spell_en = lo.config(ctx, RUTA_SPELL).getByName("IsSpellAuto")
            estado32 = {}
            if os.path.exists(ruta_est32):
                import json as _json32
                estado32 = _json32.load(open(ruta_est32, encoding="utf-8"))
            ok32 = bool(r32in) is True and spell_en is False and estado32.get("activa") == 1 \
                and not doc32.isModified()
            # cierre anómalo simulado: no salimos por la puerta; el estado queda persistido
            doc32.close(True)
            doc32 = None
            doc32b = lo.abrir_oculto(ctx, "private:factory/swriter")
            # Estado heredado de la sesion cerrada en concentracion: sin menu/barras y con la
            # vista de concentracion. La recuperacion debe deshacer TODO esto, no solo el corrector.
            def _vis32(d_doc, s_url):
                try:
                    return d_doc.CurrentController.getFrame().LayoutManager.isElementVisible(s_url)
                except Exception:
                    return None
            def _simular_heredada32(d_doc):
                # standardbar NO se oculta por LayoutManager: en marco invisible sus barras de
                # herramientas no se muestran ni se ocultan por LM (sonda F1.1) y tocarla asi
                # contamina WriterWindowState (A35). Su estado heredado es de configuracion y
                # se comprueba en _normal32 por config; en ventana visible lo cubre E-04.
                try:
                    _lm32 = d_doc.CurrentController.getFrame().LayoutManager
                    for _u in ("private:resource/menubar/menubar",
                               "private:resource/statusbar/statusbar"):
                        try:
                            _lm32.createElement(_u)
                        except Exception:
                            pass
                        try:
                            _lm32.hideElement(_u)
                        except Exception:
                            pass
                    _vs32 = d_doc.CurrentController.ViewSettings
                    _vs32.ShowRulers = False
                    _vs32.ShowHoriScrollBar = False
                    _vs32.HideWhitespace = True
                except Exception:
                    pass
            def _normal32(d_doc):
                # Reglas fuera a proposito: dependen de lo que hubiera al entrar (el snapshot manda).
                # standardbar por CONFIG (WriterWindowState): en marco invisible el LM no la
                # muestra nunca (sonda F1.1); su visibilidad real se mira en ventana visible (E-04).
                _vs32 = d_doc.CurrentController.ViewSettings
                try:
                    _stdcfg32 = lo.config(ctx, "/org.openoffice.Office.UI.WriterWindowState/UIElements/States") \
                        .getByName("private:resource/toolbar/standardbar").getByName("Visible")
                except Exception:
                    _stdcfg32 = None
                return (_vis32(d_doc, "private:resource/menubar/menubar") is True
                        and _stdcfg32 is True
                        and _vis32(d_doc, "private:resource/statusbar/statusbar") is True
                        and _vs32.ShowHoriScrollBar is True and _vs32.HideWhitespace is False)
            _simular_heredada32(doc32b)
            r32rec = m("ConcentracionEn", doc32b)
            spell_rec = lo.config(ctx, RUTA_SPELL).getByName("IsSpellAuto")
            ok32 = ok32 and (not bool(r32rec)) and spell_rec is True and not os.path.exists(ruta_est32) \
                and _normal32(doc32b)
            # ciclo normal completo sobre el documento nuevo
            _mostrar_barras(doc32b)
            r32in2 = m("ConcentracionEn", doc32b)
            spell_en2 = lo.config(ctx, RUTA_SPELL).getByName("IsSpellAuto")
            r32out = m("ConcentracionEn", doc32b)
            spell_sal = lo.config(ctx, RUTA_SPELL).getByName("IsSpellAuto")
            ok32 = ok32 and bool(r32in2) is True and spell_en2 is False and (not bool(r32out)) \
                and spell_sal is True and not os.path.exists(ruta_est32) and _normal32(doc32b)
            res(ok32, "A32", "Concentracion: snapshot persistido, spell off dentro, restauracion exacta y recuperacion tras cierre anomalo",
                "in=%r rec=%r ciclo=%r/%r spell=%r/%r/%r" % (r32in, r32rec, r32in2, r32out, spell_en, spell_rec, spell_sal))
        finally:
            try:
                _cfg32f = lo.config(ctx, RUTA_SPELL, escribir=True)
                _cfg32f.replaceByName("IsSpellAuto", True)
                _cfg32f.commitChanges()
            except Exception:
                pass
            if os.path.exists(ruta_est32):
                os.remove(ruta_est32)
            try:
                py_user(ctx, "detener_contador")
            except Exception:
                pass
            for _d32 in (doc32, doc32b):
                if _d32 is not None:
                    try:
                        _d32.close(True)
                    except Exception:
                        pass

        # ---------------- A49: Recuperacion huerfana comprobable (F1.1) ----------------
        # Entrar con un estado previo INCONFUNDIBLE (reglas si, scroll si, lienzo con espacios),
        # cerrar sin salir (huerfano) y exigir en la ventana siguiente: menu/standardbar/status
        # visibles, scroll y HideWhitespace restaurados, corrector original, snapshot versionado
        # y borrado solo tras verificar. Fase 2: un snapshot de version no soportada debe
        # CONSERVARSE intacto (la restauracion fallida no borra la evidencia).
        doc49a = lo.abrir_oculto(ctx, "private:factory/swriter")
        doc49b = None
        doc49c = None
        try:
            cfg49 = lo.config(ctx, RUTA_SPELL, escribir=True)
            cfg49.replaceByName("IsSpellAuto", True)
            cfg49.commitChanges()
            if os.path.exists(ruta_est32):
                os.remove(ruta_est32)
            _mostrar_barras(doc49a)
            vs49a = doc49a.CurrentController.ViewSettings
            vs49a.ShowRulers = True
            vs49a.ShowHoriScrollBar = True
            vs49a.HideWhitespace = False
            r49in = m("ConcentracionEn", doc49a)
            import json as _json49
            estado49 = _json49.load(open(ruta_est32, encoding="utf-8")) if os.path.exists(ruta_est32) else {}
            ok49 = bool(r49in) is True and estado49.get("version") == 2 \
                and estado49.get("scroll") == 1 and estado49.get("hidews") == 0 \
                and estado49.get("rulers") == 1 and estado49.get("spell") == 1
            # Cierre huerfano: el documento se cierra SIN pasar por la salida de concentracion.
            doc49a.close(True)
            doc49a = None
            doc49b = lo.abrir_oculto(ctx, "private:factory/swriter")
            _simular_heredada32(doc49b)   # misma simulacion que A32: marco heredado "en concentracion"
            r49rec = m("ConcentracionEn", doc49b)
            vs49b = doc49b.CurrentController.ViewSettings
            spell49 = lo.config(ctx, RUTA_SPELL).getByName("IsSpellAuto")
            vis49 = {u.split("/")[-1]: _vis32(doc49b, u) for u in (
                "private:resource/menubar/menubar", "private:resource/statusbar/statusbar")}
            # standardbar: en marco invisible manda la config (WriterWindowState); la
            # visibilidad por LM se exige en la sonda visible E-04.
            try:
                stdcfg49 = lo.config(ctx, "/org.openoffice.Office.UI.WriterWindowState/UIElements/States") \
                    .getByName("private:resource/toolbar/standardbar").getByName("Visible")
            except Exception:
                stdcfg49 = None
            ok49 = ok49 and (not bool(r49rec)) and spell49 is True and not os.path.exists(ruta_est32) \
                and all(v is True for v in vis49.values()) and stdcfg49 is True \
                and vs49b.ShowHoriScrollBar is True and vs49b.HideWhitespace is False \
                and vs49b.ShowRulers is True
            # Fase 2: fallo forzado (version de snapshot no soportada) -> snapshot CONSERVADO.
            doc49c = lo.abrir_oculto(ctx, "private:factory/swriter")
            _simular_heredada32(doc49c)
            with open(ruta_est32, "w", encoding="utf-8") as f49:
                f49.write('{"version":999,"activa":1,"statusbar":1,"sidebar":0,"rulers":1,'
                          '"spell":1,"scroll":1,"hidews":0,"elementos":""}')
            r49fallo = m("ConcentracionEn", doc49c)
            conservado49 = False
            if os.path.exists(ruta_est32):
                estado49b = _json49.load(open(ruta_est32, encoding="utf-8"))
                conservado49 = estado49b.get("version") == 999
            ok49 = ok49 and (not bool(r49fallo)) and conservado49
            res(ok49, "A49", "Recuperacion huerfana comprobable: menu/standardbar/status, scroll, HideWhitespace y corrector restaurados; snapshot v2 borrado solo tras verificar y conservado si la restauracion falla",
                "in=%r estado=%r rec=%r vis=%r stdcfg=%r scroll=%r hidews=%r rulers=%r spell=%r fallo=%r conservado=%s" % (
                    r49in, estado49, r49rec, vis49, stdcfg49, vs49b.ShowHoriScrollBar, vs49b.HideWhitespace,
                    vs49b.ShowRulers, spell49, r49fallo, conservado49))
        except Exception as e49:
            res(False, "A49", "Recuperacion huerfana comprobable (F1.1)", repr(e49)[:200])
        finally:
            try:
                _cfg49f = lo.config(ctx, RUTA_SPELL, escribir=True)
                _cfg49f.replaceByName("IsSpellAuto", True)
                _cfg49f.commitChanges()
            except Exception:
                pass
            if os.path.exists(ruta_est32):
                os.remove(ruta_est32)
            try:
                py_user(ctx, "detener_contador")
            except Exception:
                pass
            for _d49limp in (doc49b, doc49c):
                if _d49limp is not None:
                    # Limpieza de prueba: se devuelve a Normal a mano para no contaminar
                    # el estado del perfil (A35) al cerrar. Las aseveraciones ya se capturaron.
                    try:
                        _mostrar_barras(_d49limp)
                        _vs49c = _d49limp.CurrentController.ViewSettings
                        _vs49c.ShowHoriScrollBar = True
                        _vs49c.HideWhitespace = False
                    except Exception:
                        pass
            for _d49 in (doc49a, doc49b, doc49c):
                if _d49 is not None:
                    try:
                        _d49.close(True)
                    except Exception:
                        pass

        # ---------------- A49b (DEUDA C20): snapshot no escribible al ENTRAR => no entrar ----------------
        # Decision documentada: si EscribirEstadoConc no puede escribir el snapshot, la entrada
        # a concentracion se ABORTA con la UI visible (nada de ocultar chrome a ciegas sin foto
        # de vuelta). Fallo forzado REAL: snapshot read-only con contenido previo (en esta build
        # el Open sobre directorio/read-only puede no dar Err: por eso EscribirEstadoConc
        # verifica por relectura; el contenido previo debe quedar intacto).
        doc49d = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            import stat as _stat49d
            cfg49d = lo.config(ctx, RUTA_SPELL, escribir=True)
            cfg49d.replaceByName("IsSpellAuto", True)
            cfg49d.commitChanges()
            if os.path.isdir(ruta_est32):
                os.rmdir(ruta_est32)
            if os.path.isfile(ruta_est32):
                os.chmod(ruta_est32, _stat49d.S_IWRITE)
                os.remove(ruta_est32)
            with open(ruta_est32, "w", encoding="utf-8") as _f49d:
                _f49d.write("contenido-previo-a49b")
            os.chmod(ruta_est32, _stat49d.S_IREAD)  # <- el fallo: snapshot imposible de escribir
            _mostrar_barras(doc49d)
            log_err49d = os.path.join(datos_instalados(a.perfil), "escritura-error.log")
            _pre49d = open(log_err49d, encoding="utf-8", errors="replace").read() if os.path.exists(log_err49d) else ""
            r49d = m("ConcentracionEn", doc49d)
            spell49d = lo.config(ctx, RUTA_SPELL).getByName("IsSpellAuto")
            vis49d = {u.split("/")[-1]: _vis32(doc49d, u) for u in (
                "private:resource/menubar/menubar", "private:resource/statusbar/statusbar")}
            _post49d = open(log_err49d, encoding="utf-8", errors="replace").read() if os.path.exists(log_err49d) else ""
            _lineas49d = [l for l in _post49d[len(_pre49d):].splitlines() if "EscribirEstadoConc" in l]
            _cont49d = open(ruta_est32, encoding="utf-8", errors="replace").read() if os.path.isfile(ruta_est32) else ""
            ok49d = (not bool(r49d)) and spell49d is True and _cont49d == "contenido-previo-a49b" \
                and all(v is True for v in vis49d.values()) and bool(_lineas49d)
            res(ok49d, "A49b",
                "Snapshot de entrada no escribible: entrada abortada con UI visible, corrector intacto, snapshot previo intacto y fallo registrado",
                "r=%r spell=%r vis=%r contenido=%r log=%r" % (r49d, spell49d, vis49d, _cont49d, _lineas49d[:2]))
        except Exception as e49d:
            res(False, "A49b", "Entrada con snapshot no escribible aborta sin ocultar chrome", repr(e49d)[:200])
        finally:
            try:
                import stat as _stat49df
                if os.path.isdir(ruta_est32):
                    os.rmdir(ruta_est32)
                elif os.path.exists(ruta_est32):
                    os.chmod(ruta_est32, _stat49df.S_IWRITE)
                    os.remove(ruta_est32)
            except Exception:
                pass
            try:
                _cfg49df = lo.config(ctx, RUTA_SPELL, escribir=True)
                _cfg49df.replaceByName("IsSpellAuto", True)
                _cfg49df.commitChanges()
            except Exception:
                pass
            try:
                py_user(ctx, "detener_contador")
            except Exception:
                pass
            try:
                _mostrar_barras(doc49d)
            except Exception:
                pass
            try:
                doc49d.close(True)
            except Exception:
                pass

        # ---------------- A49c (fix round 1 DEUDA): snapshot v2 valido previo pero DISTINTO ----------------
        # La relectura debe exigir la linea EXACTA recien escrita, no solo "version":2 en la
        # releida: si el snapshot previo es un v2 valido (p. ej. BorrarEstadoConc no lo borro
        # porque Kill sobre read-only falla en silencio) y el Open descarta la escritura, la
        # relectura encuentra el v2 VIEJO. Con activa=0 la rama huerfana no consume la entrada
        # y se ejercita EscribirEstadoConc en la ruta de entrada real (RED probado en focal:
        # r=True, corrector apagado, menu oculto con el snapshot obsoleto).
        doc49e = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            import stat as _stat49e
            _prior49e = ('{"version":2,"activa":0,"statusbar":0,"sidebar":1,"rulers":0,'
                         '"spell":0,"scroll":0,"hidews":1,"elementos":"private:resource/toolbar/standardbar"}')
            cfg49e = lo.config(ctx, RUTA_SPELL, escribir=True)
            cfg49e.replaceByName("IsSpellAuto", True)
            cfg49e.commitChanges()
            if os.path.isdir(ruta_est32):
                os.rmdir(ruta_est32)
            if os.path.isfile(ruta_est32):
                os.chmod(ruta_est32, _stat49e.S_IWRITE)
                os.remove(ruta_est32)
            with open(ruta_est32, "w", encoding="utf-8", newline="\n") as _f49e:
                _f49e.write(_prior49e + "\n")
            os.chmod(ruta_est32, _stat49e.S_IREAD)  # <- la escritura no surte efecto (sonda DEUDA)
            _mostrar_barras(doc49e)
            _vs49e = doc49e.CurrentController.ViewSettings
            _vs49e.ShowRulers = True       # la entrada escribiria rulers=1/scroll=1/hidews=0 (distinto)
            _vs49e.ShowHoriScrollBar = True
            _vs49e.HideWhitespace = False
            log_err49e = os.path.join(datos_instalados(a.perfil), "escritura-error.log")
            _pre49e = open(log_err49e, encoding="utf-8", errors="replace").read() if os.path.exists(log_err49e) else ""
            r49e = m("ConcentracionEn", doc49e)
            spell49e = lo.config(ctx, RUTA_SPELL).getByName("IsSpellAuto")
            vis49e = {u.split("/")[-1]: _vis32(doc49e, u) for u in (
                "private:resource/menubar/menubar", "private:resource/statusbar/statusbar")}
            _post49e = open(log_err49e, encoding="utf-8", errors="replace").read() if os.path.exists(log_err49e) else ""
            _lineas49e = [l for l in _post49e[len(_pre49e):].splitlines() if "EscribirEstadoConc" in l]
            _cont49e = open(ruta_est32, encoding="utf-8", errors="replace").read() if os.path.isfile(ruta_est32) else ""
            ok49e = (not bool(r49e)) and spell49e is True and _cont49e.strip() == _prior49e \
                and all(v is True for v in vis49e.values()) and bool(_lineas49e)
            res(ok49e, "A49c",
                "Snapshot v2 previo valido pero distinto y escritura descartada: entrada abortada (relectura exige la linea exacta), UI visible y contenido previo intacto",
                "r=%r spell=%r vis=%r intacto=%s log=%r" % (r49e, spell49e, vis49e, _cont49e.strip() == _prior49e, _lineas49e[:2]))
        except Exception as e49e:
            res(False, "A49c", "Snapshot v2 obsoleto no se da por bueno al entrar", repr(e49e)[:200])
        finally:
            try:
                import stat as _stat49ef
                if os.path.isdir(ruta_est32):
                    os.rmdir(ruta_est32)
                elif os.path.exists(ruta_est32):
                    os.chmod(ruta_est32, _stat49ef.S_IWRITE)
                    os.remove(ruta_est32)
            except Exception:
                pass
            try:
                _cfg49ef = lo.config(ctx, RUTA_SPELL, escribir=True)
                _cfg49ef.replaceByName("IsSpellAuto", True)
                _cfg49ef.commitChanges()
            except Exception:
                pass
            try:
                py_user(ctx, "detener_contador")
            except Exception:
                pass
            try:
                _mostrar_barras(doc49e)
                _vs49ef = doc49e.CurrentController.ViewSettings
                _vs49ef.ShowHoriScrollBar = True
                _vs49ef.HideWhitespace = False
            except Exception:
                pass
            try:
                doc49e.close(True)
            except Exception:
                pass

        # ---------------- A34: Cobertura de Pulir dialogos (rayas, incisos, ..., espacios, codigo) ----------------
        doc34 = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            t34 = doc34.Text
            cur34 = t34.createTextCursor()
            paras34 = ["-Hola, ¿cómo estás?",
                       "—Hola —dijo—. ¿Bien?",
                       "Texto con--raya interna--y más.",
                       "Estaba... en silencio...  con  espacios.",
                       'Usa `print("hola")` en código.']
            for i34, p34 in enumerate(paras34):
                if i34:
                    t34.insertControlCharacter(cur34, 0, False)
                t34.insertString(cur34, p34, False)
            m("NormalizarTipografiaEn", doc34)
            txt34 = t34.getString()
            ok34 = ("—Hola, ¿cómo estás?" in txt34 and "—Hola —dijo—." in txt34
                    and "con —raya interna— y más" in txt34 and "Estaba… en silencio…" in txt34
                    and 'print("hola")' in txt34 and "  " not in txt34.replace("`print", ""))
            res(ok34, "A34", "Pulir dialogos: guion inicial, incisos, --, …, dobles espacios; codigo intacto",
                repr(txt34[:260]))
        finally:
            doc34.close(True)

        # ---------------- A35: Cabecera segun espacio activo (word Ribbon no destructivo vs aquarius 1 fila) ----------------
        doc35 = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            sys.path.insert(0, os.path.join(PROYECTO, "mejoras"))
            import ui_guard as _ug35  # noqa: E402
            _ws35 = _ug35.cargar_estado_workspace(lo.carpeta_user(a.perfil))
            _est35 = lo.config(ctx, "/org.openoffice.Office.UI.WriterWindowState/UIElements/States")
            def _st35(u, p):
                try:
                    return _est35.getByName(u).getByName(p)
                except Exception:
                    return None
            _vs35 = doc35.CurrentController.ViewSettings.ShowRulers
            if _ws35.get("workspace") == "aquarius":
                _lm35 = None
                try:
                    _lm35 = doc35.CurrentController.getFrame().LayoutManager.isElementVisible(
                        "private:resource/toolbar/textobjectbar")
                except Exception:
                    _lm35 = None
                try:
                    _sb35 = doc35.CurrentController.getSidebar().isVisible()
                except Exception:
                    _sb35 = None
                res(_st35("private:resource/toolbar/standardbar", "Visible") is True
                    and _st35("private:resource/toolbar/textobjectbar", "Visible") is False
                    and _st35("private:resource/toolbar/textobjectbar", "ContextSensitive") is False
                    and _lm35 is not True and _vs35 is False and _sb35 in (False, None),
                    "A35", "Cabecera limpia (aquarius): standardbar visible; textobjectbar oculta y NO contextual",
                    "stdV=%r txtV=%r txtCS=%r lmTxt=%r rulers=%r sidebar=%r" % (
                        _st35("private:resource/toolbar/standardbar", "Visible"),
                        _st35("private:resource/toolbar/textobjectbar", "Visible"),
                        _st35("private:resource/toolbar/textobjectbar", "ContextSensitive"),
                        _lm35, _vs35, _sb35))
            else:
                _aw35 = lo.leer(ctx, "/org.openoffice.Office.UI.ToolbarMode", "ActiveWriter")
                _wa35 = lo.config(ctx, "/org.openoffice.Office.UI.ToolbarMode/Applications/Writer").getByName("Active")
                _esp_wa = {"word": "notebookbar.ui", "word_compacto": "notebookbar_compact.ui", "clasico": "Default"}.get(_ws35.get("workspace"), "notebookbar.ui")
                res(_wa35 == _esp_wa,
                    "A35", "Espacio %s: ToolbarMode=%s activo (sin poda destructiva)" % (_ws35.get("workspace"), _esp_wa),
                    "aw=%r wa=%r" % (_aw35, _wa35))
        finally:
            doc35.close(True)

        # ---------------- A36 (F3.3): Menu Escritura agrupado en menubar.xml (ET recursivo acotado al popup Escritura) ----------------
        try:
            import xml.etree.ElementTree as _ET36
            _NS36 = "{http://openoffice.org/2001/menu}"
            _ruta36 = os.path.join(lo.carpeta_user(a.perfil), "config", "soffice.cfg", "modules", "swriter", "menubar", "menubar.xml")
            _raiz36 = _ET36.parse(_ruta36).getroot()
            _pop36 = None
            for _m36 in _raiz36.iter(_NS36 + "menu"):
                if _m36.get(_NS36 + "id") == "vnd.openoffice.org:CustomMenuEscritura":
                    _pop36 = _m36.find(_NS36 + "menupopup")
                    break
            _hojas36 = []  # (ruta, id, label) dentro del popup Escritura

            def _caminar36(pop36, ruta36):
                for _h36 in pop36:
                    if _h36.tag == _NS36 + "menuitem":
                        _hojas36.append((ruta36, _h36.get(_NS36 + "id") or "", _h36.get(_NS36 + "label") or ""))
                    elif _h36.tag == _NS36 + "menu":
                        _sub36 = _h36.find(_NS36 + "menupopup")
                        if _sub36 is not None:
                            _caminar36(_sub36, ruta36 + (_h36.get(_NS36 + "id") or "",))

            if _pop36 is not None:
                _caminar36(_pop36, ())
            _req36 = ["ModoConcentracion", "SprintDeEscritura", "NormalizarTipografia", "AnalizarProsa",
                      "ElegirTipografia", "InsertarSeparadorEscena", "RestablecerTintaAutomatica",
                      "ExportarAObsidian", "ExportarPDFParaImprimir", "VerificarRepararUI"]
            _diarias36 = _req36[:5] + ["ExportarAObsidian"]  # las 6 diarias directas en nivel 1
            _mal36 = []
            for _x36 in _req36:
                _occ36 = [(r36, lb36) for (r36, i36, lb36) in _hojas36 if ("Escritura.Escritura." + _x36 + "?") in i36]
                if len(_occ36) != 1:
                    _mal36.append("%s x%d" % (_x36, len(_occ36)))
                elif _x36 in _diarias36 and _occ36[0][0] != ():
                    _mal36.append("%s no es directa (ruta=%r)" % (_x36, _occ36[0][0]))
            _lab36 = [lb36 for (_r36, i36, lb36) in _hojas36 if "Escritura.Escritura.VerificarRepararUI?" in i36]
            if _lab36 != ["~Verificar / Reparar UI AQUARIUS…"]:
                _mal36.append("etiqueta VerificarRepararUI=%r" % (_lab36,))
            res(_pop36 is not None and not _mal36,
                "A36", "Menu Escritura agrupado: 10 requeridas x1 en el arbol, 6 diarias directas, Verificar/Reparar UI AQUARIUS",
                "mal=%r popup=%s" % (_mal36, _pop36 is not None))
        except Exception as e36:
            res(False, "A36", "Menu Escritura agrupado (menubar.xml)", repr(e36)[:160])

        # ---------------- A39: Saneo de tinta invisible (default -1, conserva cursiva/negrita, 1 solo Undo) ----------------
        doc39 = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            t39 = doc39.Text
            cur39 = t39.createTextCursor()
            for i39, p39 in enumerate(["Parrafo automatico de control.",
                                         "Texto con tinta negra directa.",
                                         "Cursiva y negrita en negro directo."]):
                if i39:
                    t39.insertControlCharacter(cur39, 0, False)
                t39.insertString(cur39, p39, False)
            enum39 = t39.createEnumeration()
            paras39 = []
            while enum39.hasMoreElements():
                paras39.append(enum39.nextElement())
            paras39[1].CharColor = 0
            paras39[2].CharColor = 0
            paras39[2].CharPosture = 2  # ITALIC
            paras39[2].CharWeight = 150.0  # BOLD
            fam39 = doc39.StyleFamilies.getByName("ParagraphStyles")
            est39 = fam39.getByName("Standard")
            est39.CharColor = 0

            def _auto39(obj):
                try:
                    if obj.CharColor == -1:
                        return True
                except Exception:
                    pass
                try:
                    return "DEFAULT" in str(obj.getPropertyState("CharColor"))
                except Exception:
                    return False

            informe39 = py_user(ctx, "restablecer_tinta_automatica", doc39)
            ok39 = (_auto39(paras39[0]) and _auto39(paras39[1]) and _auto39(paras39[2])
                    and "ITALIC" in str(paras39[2].CharPosture) and float(paras39[2].CharWeight) == 150.0
                    and _auto39(est39) and isinstance(informe39, str) and "porciones" in informe39)
            doc39.getUndoManager().undo()
            # 1 solo Ctrl+Z revierte las porciones; los estilos NO entran en la pila de Deshacer de Writer
            # (limite empirico de esta build: est_tras_undo queda en Automatico, se documenta en el detalle).
            ok39 = ok39 and paras39[1].CharColor == 0 and paras39[2].CharColor == 0
            res(ok39, "A39", "Tinta invisible saneada a Automatico (porciones y estilo oscuro), cursiva/negrita intactas y 1 solo Ctrl+Z revierte las porciones",
                "informe=%r p1color=%r p2color=%r est_tras_undo=%r" % (informe39, paras39[1].CharColor, paras39[2].CharColor, est39.CharColor))
        finally:
            doc39.close(True)

        # ---------------- A41: Limpieza de colores del tema tambien en encabezado y nota al pie (v3.5) ----------------
        # F3.2: ademas, Dark Castle legacy (#FFD580) y AQUARIUS directos (#D8E6E8 cuerpo, #7DD3C7 titulo)
        # en el cuerpo limpian a Automatico por la misma ruta (limpiar_colores_tema_doc, PDF/EPUB),
        # y un color ajeno directo (#123456) permanece intacto.
        doc41 = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            AMBAR = 0xFFD580
            AQ_CUERPO = 0xD8E6E8
            AQ_TITULO = 0x7DD3C7
            AJENO = 0x123456
            doc41.Text.setString("Cuerpo de control.")
            def _anadir41(texto41, color41):
                cur41 = doc41.Text.createTextCursor()
                cur41.gotoEnd(False)
                doc41.Text.insertControlCharacter(cur41, 0, False)
                cur41.gotoEnd(False)
                doc41.Text.insertString(cur41, texto41, False)
                sel41 = doc41.Text.createTextCursor()
                sel41.gotoEnd(False)
                sel41.gotoStartOfParagraph(True)
                sel41.CharColor = color41
            _anadir41("Color aquarius cuerpo", AQ_CUERPO)
            _anadir41("Color aquarius titulo", AQ_TITULO)
            _anadir41("Color ajeno", AJENO)
            _anadir41("Color legacy ambar", AMBAR)
            paras41 = []
            en41 = doc41.Text.createEnumeration()
            while en41.hasMoreElements():
                paras41.append(en41.nextElement())
            # paras41[0]=control, [1]=AQUARIUS cuerpo, [2]=AQUARIUS titulo, [3]=ajeno, [4]=legacy ambar
            pag41 = doc41.StyleFamilies.getByName("PageStyles").getByName("Standard")
            pag41.HeaderIsOn = True
            cab41 = pag41.HeaderText
            cab41.setString("Cabecera ambar")
            cc41 = cab41.createTextCursor()
            cc41.gotoStart(False)
            cc41.gotoEnd(True)
            cc41.CharColor = AMBAR
            nota41 = doc41.createInstance("com.sun.star.text.Footnote")
            cfin41 = doc41.Text.createTextCursor()
            cfin41.gotoEnd(False)
            doc41.Text.insertTextContent(cfin41, nota41, False)
            nota41.setString("Nota ambar")
            cn41 = nota41.createTextCursor()
            cn41.gotoStart(False)
            cn41.gotoEnd(True)
            cn41.CharColor = AMBAR
            n41 = py_user(ctx, "limpiar_colores_tema_doc", doc41)

            def _color41(texto):
                cols = []
                en = texto.createEnumeration()
                while en.hasMoreElements():
                    pr = en.nextElement()
                    sb = pr.createEnumeration()
                    while sb.hasMoreElements():
                        cols.append(sb.nextElement().CharColor)
                return cols
            c_cab, c_nota = _color41(pag41.HeaderText), _color41(nota41)
            cols41 = [p.CharColor for p in paras41]
            # DEUDA C-A41: los colores limpiados quedan en Automatico (-1) EXPLICITO
            # (no solo "el hex del tema ya no esta"): cuerpo AQUARIUS/legacy y cabecera/nota.
            ok41 = (AMBAR not in c_cab and AMBAR not in c_nota and int(n41) >= 2
                    and AQ_CUERPO not in cols41 and AQ_TITULO not in cols41
                    and AMBAR not in cols41 and cols41[3] == AJENO
                    and cols41[1] == -1 and cols41[2] == -1 and cols41[4] == -1
                    and all(c == -1 for c in c_cab) and all(c == -1 for c in c_nota))
            res(ok41,
                "A41", "Limpieza de colores del tema alcanza encabezado y nota al pie (PDF/EPUB limpios); legacy+AQUARIUS directos limpian y el color ajeno permanece",
                "cambios=%r cabecera=%r nota=%r cuerpo=%r" % (n41, c_cab, c_nota, cols41))
        except Exception as e41:
            res(False, "A41", "Limpieza de colores en encabezado y nota", repr(e41)[:200])
        finally:
            doc41.close(True)

        # ---------------- A42: El postprocesador Obsidian no toca bloques de codigo (v3.5) ----------------
        try:
            md42 = ("Ver \\[\\[Nota\\]\\] aqui.\n\n"
                    "```python\nx = \"\\[\\[literal\\]\\]\"  # a -- b\n\n\n\nfin = 1   \n```\n\n"
                    "Texto final.\n")
            out42 = py_user(ctx, "postprocesar_md_obsidian", md42)
            bloque42 = "```python\nx = \"\\[\\[literal\\]\\]\"  # a -- b\n\n\n\nfin = 1   \n```"
            res(bloque42 in out42 and "Ver [[Nota]] aqui." in out42,
                "A42", "Postprocesador Obsidian: wikienlace de prosa restaurado y bloque de codigo literal intacto",
                repr(out42)[:240])
        except Exception as e42:
            res(False, "A42", "Postprocesador Obsidian con bloques de codigo", repr(e42)[:200])

        # ---------------- A43: El normalizador RAE respeta el codigo en linea (v3.5) ----------------
        doc43 = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            t43 = doc43.Text
            c43 = t43.createTextCursor()
            t43.insertString(c43, 'Dijo "hola" y se fue...', False)
            t43.insertControlCharacter(c43, 0, False)
            t43.insertString(c43, 'Usa ', False)
            c43.CharFontName = "Consolas"
            t43.insertString(c43, 'git log -- "x"...', False)
            en43 = t43.createEnumeration()
            ps43 = []
            while en43.hasMoreElements():
                ps43.append(en43.nextElement())
            antes43 = ps43[1].getString()
            py_user(ctx, "normalizar_tipografia_doc", doc43)
            en43 = t43.createEnumeration()
            ps43 = []
            while en43.hasMoreElements():
                ps43.append(en43.nextElement())
            p0, p1 = ps43[0].getString(), ps43[1].getString()
            res(p1 == antes43 and p0 != 'Dijo "hola" y se fue...',
                "A43", "Normalizador RAE: corrige la prosa pero deja literal el parrafo con codigo en linea",
                "prosa=%r codigo=%r" % (p0, p1))
        except Exception as e43:
            res(False, "A43", "Normalizador con codigo en linea", repr(e43)[:200])
        finally:
            doc43.close(True)

        # ---------------- A44: Notas al pie multilinea de Obsidian (v3.6, H2) ----------------
        try:
            nota44 = os.path.join(TMP_DIR, "nota44.md")
            md44 = ("Texto con dos notas[^a] y otra[^b].\n\n"
                    "[^a]: Primera linea de la nota.\n"
                    "    Segunda linea indentada.\n\n"
                    "    Segundo parrafo de la misma nota.\n\n"
                    "[^b]: Nota corta\n"
                    "que sigue en linea perezosa.\n\n"
                    "Parrafo final fuera de las notas.\n")
            with open(nota44, "w", encoding="utf-8", newline="\n") as f44:
                f44.write(md44)
            v44a = os.path.join(TMP_DIR, "nota44_v1.md")
            v44b = os.path.join(TMP_DIR, "nota44_v2.md")
            d44 = py_user(ctx, "abrir_markdown_obsidian", nota44, True, TMP_DIR)
            try:
                e44a = m("ExportarMarkdown", d44, v44a)
            finally:
                d44.close(True)
            d44b = py_user(ctx, "abrir_markdown_obsidian", v44a, True, TMP_DIR)
            try:
                e44b = m("ExportarMarkdown", d44b, v44b)
            finally:
                d44b.close(True)
            t44a = open(v44a, encoding="utf-8").read() if os.path.exists(v44a) else ""
            t44b = open(v44b, encoding="utf-8").read() if os.path.exists(v44b) else ""
            esperados44 = ["[^a]: Primera linea de la nota.\n    Segunda linea indentada.\n\n    Segundo parrafo de la misma nota.",
                           "[^b]: Nota corta\nque sigue en linea perezosa.",
                           "\n\nParrafo final fuera de las notas."]
            faltan44 = [x for x in esperados44 if x not in t44a]
            res(e44a == "" and e44b == "" and not faltan44 and t44a == t44b,
                "A44", "Puente Obsidian: notas al pie multilinea (indentadas, 2 parrafos y perezosa) estables en 2 vueltas",
                "faltan=%r v1==v2:%s v1=%r" % (faltan44, t44a == t44b, t44a[:300]))
        except Exception as e44:
            res(False, "A44", "Notas al pie multilinea", repr(e44)[:200])

        # ---------------- A45: Lenguajes de bloques de codigo anclados al bloque (v3.6, H10) ----------------
        try:
            # El usuario inserto en Writer un bloque nuevo ANTES de los dos originales (python, js).
            exp45 = ("Intro.\n\n```\nbloque nuevo\n```\n\nMedio.\n\n```\nx = 1\n```\n\n```\nlet y = 2;\n```\n\n"
                     "````\n```\nliteral \\#no\n```\n````\n\nFinal \\#etiqueta\n")
            meta45 = {"langs": ["python", "js", ""], "langs_firmas": ["x = 1", "let y = 2;", "```"]}
            import json as _json45
            out45 = py_user(ctx, "postprocesar_md_obsidian_json", exp45, _json45.dumps(meta45))
            ok45 = ("```\nbloque nuevo\n```" in out45 and "```python\nx = 1\n```" in out45
                    and "```js\nlet y = 2;\n```" in out45 and "literal \\#no" in out45
                    and "Final #etiqueta" in out45)
            # Documento antiguo (sin firmas) con distinto numero de bloques: no se reasigna nada a ciegas.
            out45b = py_user(ctx, "postprocesar_md_obsidian_json", exp45, _json45.dumps({"langs": ["python", "js"]}))
            ok45b = "```python" not in out45b and "```js" not in out45b
            res(ok45 and ok45b, "A45",
                "Lenguajes de bloques cercados anclados por contenido; sin firmas y con otro conteo no se reasignan",
                "ok=%s/%s out=%r" % (ok45, ok45b, out45[:260]))
        except Exception as e45:
            res(False, "A45", "Lenguajes de bloques cercados", repr(e45)[:200])

        # ---------------- A46: Informe HTML conserva titulos y escenas del documento (v3.6) ----------------
        doc46 = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            t46 = doc46.Text
            c46 = t46.createTextCursor()
            for estilo46, txt46 in (("Heading 1", "Capitulo uno"), ("Text body", "La puerta se abrio sola en la noche fria."),
                                    ("Text body", "* * *"), ("Text body", "Nadie dijo nada durante largo rato."),
                                    ("Heading 1", "Capitulo dos"), ("Text body", "Amanecio con lluvia sobre el puerto.")):
                c46.ParaStyleName = estilo46
                t46.insertString(c46, txt46, False)
                t46.insertControlCharacter(c46, 0, False)
            ruta46 = os.path.join(TMP_DIR, "prosa46.md")
            r46 = py_user(ctx, "analizar_prosa_doc", doc46, ruta46)
            html46 = open(ruta46[:-3] + ".html", encoding="utf-8").read() if os.path.exists(ruta46[:-3] + ".html") else ""
            res("2 título(s)" in r46 and "2 título(s)" in html46 and "3 escena(s)" in html46, "A46",
                "Radiografia: el informe HTML repite la estructura real (titulos/escenas), no la de un texto plano",
                "msg=%r html_tiene_2tit=%s" % (r46[:200], "2 título(s)" in html46))
        except Exception as e46:
            res(False, "A46", "Informe HTML con estructura", repr(e46)[:200])
        finally:
            doc46.close(True)

        # ---------------- A47: Inmersivo por ventana (v3.6, E-03) ----------------
        d47a = lo.abrir_oculto(ctx, "private:factory/swriter")
        d47b = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            r47a = m("InmersivoEn", d47a)
            r47b = m("InmersivoEn", d47b)       # otra ventana: debe ENTRAR, no salir
            hw47b = d47b.CurrentController.ViewSettings.HideWhitespace
            r47a2 = m("InmersivoEn", d47a)      # sale A
            r47b2 = m("InmersivoEn", d47b)      # sale B
            hw_fin = (d47a.CurrentController.ViewSettings.HideWhitespace, d47b.CurrentController.ViewSettings.HideWhitespace)
            res(bool(r47a) and bool(r47b) and hw47b and not bool(r47a2) and not bool(r47b2) and hw_fin == (False, False),
                "A47", "Inmersivo independiente por ventana (entrar en B con A activo no sale de nada)",
                "a=%r b=%r hwB=%r a2=%r b2=%r fin=%r" % (r47a, r47b, hw47b, r47a2, r47b2, hw_fin))
        except Exception as e47:
            res(False, "A47", "Inmersivo por ventana", repr(e47)[:200])
        finally:
            try:
                py_user(ctx, "detener_contador")
            except Exception:
                pass
            for _d47 in (d47a, d47b):
                try:
                    _d47.close(True)
                except Exception:
                    pass
            if os.path.exists(ruta_est32):
                os.remove(ruta_est32)

        # ---------------- A48: Corrector restaurado con dos ventanas en concentracion (v3.6) ----------------
        d48a = lo.abrir_oculto(ctx, "private:factory/swriter")
        d48b = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            cfg48 = lo.config(ctx, RUTA_SPELL, escribir=True)
            cfg48.replaceByName("IsSpellAuto", True)
            cfg48.commitChanges()
            if os.path.exists(ruta_est32):
                os.remove(ruta_est32)
            for _d in (d48a, d48b):
                _mostrar_barras(_d)
            seq48 = [m("ConcentracionEn", d48a), m("ConcentracionEn", d48b)]
            spell_dentro = lo.config(ctx, RUTA_SPELL).getByName("IsSpellAuto")
            seq48.append(m("ConcentracionEn", d48a))   # sale A primero (B sigue en concentracion)
            spell_medio = lo.config(ctx, RUTA_SPELL).getByName("IsSpellAuto")
            json_medio = os.path.exists(ruta_est32)
            seq48.append(m("ConcentracionEn", d48b))   # sale B: ultimo
            spell_fin = lo.config(ctx, RUTA_SPELL).getByName("IsSpellAuto")
            res([bool(x) for x in seq48] == [True, True, False, False] and spell_dentro is False
                and spell_medio is False and json_medio and spell_fin is True and not os.path.exists(ruta_est32),
                "A48", "Concentracion en 2 ventanas: el corrector sigue apagado mientras quede una y vuelve al salir la ultima",
                "seq=%r spell dentro/medio/fin=%r/%r/%r json_medio=%r" % (seq48, spell_dentro, spell_medio, spell_fin, json_medio))
        except Exception as e48:
            res(False, "A48", "Concentracion en dos ventanas", repr(e48)[:200])
        finally:
            try:
                _cfg48f = lo.config(ctx, RUTA_SPELL, escribir=True)
                _cfg48f.replaceByName("IsSpellAuto", True)
                _cfg48f.commitChanges()
            except Exception:
                pass
            try:
                py_user(ctx, "detener_contador")
            except Exception:
                pass
            for _d48 in (d48a, d48b):
                try:
                    _d48.close(True)
                except Exception:
                    pass
            if os.path.exists(ruta_est32):
                os.remove(ruta_est32)

        # ---------------- A50-A55: Suite UNO Powerhouse v2 (dialogos, auditor nav, snapshots, AO3/MD, geometria, TTS) ----------------
        doc50 = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            t50 = doc50.Text
            c50 = t50.createTextCursor()
            t50.insertString(c50, 'Ella dijo "hola mundo"...', False)
            t50.insertControlCharacter(c50, 0, False)
            t50.insertString(c50, "Segundo parrafo con ", False)
            c50.CharPosture = uno.Enum("com.sun.star.awt.FontSlant", "ITALIC")
            t50.insertString(c50, "cursiva", False)
            c50.CharPosture = uno.Enum("com.sun.star.awt.FontSlant", "NONE")
            t50.insertString(c50, " intacta.", False)

            r50 = py_user(ctx, "pulir_dialogos_doc", doc50, "angulares")
            txt50 = t50.getString()
            doc50.getUndoManager().undo()
            txt50_undo = t50.getString()
            res("«hola mundo»…" in txt50 and '"hola mundo"...' in txt50_undo and "angulares" in r50,
                "A50", "Powerhouse pulir_dialogos_doc (angulares) + 1 Ctrl+Z", (r50, txt50[:60]))

            doc50.setModified(False)
            r51 = py_user(ctx, "ir_a_hallazgo_doc", doc50, 1, 0, 7)
            sel51 = doc50.getCurrentController().getViewCursor().getString()
            res(r51 == "OK" and sel51 == "Segundo" and not doc50.isModified(),
                "A51", "Powerhouse ir_a_hallazgo_doc navega sin modificar el documento", (r51, sel51, doc50.isModified()))

            r52a = py_user(ctx, "guardar_snapshot_doc", doc50, TMP_DIR, "v1", False)
            r52b = py_user(ctx, "guardar_snapshot_doc", doc50, TMP_DIR, "v2", False)
            res("Snapshot guardado" in r52a and "Δ" in r52b,
                "A52", "Powerhouse guardar_snapshot_doc crea snapshots y calcula diff", (r52a, r52b))

            ao3_p = os.path.join(TMP_DIR, "powerhouse-ao3.html")
            md_p = os.path.join(TMP_DIR, "powerhouse-clean.md")
            r53a = py_user(ctx, "exportar_editorial_doc", doc50, "ao3_html", ao3_p)
            r53b = py_user(ctx, "exportar_editorial_doc", doc50, "markdown", md_p)
            ao3_txt = open(ao3_p, encoding="utf-8").read() if os.path.exists(ao3_p) else ""
            md_txt = open(md_p, encoding="utf-8").read() if os.path.exists(md_p) else ""
            res("<em>cursiva</em>" in ao3_txt and "style=" not in ao3_txt and "*cursiva*" in md_txt,
                "A53", "Powerhouse exportar_editorial_doc (AO3 HTML limpio + Markdown)", (r53a, r53b))

            r54 = py_user(ctx, "aplicar_geometria_pagina", doc50, "manuscrito_editorial")
            pg54 = doc50.StyleFamilies.getByName("PageStyles").getByName("Standard")
            res("Manuscrito" in r54 and abs(pg54.LeftMargin - 3250) <= 5,
                "A54", "Powerhouse aplicar_geometria_pagina (Manuscrito 65-72 ch)", (r54, pg54.LeftMargin))

            r55 = py_user(ctx, "leer_en_voz_toggle", doc50, True, "Prueba corta de voz.")
            res("SIMULADO" in r55, "A55", "Powerhouse leer_en_voz_toggle(simular=True) degrada limpio", r55)
        except Exception as e50:
            res(False, "A50-55", "Suite UNO Powerhouse v2", repr(e50)[:200])
        finally:
            try:
                doc50.close(True)
            except Exception:
                pass

        # ---------------- A56: conteo real en espanol y +N hoy (F2) ----------------
        import json as _json56
        import time as _t56
        doc56 = lo.abrir_oculto(ctx, "private:factory/swriter")
        tmp56 = os.path.join(TMP_DIR, "f2-conteo")
        os.makedirs(tmp56, exist_ok=True)
        ruta_json56 = os.path.join(tmp56, "contador-metricas.json")
        ruta_met56 = os.path.join(tmp56, "contador-metrica.txt")
        ruta_hoy56 = os.path.join(tmp56, "progreso-hoy.json")
        for _r56 in (ruta_json56, ruta_hoy56):
            try:
                os.remove(_r56)
            except OSError:
                pass
        with open(ruta_met56, "w", encoding="utf-8") as f56:
            f56.write("palabras")

        def _leer_crudo56():
            try:
                with open(ruta_json56, encoding="utf-8") as f:
                    return _json56.load(f)
            except (OSError, ValueError):
                return {}

        def _leer56(cumple=None, ts_previo=None, limite=4.0):
            # Espera por condición, no por reloj: el trailing-edge del contador emite
            # a +0.45 s y luego hace UNO + E/S de progreso (30–150 ms medidos, más
            # bajo la carga de la suite). Un sleep fijo de 0.55 s dejaba <=100 ms de
            # margen y A56 fallaba de forma intermitente leyendo la emisión anterior.
            # Se exige una emisión NUEVA (ts mayor) que cumpla el predicado; si no
            # llega en `limite`, se devuelve la última lectura para que el caso falle
            # con su valor real.
            fin = _t56.time() + limite
            d = {}
            while True:
                d = _leer_crudo56()
                nueva = ts_previo is None or int(d.get("ts", 0) or 0) > ts_previo
                if d and nueva and (cumple is None or cumple(d)):
                    return d
                if _t56.time() >= fin:
                    return d
                _t56.sleep(0.05)

        def _caso56(texto, seleccionar_todo=False, cumple=None):
            ts_previo = int(_leer_crudo56().get("ts", 0) or 0)
            doc56.Text.setString(texto)
            if seleccionar_todo:
                vc = doc56.CurrentController.getViewCursor()
                vc.gotoStart(False)
                vc.gotoEnd(True)
            return _leer56(cumple, ts_previo)

        ok56 = True
        det56 = []
        r_ini56 = None
        try:
            # Texto previo ANTES de arrancar el contador: no debe sumarse a hoy.
            doc56.Text.setString("palabras que ya estaban antes de abrir el contador")
            r_ini56 = py_user(ctx, "iniciar_contador", doc56, ruta_json56, ruta_met56, False)
            d56 = _leer56(lambda d: "palabras_hoy" in d)
            ok56 = ok56 and d56.get("palabras_hoy") == 0
            det56.append(("previo", d56.get("palabras_hoy")))

            casos56 = [
                ("vacio", "", False, 0, 0),
                ("tildes", "canción niño árbol pingüino", False, 4, 0),
                ("comillas", 'dijo "hola mundo" y se fue', False, 6, 0),
                ("guiones", "bien-estar ex-alumno -- raya", False, 4, 0),
                ("saltos", "uno\n\n\ntres\ncuatro", False, 3, 0),
                ("pegado", " ".join(["palabra%d" % i for i in range(1000)]), False, 1000, 0),
                ("seleccion", "uno dos tres cuatro", True, 4, 4),
            ]
            for nombre, txt, sel_todo, esp_pal, esp_sel in casos56:
                # Los esperados de casos consecutivos difieren, así que una emisión
                # vieja nunca satisface el predicado del caso siguiente.
                d = _caso56(txt, sel_todo, lambda d, p=esp_pal, s=esp_sel:
                            d.get("palabras") == p and d.get("sel_palabras", 0) == s)
                if d.get("palabras") != esp_pal or d.get("sel_palabras", 0) != esp_sel:
                    ok56 = False
                    det56.append((nombre, d.get("palabras"), d.get("sel_palabras")))
            # Borrar todo no deja negativos; luego texto nuevo suma.
            d56b = _caso56("", cumple=lambda d: d.get("palabras") == 0)
            ok56 = ok56 and d56b.get("palabras") == 0 and d56b.get("palabras_hoy", -1) >= 0
            d56c = _caso56("cinco palabras nuevas para hoy", cumple=lambda d: d.get("palabras") == 5)
            hoy_final = d56c.get("palabras_hoy")
            ok56 = ok56 and hoy_final == 5
            py_user(ctx, "detener_contador")
            # Reabrir el contador: el acumulado del dia persiste y el texto existente no se suma.
            doc56.Text.setString("texto existente al reabrir")
            ts_reabrir56 = int(_leer_crudo56().get("ts", 0) or 0)
            py_user(ctx, "iniciar_contador", doc56, ruta_json56, ruta_met56, False)
            d56d = _leer56(lambda d: d.get("palabras") == 4, ts_reabrir56)
            ok56 = ok56 and d56d.get("palabras_hoy") == hoy_final
            det56.append(("tras_reabrir", hoy_final, d56d.get("palabras_hoy")))
        finally:
            py_user(ctx, "detener_contador")
            doc56.close(True)
        res(ok56 and r_ini56 == "OK", "A56",
            "Conteo real: vacio/tildes/comillas/guiones/saltos/pegado/seleccion y +N hoy persistente, sin negativos ni texto previo",
            det56)

        # ---------------- A57: delta pendiente no cambia de documento al retarget ----------------
        import time as _t57
        doc57a = lo.abrir_oculto(ctx, "private:factory/swriter")
        doc57b = lo.abrir_oculto(ctx, "private:factory/swriter")
        tmp57 = os.path.join(TMP_DIR, "f2-retarget")
        os.makedirs(tmp57, exist_ok=True)
        ruta57j = os.path.join(tmp57, "contador-metricas.json")
        ruta57m = os.path.join(tmp57, "contador-metrica.txt")
        ruta57h = os.path.join(tmp57, "progreso-hoy.json")
        ruta57s = os.path.join(tmp57, "sesiones-escritura.jsonl")
        for _p57 in (ruta57j, ruta57h, ruta57s):
            try:
                os.remove(_p57)
            except OSError:
                pass
        with open(ruta57m, "w", encoding="utf-8") as f:
            f.write("palabras")
        ok57 = False
        det57 = ""
        try:
            doc57b.Text.setString("texto previo que no debe sumar al abrir el segundo documento")
            r57 = py_user(ctx, "iniciar_contador", doc57a, ruta57j, ruta57m, False)
            doc57a.Text.setString("base")
            _t57.sleep(0.55)
            doc57a.Text.setString("base nuevo")
            ret57 = py_user(ctx, "retarget_contador", doc57b)
            _t57.sleep(0.60)
            with open(ruta57j, encoding="utf-8") as f:
                datos57 = json.load(f)
            ok57 = (r57 == "OK" and ret57 is True
                    and datos57.get("documento") == getattr(doc57b, "Title", "")
                    and datos57.get("palabras_hoy") == 2)
            det57 = "retarget=%s esperado_hoy=2 real=%r doc=%r" % (
                ret57, datos57.get("palabras_hoy"), datos57.get("documento"))
        except Exception as e57:
            det57 = repr(e57)[:180]
        finally:
            py_user(ctx, "detener_contador")
            for _d57 in (doc57a, doc57b):
                try:
                    _d57.close(True)
                except Exception:
                    pass
        res(ok57, "A57", "Edición pendiente de A se guarda antes de retarget a B; texto previo de B no suma", det57)

        # ---------------- A58: disposing persiste el último total capturado pese al throttle ----------------
        doc58 = lo.abrir_oculto(ctx, "private:factory/swriter")
        tmp58 = os.path.join(TMP_DIR, "f2-dispose")
        os.makedirs(tmp58, exist_ok=True)
        ruta58j = os.path.join(tmp58, "contador-metricas.json")
        ruta58m = os.path.join(tmp58, "contador-metrica.txt")
        ruta58h = os.path.join(tmp58, "progreso-hoy.json")
        ruta58s = os.path.join(tmp58, "sesiones-escritura.jsonl")
        for _p58 in (ruta58j, ruta58h, ruta58s):
            try:
                os.remove(_p58)
            except OSError:
                pass
        with open(ruta58m, "w", encoding="utf-8") as f:
            f.write("palabras")
        ok58 = False
        det58 = ""
        doc58b = None
        try:
            r58 = py_user(ctx, "iniciar_contador", doc58, ruta58j, ruta58m, False)
            doc58.Text.setString("inicio")
            _t57.sleep(0.55)
            doc58.Text.setString("inicio final")
            # Espera por el resultado observado, no por una demora fija: el contador debe
            # recibir la edición antes de cerrar el documento y dejarla persistida.
            _fin58 = _t57.time() + 3.0
            datos58 = {}
            while _t57.time() < _fin58:
                try:
                    with open(ruta58j, encoding="utf-8") as f:
                        datos58 = json.load(f)
                    if datos58.get("palabras") == 2 and datos58.get("palabras_hoy") == 2:
                        break
                except Exception:
                    pass
                _t57.sleep(0.05)
            doc58.close(True)
            doc58b = lo.abrir_oculto(ctx, "private:factory/swriter")
            doc58b.Text.setString("texto previo existente en el archivo")
            r58b = py_user(ctx, "iniciar_contador", doc58b, ruta58j, ruta58m, False)
            with open(ruta58j, encoding="utf-8") as f:
                datos58b = json.load(f)
            ok58 = (r58 == "OK" and r58b == "OK" and datos58.get("palabras_hoy") == 2
                    and datos58b.get("palabras_hoy") == 2)
            det58 = "antes_cierre=%r tras_reabrir_con_texto_previo=%r" % (
                datos58.get("palabras_hoy"), datos58b.get("palabras_hoy"))
        except Exception as e58:
            det58 = repr(e58)[:180]
        finally:
            py_user(ctx, "detener_contador")
            for _d58 in (doc58, doc58b):
                try:
                    if _d58 is not None:
                        _d58.close(True)
                except Exception:
                    pass
        res(ok58, "A58", "El progreso diario sobrevive al cierre y reapertura del documento sin contar texto previo", det58)

        # ---------------- A59: hash de sincronización Google Docs completo (F0.1) ----------------
        # Usa la función real del motor del repo (no exportada a Basic): cada edición
        # debe cambiar el hash; recalcular sin cambios y deshacer un formato deben
        # dejarlo igual (porciones partidas con los mismos atributos no cuentan).
        sys.path.insert(0, os.path.join(PROYECTO, "mejoras"))
        import motor_escritura as _me59
        doc59 = lo.abrir_oculto(ctx, "private:factory/swriter")
        det59 = []
        ok59 = False
        try:
            txt59 = doc59.Text
            txt59.setString("Párrafo con nota al pie y texto de prueba.")
            fn59 = doc59.createInstance("com.sun.star.text.Footnote")
            txt59.insertTextContent(txt59.getEnd(), fn59, False)
            fn59.setString("Nota original.")
            p59 = txt59.createEnumeration().nextElement()

            def _rango59(a, b):
                c = txt59.createTextCursorByRange(p59.getStart())
                c.goRight(a, False)
                c.goRight(b - a, True)
                return c

            def _h59():
                return _me59._sha256_contenido_doc(doc59)

            previo = _h59()
            det59.append(("estable", _h59() == previo))
            pasos59 = [
                ("nota_al_pie", lambda: fn59.setString("Nota CAMBIADA.")),
                ("alineacion", lambda: setattr(p59, "ParaAdjust", 3)),
                ("estilo_parrafo", lambda: setattr(p59, "ParaStyleName", "Quotations")),
                ("subrayado", lambda: setattr(_rango59(0, 8), "CharUnderline", 1)),
                ("tachado", lambda: setattr(_rango59(9, 12), "CharStrikeout", 1)),
                ("negrita", lambda: setattr(_rango59(13, 17), "CharWeight", 150.0)),
                ("cursiva", lambda: setattr(_rango59(18, 20), "CharPosture",
                                            uno.Enum("com.sun.star.awt.FontSlant", "ITALIC"))),
                ("enlace", lambda: setattr(_rango59(21, 26), "HyperLinkURL", "https://example.com")),
                ("parrafo_vacio", lambda: txt59.insertControlCharacter(txt59.getEnd(), 0, False)),
                ("texto", lambda: txt59.insertString(txt59.getEnd(), "más", False)),
            ]
            for nombre59, accion59 in pasos59:
                accion59()
                nuevo = _h59()
                det59.append((nombre59, nuevo != previo))
                previo = nuevo
            # Negrita y vuelta atrás: las porciones partidas con iguales atributos no cambian el hash.
            r59 = _rango59(2, 6)
            r59.CharWeight = 150.0
            r59.CharWeight = 100.0
            det59.append(("porciones_canonicas", _h59() == previo))
            ok59 = all(v for _n, v in det59)
        except Exception as e59:
            det59.append(("excepcion", repr(e59)[:160]))
        finally:
            doc59.close(True)
        res(ok59, "A59",
            "Hash de sync Google Docs: nota al pie, alineación, estilo, subrayado/tachado, negrita/cursiva/enlace, "
            "párrafo vacío y texto lo cambian; estable y canónico ante porciones partidas",
            [d for d in det59 if d[1] is not True])

    print("Resumen avanzadas: %d FAIL" % fallos)
    return fallos


if __name__ == "__main__":
    sys.exit(main())
