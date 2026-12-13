# -*- coding: utf-8 -*-
r"""Pruebas del ciclo de vida de temporales Obsidian (F1.3) sobre el perfil clon.

Uso (Python de LibreOffice):
  D:\LibreOffice\program\python.exe herramientas\probar_temporales.py [--perfil clon] [--pipe lotemporales]

Valida:
  T01 (a) Temporal en uso: la nota abre bien y su temporal NO se borra mientras el documento está abierto.
  T02 (b) Cierre normal: al cerrar el documento, el temporal desaparece y no queda listener registrado.
  T03 (d) Restos antiguos sin documento abierto: el janitor los limpia (y es idempotente).
  T04 (c) Excepciones: fuente inexistente y fallo tras cargar no dejan temporales ni listeners;
          el documento abierto por un fallo posterior no pierde su temporal en silencio (queda registrado).
  T05 (e) El janitor nunca borra el temporal de un componente UNO actualmente abierto.
  T06     Ida/vuelta Markdown mínima con el temporal vivo y 0 temporales nuevos tras cerrar.
  T07 (C1) OnPrepareUnload (pre-cierre, puede abortar) NO borra ni desregistra; OnClose sí.
  T08 (C6) Fallo de carga tras crear el temporal: propaga y no deja resto ni registro.
  T09 (C5) El janitor de producción corre una sola vez por proceso al abrir (throttled).
  P01 (C2) Enumeración de componentes en fallo (proveedor lanza/devuelve None): janitor no borra nada.
  P02 (C2) getURL de un componente en fallo: el conjunto de rutas abiertas es None (fail-closed).
  P03 (C4) Ruta que pasa a estar abierta entre el listado y el borrado: la re-enumeración la protege.
  P04 (C4) Normalización con alias: \\?\ , nombre corto 8.3 y junction equivalen a la ruta larga.
  P05 (C3) Janitor sobre archivo bloqueado: cero borrados y ningún hilo de reintento del janitor.
  P06 (C3) Reintentos del listener deduplicados por ruta y retirados al terminar.
  P07 (C5) Fallo al registrar el listener: entrada retenida y fallo registrado con contexto.
  P08 (C5) El barrido del janitor recoge la entrada retenida tras perder el enganche.

Todo ocurre en carpetas de prueba (D:\temp\lo-pruebas\temporales-tmp); nunca se toca %TEMP% real.
"""
import argparse
import glob
import os
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import lo  # noqa: E402
import uno  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

TMP_DIR = r"D:\temp\lo-pruebas\temporales-tmp"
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


def rutas_temp():
    return sorted(glob.glob(os.path.join(TMP_DIR, "lo-obs-open-*.md")))


def registrados(ctx):
    try:
        r = py_user(ctx, "temporales_obsidian_registrados")
    except Exception:
        return None
    return [str(x) for x in (r or [])]


def esperar(cond_fn, segundos=6.0):
    t0 = time.time()
    while time.time() - t0 < segundos:
        if cond_fn():
            return True
        time.sleep(0.2)
    return cond_fn()


def urls_abiertas(ctx):
    desk = lo.escritorio(ctx)
    urls = []
    enum = desk.Components.createEnumeration()
    while enum.hasMoreElements():
        try:
            urls.append(enum.nextElement().getURL() or "")
        except Exception:
            pass
    return urls


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", default="clon")
    ap.add_argument("--pipe", default="lotemporales")
    a = ap.parse_args()
    os.makedirs(TMP_DIR, exist_ok=True)
    for p in rutas_temp():
        try:
            os.remove(p)
        except Exception:
            pass
    m = lambda nombre, *args: lo.ejecutar_macro(ctx, nombre, args)  # noqa: E731

    with lo.Sesion(a.perfil, a.pipe) as ctx:
        nota = os.path.join(TMP_DIR, "nota-temporal.md")
        with open(nota, "w", encoding="utf-8", newline="\n") as f:
            f.write("# Título temporal\n\nFrase única temporal F13 para comprobar el ciclo de vida.\n")

        doc = None
        tmp_path = ""
        # ---------------- T01 (a): temporal en uso no se borra con el documento abierto ----------------
        try:
            doc = py_user(ctx, "abrir_markdown_obsidian", nota, True, TMP_DIR, TMP_DIR)
            url = doc.getURL() or ""
            tmp_path = uno.fileUrlToSystemPath(url) if url.startswith("file:") else ""
            texto_ok = "Frase única temporal F13" in doc.Text.getString()
            existe = bool(tmp_path) and os.path.isfile(tmp_path)
            en_dir = os.path.normcase(os.path.dirname(tmp_path or "")) == os.path.normcase(TMP_DIR)
            regs = registrados(ctx)
            res(doc is not None and texto_ok and existe and en_dir and regs is not None
                and any(os.path.normcase(x) == os.path.normcase(tmp_path) for x in regs),
                "T01", "Temporal en uso: carga bien, sigue en disco con el doc abierto y queda registrado",
                "tmp=%r existe=%s texto=%s regs=%r" % (tmp_path, existe, texto_ok, regs))
        except Exception as e:
            res(False, "T01", "Temporal en uso", repr(e)[:240])

        # ---------------- T05 (e): el janitor respeta los componentes UNO abiertos ----------------
        try:
            fake = os.path.join(TMP_DIR, "lo-obs-open-falso99.md")
            with open(fake, "w", encoding="utf-8") as f:
                f.write("resto sin documento")
            viejo = time.time() - 7200
            os.utime(fake, (viejo, viejo))
            n1 = int(py_user(ctx, "limpiar_temporales_obsidian", TMP_DIR))
            n2 = int(py_user(ctx, "limpiar_temporales_obsidian", TMP_DIR))
            # DEUDA C16: ruta COMPLETA normalizada (no solo basename) del temporal protegido.
            def _norma_t05(p):
                return os.path.normcase(os.path.abspath(p))
            res(n1 == 1 and n2 == 0 and not os.path.exists(fake)
                and os.path.isfile(tmp_path)
                and _norma_t05(tmp_path).startswith(_norma_t05(TMP_DIR) + os.sep)
                and any(_norma_t05(uno.fileUrlToSystemPath(u)) == _norma_t05(tmp_path)
                        for u in urls_abiertas(ctx) if u.startswith("file:")),
                "T05", "Janitor: limpia restos sin abrir, respeta el temporal del componente abierto y es idempotente",
                "n1=%r n2=%r fake_queda=%s tmp_queda=%s" % (n1, n2, os.path.exists(fake), os.path.isfile(tmp_path)))
        except Exception as e:
            res(False, "T05", "Janitor respeta componentes abiertos", repr(e)[:240])

        # ---------------- T06: ida/vuelta con el temporal vivo; cierre normal (b) ----------------
        try:
            salida = os.path.join(TMP_DIR, "nota-temporal-vuelta.md")
            err = m("ExportarMarkdown", doc, salida) if doc is not None else "sin-doc"
            ida_ok = err == "" and os.path.isfile(salida) \
                and "Frase única temporal F13" in open(salida, encoding="utf-8").read()
        except Exception as e:
            ida_ok, err = False, repr(e)
        if doc is not None:
            try:
                doc.close(True)
            except Exception:
                pass
            doc = None
        borrado = tmp_path and esperar(lambda: not os.path.isfile(tmp_path))
        regs_t2 = registrados(ctx)
        res(ida_ok, "T06", "Ida/vuelta Markdown con el temporal vivo conserva la frase", "err=%r" % (err,))
        res(bool(borrado) and regs_t2 is not None and not regs_t2 and not rutas_temp(),
            "T02", "Cierre normal: el temporal se borra al cerrar, sin listener filtrado ni restos",
            "tmp=%r queda=%s regs=%r restos=%r" % (tmp_path, os.path.isfile(tmp_path or "x"), regs_t2, rutas_temp()))

        # ---------------- T03 (d): restos antiguos sin documento se limpian ----------------
        try:
            viejos = []
            for nombre in ("lo-obs-open-viejo1.md", "lo-obs-open-viejo2.md"):
                p = os.path.join(TMP_DIR, nombre)
                with open(p, "w", encoding="utf-8") as f:
                    f.write("resto antiguo")
                viejos.append(p)
            n3 = int(py_user(ctx, "limpiar_temporales_obsidian", TMP_DIR))
            n4 = int(py_user(ctx, "limpiar_temporales_obsidian", TMP_DIR))
            res(n3 == 2 and n4 == 0 and not any(os.path.exists(p) for p in viejos),
                "T03", "Restos antiguos sin documento abierto: el janitor los limpia una vez (idempotente)",
                "n3=%r n4=%r quedan=%r" % (n3, n4, [p for p in viejos if os.path.exists(p)]))
        except Exception as e:
            res(False, "T03", "Restos antiguos", repr(e)[:240])

        # ---------------- T04 (c): excepciones de apertura/aplicación ----------------
        try:
            antes = rutas_temp()
            regs_antes = registrados(ctx)
            error = ""
            try:
                py_user(ctx, "abrir_markdown_obsidian", os.path.join(TMP_DIR, "no-existe.md"),
                        True, TMP_DIR, TMP_DIR)
            except Exception as e:
                error = repr(e)
            res(bool(error) and rutas_temp() == antes and registrados(ctx) == regs_antes,
                "T04", "Excepción al abrir (fuente inexistente): propaga, sin temporal nuevo ni listener",
                "error=%s restos=%r regs=%r" % (error[:160], rutas_temp(), registrados(ctx)))
        except Exception as e:
            res(False, "T04", "Excepción al abrir", repr(e)[:240])

        try:
            error_post = ""
            try:
                py_user(ctx, "abrir_markdown_obsidian", nota, True, TMP_DIR, TMP_DIR, True)
            except Exception as e:
                error_post = repr(e)
            limpio = esperar(lambda: not rutas_temp() and not registrados(ctx))
            huerfanas = [u for u in urls_abiertas(ctx)
                         if "lo-obs-open-" in u and TMP_DIR.split("\\")[-1].lower() in u.lower()]
            res("simulad" in error_post.lower() and limpio and not huerfanas,
                "T04b", "Excepción tras cargar: propaga el fallo simulado, cierra el doc y no filtra temporal/listener/huérfano",
                "error=%s limpio=%s huerfanas=%r regs=%r" % (error_post[:160], limpio, huerfanas, registrados(ctx)))
        except Exception as e:
            res(False, "T04b", "Excepción tras cargar", repr(e)[:240])

        # ---------------- T07 (C1): OnPrepareUnload no borra; OnClose sí ----------------
        doc7 = None
        try:
            doc7 = py_user(ctx, "abrir_markdown_obsidian", nota, True, TMP_DIR, TMP_DIR)
            url7 = doc7.getURL() or ""
            tmp7 = uno.fileUrlToSystemPath(url7) if url7.startswith("file:") else ""
            antes7 = registrados(ctx) or []
            hallado_pre = py_user(ctx, "notificar_evento_temporal_obsidian", tmp7, "OnPrepareUnload")
            sigue_pre = os.path.isfile(tmp7) and (registrados(ctx) or []) == antes7
            hallado_close = py_user(ctx, "notificar_evento_temporal_obsidian", tmp7, "OnClose")
            desregistrado_close = not registrados(ctx)
            doc7.close(True)
            doc7 = None
            borrado_close = esperar(lambda: not os.path.isfile(tmp7))
            res(bool(hallado_pre) and sigue_pre and bool(hallado_close) and desregistrado_close and borrado_close,
                "T07", "OnPrepareUnload solo no borra ni desregistra el temporal; OnClose sí (borra al liberarse)",
                "tmp=%r pre=(%r,%s) close=(%r,desreg=%s,borrado=%s) regs=%r"
                % (tmp7, hallado_pre, sigue_pre, hallado_close, desregistrado_close, borrado_close,
                   registrados(ctx)))
        except Exception as e:
            res(False, "T07", "OnPrepareUnload/OnClose", repr(e)[:240])
        finally:
            if doc7 is not None:
                try:
                    doc7.close(True)
                except Exception:
                    pass

        # ---------------- T08 (C6): fallo de carga tras crear el temporal ----------------
        try:
            antes8 = rutas_temp()
            error8 = ""
            try:
                py_user(ctx, "abrir_markdown_obsidian", nota, True, TMP_DIR, TMP_DIR, False, True)
            except Exception as e:
                error8 = repr(e)
            limpio8 = esperar(lambda: rutas_temp() == antes8 and not registrados(ctx))
            res("simulad" in error8.lower() and limpio8,
                "T08", "Fallo de carga tras mkstemp: propaga el fallo simulado sin resto temporal ni registro",
                "error=%s restos=%r regs=%r" % (error8[:160], rutas_temp(), registrados(ctx)))
        except Exception as e:
            res(False, "T08", "Fallo de carga tras mkstemp", repr(e)[:240])

        # ---------------- T09 (C5): janitor de producción una vez por proceso ----------------
        try:
            c1 = int(py_user(ctx, "janitor_obsidian_corridas"))
            doc9 = py_user(ctx, "abrir_markdown_obsidian", nota, True, TMP_DIR, TMP_DIR)
            try:
                url9 = doc9.getURL() or ""
                tmp9 = uno.fileUrlToSystemPath(url9) if url9.startswith("file:") else ""
                vivo9 = os.path.isfile(tmp9)
            finally:
                doc9.close(True)
            c2 = int(py_user(ctx, "janitor_obsidian_corridas"))
            res(c1 >= 1 and c2 == c1 and vivo9,
                "T09", "Janitor al abrir: corre una vez por proceso (throttled) y no borra el doc recién abierto",
                "corridas=%r->%r vivo=%s" % (c1, c2, vivo9))
        except Exception as e:
            res(False, "T09", "Janitor throttled al abrir", repr(e)[:240])

    # ---------------- Pruebas puras sobre una copia del motor (sin sesión UNO) ----------------
    pure_dir = os.path.join(TMP_DIR, "puro")
    os.makedirs(pure_dir, exist_ok=True)
    for _p in glob.glob(os.path.join(pure_dir, "lo-obs-open-*.md")):
        try:
            os.remove(_p)
        except Exception:
            pass
    mp = None
    try:
        import importlib.util
        ruta_motor = os.path.join(os.path.dirname(AQUI), "mejoras", "motor_escritura.py")
        spec = importlib.util.spec_from_file_location("motor_escritura_puro_f13", ruta_motor)
        mp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mp)
    except Exception as e:
        res(False, "P00", "Copia pura del motor carga", repr(e)[:200])

    if mp is not None:
        def _crear_puro(nombre, contenido="resto"):
            p = os.path.join(pure_dir, nombre)
            with open(p, "w", encoding="utf-8") as f:
                f.write(contenido)
            return p

        # P01 (C2): enumeración en fallo -> fail-closed, cero borrados
        try:
            f1 = _crear_puro("lo-obs-open-p01.md")
            def _lanza():
                raise RuntimeError("enumeración simulada rota")
            n_lanza = mp.limpiar_temporales_obsidian(pure_dir, _proveedor_rutas=_lanza)
            n_none = mp.limpiar_temporales_obsidian(pure_dir, _proveedor_rutas=lambda: None)
            res(n_lanza == 0 and n_none == 0 and os.path.isfile(f1),
                "P01", "Janitor fail-closed: proveedor que lanza o devuelve None no borra nada",
                "n_lanza=%r n_none=%r queda=%s" % (n_lanza, n_none, os.path.isfile(f1)))
            os.remove(f1) if os.path.exists(f1) else None
        except Exception as e:
            res(False, "P01", "Janitor fail-closed (proveedor)", repr(e)[:200])

        # P02 (C2): getURL de un componente falla -> _rutas_componentes_abiertos() is None
        try:
            f2 = _crear_puro("lo-obs-open-p02.md")
            class _EnumMalo:
                def __init__(self):
                    self._paso = 0
                def hasMoreElements(self):
                    return self._paso == 0
                def nextElement(self):
                    self._paso += 1
                    class _Comp:
                        def getURL(self):
                            raise RuntimeError("getURL simulado roto")
                    return _Comp()
            class _Comps:
                def createEnumeration(self):
                    return _EnumMalo()
            class _Desk:
                Components = _Comps()
            _orig_servicio = mp._servicio
            mp._servicio = lambda nombre, ctx=None: _Desk()
            try:
                rutas2 = mp._rutas_componentes_abiertos()
                n2 = mp.limpiar_temporales_obsidian(pure_dir)
            finally:
                mp._servicio = _orig_servicio
            res(rutas2 is None and n2 == 0 and os.path.isfile(f2),
                "P02", "getURL en fallo: rutas abiertas = None y el janitor no borra",
                "rutas=%r n=%r queda=%s" % (rutas2, n2, os.path.isfile(f2)))
            os.remove(f2) if os.path.exists(f2) else None
        except Exception as e:
            res(False, "P02", "getURL en fallo fail-closed", repr(e)[:200])

        # P03 (C4): la ruta pasa a estar abierta entre listado y borrado -> re-enumeración protege
        try:
            f3 = _crear_puro("lo-obs-open-p03.md")
            llamadas3 = []
            def _proveedor3():
                llamadas3.append(1)
                if len(llamadas3) == 1:
                    return set()
                return {mp._norma_ruta_temp(f3)}
            n3 = mp.limpiar_temporales_obsidian(pure_dir, _proveedor_rutas=_proveedor3)
            res(n3 == 0 and os.path.isfile(f3) and len(llamadas3) >= 2,
                "P03", "TOCTOU: ruta abierta tras el listado inicial no se borra (re-enumeración por archivo)",
                "n=%r queda=%s llamadas=%d" % (n3, os.path.isfile(f3), len(llamadas3)))
            os.remove(f3) if os.path.exists(f3) else None
        except Exception as e:
            res(False, "P03", "Re-enumeración antes de borrar", repr(e)[:200])

        # P04 (C4): alias \\?\, 8.3 y junction equivalen a la ruta larga
        try:
            f4 = _crear_puro("lo-obs-open-p04.md")
            chequeos4 = [mp._norma_ruta_temp("\\\\?\\" + f4) == mp._norma_ruta_temp(f4)]
            detalle4 = ["backslash:%s" % chequeos4[0]]
            try:
                import ctypes
                buf = ctypes.create_unicode_buffer(1024)
                nchar = ctypes.windll.kernel32.GetShortPathNameW(f4, buf, 1024)
                corto = buf.value if nchar else ""
                if corto and os.path.normcase(corto) != os.path.normcase(f4):
                    ok_c = mp._norma_ruta_temp(corto) == mp._norma_ruta_temp(f4)
                    chequeos4.append(ok_c)
                    detalle4.append("8.3:%s %r" % (ok_c, corto))
                else:
                    detalle4.append("8.3:sin forma corta distinta (%r)" % corto)
            except Exception as e:
                detalle4.append("8.3:no disponible %r" % (e,))
            enlace4 = pure_dir + "-enlace"
            r20 = subprocess.run(["cmd", "/c", "mklink", "/J", enlace4, pure_dir],
                                 capture_output=True, text=True, errors="replace")
            if r20.returncode == 0 and os.path.isdir(enlace4):
                ok_j = mp._norma_ruta_temp(os.path.join(enlace4, "lo-obs-open-p04.md")) \
                    == mp._norma_ruta_temp(f4)
                chequeos4.append(ok_j)
                detalle4.append("junction:%s" % ok_j)
                os.rmdir(enlace4)
            else:
                detalle4.append("junction:no creada (rc=%r)" % r20.returncode)
            res(bool(chequeos4) and all(chequeos4),
                "P04", "Normalización: \\?\\ y alias (8.3/junction si existen) equivalen a la ruta larga",
                "; ".join(detalle4))
            os.remove(f4) if os.path.exists(f4) else None
        except Exception as e:
            res(False, "P04", "Alias de ruta", repr(e)[:200])

        # P05 (C3): janitor sobre archivo bloqueado no crea hilos de reintento
        fh5 = None
        try:
            f5 = _crear_puro("lo-obs-open-p05.md")
            fh5 = open(f5, "r+b")
            n5a = mp.limpiar_temporales_obsidian(pure_dir, _proveedor_rutas=lambda: set())
            n5b = mp.limpiar_temporales_obsidian(pure_dir, _proveedor_rutas=lambda: set())
            en_curso5 = getattr(mp, "_REINTENTOS_EN_CURSO", None)
            res(n5a == 0 and n5b == 0 and os.path.isfile(f5)
                and en_curso5 is not None and len(en_curso5) == 0,
                "P05", "Janitor sobre bloqueado: 0 borrados en 2 pases y ningún reintento lanzado por el janitor",
                "n=%r/%r queda=%s reintentos=%r" % (n5a, n5b, os.path.isfile(f5), en_curso5))
            fh5.close(); fh5 = None
            os.remove(f5) if os.path.exists(f5) else None
        except Exception as e:
            res(False, "P05", "Janitor sin hilos de reintento", repr(e)[:200])
        finally:
            if fh5 is not None:
                fh5.close()

        # P06 (C3): reintentos del listener deduplicados y retirados al terminar
        fh6 = None
        try:
            f6 = _crear_puro("lo-obs-open-p06.md")
            fh6 = open(f6, "r+b")
            mp._reintentar_borrado_temporal(f6)
            mp._reintentar_borrado_temporal(f6)
            en_curso6 = getattr(mp, "_REINTENTOS_EN_CURSO", set())
            uno_solo = len(en_curso6) == 1
            fh6.close(); fh6 = None
            borrado6 = esperar(lambda: not os.path.isfile(f6), 10.0)
            res(uno_solo and borrado6 and len(getattr(mp, "_REINTENTOS_EN_CURSO", {1})) == 0,
                "P06", "Reintento deduplicado por ruta: un solo hilo, borra al liberarse y se retira del conjunto",
                "uno_solo=%s borrado=%s en_curso=%r" % (uno_solo, borrado6,
                                                        getattr(mp, "_REINTENTOS_EN_CURSO", None)))
        except Exception as e:
            res(False, "P06", "Dedupe de reintentos", repr(e)[:200])
        finally:
            if fh6 is not None:
                fh6.close()
            if os.path.exists(os.path.join(pure_dir, "lo-obs-open-p06.md")):
                try:
                    os.remove(os.path.join(pure_dir, "lo-obs-open-p06.md"))
                except Exception:
                    pass

        # P07 (C5): fallo al registrar -> retención + log con contexto; P08: barrido posterior
        try:
            f7 = _crear_puro("lo-obs-open-p07.md")
            ruta_log7 = os.path.join(pure_dir, "registro-p07.log")
            if os.path.exists(ruta_log7):
                os.remove(ruta_log7)
            mp._LOG_REGISTRO_TEMPORAL = ruta_log7
            if hasattr(mp, "_FALLOS_REGISTRO_TEMPORAL"):
                mp._FALLOS_REGISTRO_TEMPORAL.clear()
            class _DocMalo:
                def addDocumentEventListener(self, esc):
                    raise RuntimeError("fallo registro simulado F13")
                def removeDocumentEventListener(self, esc):
                    pass
            esc7 = mp._registrar_temporal_obsidian(_DocMalo(), f7)
            log7 = open(ruta_log7, encoding="utf-8", errors="replace").read() \
                if os.path.exists(ruta_log7) else ""
            retenido7 = esc7 is not None and any(
                os.path.normcase(x) == os.path.normcase(f7)
                for x in mp.temporales_obsidian_registrados())
            res(retenido7 and "fallo registro simulado F13" in log7 and "lo-obs-open-p07" in log7,
                "P07", "Registro fallido: entrada retenida en el registro y fallo logueado con ruta y causa",
                "retenido=%s log=%r regs=%r" % (retenido7, log7[:160], mp.temporales_obsidian_registrados()))
            n8 = mp.limpiar_temporales_obsidian(pure_dir, _proveedor_rutas=lambda: set())
            res(n8 >= 1 and not os.path.isfile(f7)
                and not any(os.path.normcase(x) == os.path.normcase(f7)
                            for x in mp.temporales_obsidian_registrados()),
                "P08", "Barrido posterior: el janitor recoge la entrada retenida sin enganche y la desregistra",
                "n=%r queda=%s regs=%r" % (n8, os.path.isfile(f7), mp.temporales_obsidian_registrados()))
        except Exception as e:
            res(False, "P07/P08", "Retención/log/barrido de registro fallido", repr(e)[:200])

        # P09 (DEUDA C14): el seam de fallo es privado (sin parametro publico en la API).
        try:
            import inspect as _inspect9
            _params9 = list(_inspect9.signature(mp.abrir_markdown_obsidian).parameters)
            res("fallo_post_carga" not in _params9 and "fallo_en_carga" not in _params9
                and "_fallo_post_carga" in _params9 and "_fallo_en_carga" in _params9,
                "P09", "Seam de fallo privado: sin fallo_post_carga/fallo_en_carga publicos (solo _fallo_*)",
                "params=%r" % (_params9,))
        except Exception as e:
            res(False, "P09", "Seam de fallo privado", repr(e)[:200])

        # P10 (DEUDA C15): disposing NO llama removeDocumentEventListener (solo pop del
        # registro); OnClose si desengancha del documento.
        try:
            class _DocP10:
                def __init__(self):
                    self.removes = 0

                def addDocumentEventListener(self, esc):
                    pass

                def removeDocumentEventListener(self, esc):
                    self.removes += 1
            f10 = _crear_puro("lo-obs-open-p10.md")
            doc10a = _DocP10()
            esc10a = mp._EscuchaCierreTemporal(doc10a, f10)
            mp._TEMP_REGISTRO[mp._norma_ruta_temp(f10)] = esc10a
            esc10a.disposing(None)
            _pop10a = mp._norma_ruta_temp(f10) not in mp._TEMP_REGISTRO and esc10a.doc is None
            f10b = _crear_puro("lo-obs-open-p10b.md")
            doc10b = _DocP10()
            esc10b = mp._EscuchaCierreTemporal(doc10b, f10b)
            mp._TEMP_REGISTRO[mp._norma_ruta_temp(f10b)] = esc10b
            mp.notificar_evento_temporal_obsidian(f10b, "OnClose")
            res(doc10a.removes == 0 and _pop10a and doc10b.removes == 1 and esc10b.doc is None,
                "P10", "disposing sin removeDocumentEventListener (solo pop); OnClose si desengancha",
                "removes_disposing=%r pop=%s removes_close=%r doc_close=%r"
                % (doc10a.removes, _pop10a, doc10b.removes, esc10b.doc))
            for _rest10 in (f10, f10b):
                if os.path.exists(_rest10):
                    os.remove(_rest10)
        except Exception as e:
            res(False, "P10", "disposing sin remove", repr(e)[:200])

        # P11 (DEUDA C-JSON): el fallback del motor fusiona por CLAVE (como el overlay),
        # no por seccion entera: una clave ausente en el JSON toma su default documentado.
        try:
            import json as _json11
            _tmp11 = os.path.join(pure_dir, "tema-parcial.json")
            _parcial11 = {"template_styles": {"Heading1": "#111111"},
                          "palette": {"DocColor": "#222222"},
                          "light_equivalents": {"Heading1": "#333333"}}
            with open(_tmp11, "w", encoding="utf-8") as _f11:
                _json11.dump(_parcial11, _f11)
            _ts11, _pal11, _light11 = mp._tema_aquarius(_tmp11)
            res(_ts11.get("Heading1") == "#111111" and _ts11.get("Heading2_6") == "#8FB8D8"
                and _pal11.get("DocColor") == "#222222" and _pal11.get("FontColor") == "#D8E6E8"
                and _light11.get("Heading1") == "#333333" and _light11.get("FontColor") == "#2E4A54",
                "P11", "Fallback JSON por clave: claves presentes mandan, ausentes toman el default de la paleta A",
                "H1=%r H26=%r Doc=%r Font=%r L-H1=%r L-Font=%r"
                % (_ts11.get("Heading1"), _ts11.get("Heading2_6"), _pal11.get("DocColor"),
                   _pal11.get("FontColor"), _light11.get("Heading1"), _light11.get("FontColor")))
            os.remove(_tmp11)
        except Exception as e:
            res(False, "P11", "Fallback JSON por clave", repr(e)[:200])

    print("Resumen temporales: %d FAIL" % fallos)
    return fallos


if __name__ == "__main__":
    sys.exit(main())
