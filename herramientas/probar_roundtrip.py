# -*- coding: utf-8 -*-
"""Fase 1: Verificación real round-trip con soffice.bin, reconexión multi-doc UNO y cierre nativo.

Uso (con el Python de LibreOffice):
  D:\\LibreOffice\\program\\python.exe herramientas\\probar_roundtrip.py --perfil clon
  D:\\LibreOffice\\program\\python.exe herramientas\\probar_roundtrip.py --perfil real
"""
import argparse
import ctypes
from ctypes import wintypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
MEJORAS = os.path.join(PROYECTO, "mejoras")
sys.path.insert(0, AQUI)
sys.path.insert(0, MEJORAS)

import lo  # noqa: E402
import ui_guard  # noqa: E402

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindow.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]

fallos = 0


def res(ok, tid, desc, det=""):
    global fallos
    if not ok:
        fallos += 1
    print("%-5s %-6s %s%s" % ("PASS" if ok else "FAIL", tid, desc, ("  -> " + str(det)) if det else ""))


def _py_user(ctx, fn, *args):
    prov = lo.servicio(ctx, "com.sun.star.script.provider.MasterScriptProviderFactory").createScriptProvider("")
    uri = "vnd.sun.star.script:motor_escritura.py$%s?language=Python&location=user" % fn
    return prov.getScript(uri).invoke(tuple(args), (), ())[0]


def _enum_ventanas():
    lista = []
    CB = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(h, _):
        if not user32.IsWindowVisible(h):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        tb = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(h, tb, 512)
        cbuf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(h, cbuf, 256)
        lista.append({
            "hwnd": int(h),
            "pid": int(pid.value),
            "titulo": tb.value,
            "clase": cbuf.value,
            "dueno": int(user32.GetWindow(h, 4) or 0),
        })
        return True

    user32.EnumWindows(CB(cb), 0)
    return lista


def _forzar_foco_writer(hwnd):
    if not hwnd or int(user32.GetForegroundWindow() or 0) == hwnd:
        return True
    try:
        user32.AllowSetForegroundWindow(-1)
    except Exception:
        pass
    fg0 = user32.GetForegroundWindow()
    tid_fg = wintypes.DWORD()
    tid_w = wintypes.DWORD()
    if fg0:
        user32.GetWindowThreadProcessId(fg0, ctypes.byref(tid_fg))
    user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(tid_w))
    tid_cur = kernel32.GetCurrentThreadId()
    att_fg = bool(tid_fg.value and tid_fg.value != tid_cur and user32.AttachThreadInput(tid_cur, tid_fg.value, True))
    att_w = bool(tid_w.value and tid_w.value != tid_cur and tid_w.value != tid_fg.value
                 and user32.AttachThreadInput(tid_cur, tid_w.value, True))
    try:
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x12, 0, 2, 0)
        user32.BringWindowToTop(wintypes.HWND(hwnd))
        user32.SetForegroundWindow(wintypes.HWND(hwnd))
    finally:
        if att_w:
            user32.AttachThreadInput(tid_cur, tid_w.value, False)
        if att_fg:
            user32.AttachThreadInput(tid_cur, tid_fg.value, False)
    if int(user32.GetForegroundWindow() or 0) != hwnd:
        try:
            user32.SwitchToThisWindow.argtypes = [wintypes.HWND, wintypes.BOOL]
            user32.SwitchToThisWindow(wintypes.HWND(hwnd), True)
        except Exception:
            pass
    return int(user32.GetForegroundWindow() or 0) == hwnd


def _procesos_vivos():
    """Devuelve lista de PIDs de soffice.bin activos (0 = cerrado)."""
    import lanzador_aquarius as lz
    return lz.detectar_soffice()


def _esperar_doc_writer(desk, timeout=15.0):
    fin = time.time() + timeout
    while time.time() < fin:
        comp = desk.getCurrentComponent()
        if comp is not None and comp.supportsService("com.sun.star.text.TextDocument"):
            return comp
        time.sleep(0.2)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", default="clon", choices=("clon", "real"))
    ap.add_argument("--pipe", default="loroundtrip")
    ap.add_argument("--headless", action="store_true",
                    help="ejecuta sin ventana GUI (omite verificacion visual HUD/paleta)")
    a = ap.parse_args()

    # RT00: soffice.bin debe estar cerrado antes de empezar
    st0 = _procesos_vivos()
    res(st0 == "cerrado", "RT00", "SOFFICE_CLOSED=True previo al round-trip", "estado=%s" % st0)
    if st0 != "cerrado":
        print("Resumen roundtrip: %d FAIL" % fallos)
        return 1

    user_dir = lo.carpeta_user(a.perfil)
    url_perfil = lo.PERFILES[a.perfil]
    lo.preparar_perfil(a.perfil)

    datos_tmp = tempfile.mkdtemp(prefix="lo-roundtrip-")
    args_lo = [
        lo.SOFFICE,
        "-env:UserInstallation=" + url_perfil,
        "--norestore", "--nologo",
        "--accept=pipe,name=%s;urp;" % a.pipe,
        "private:factory/swriter",
    ]
    if a.headless:
        args_lo.insert(2, "--headless")
        args_lo.insert(3, "--invisible")

    proc = subprocess.Popen(args_lo)
    ctx = None
    try:
        ctx = lo.conectar(a.pipe, 60)
        lo.comprobar_perfil(ctx, a.perfil)
        desk = lo.escritorio(ctx)
        doc1 = _esperar_doc_writer(desk, 20.0)
        assert doc1 is not None, "No abrio documento Writer basado en AQUARIUS.ott"

        # RT01: Documento heredado de AQUARIUS.ott (estilo 'Separador de escena')
        pstyles = doc1.getStyleFamilies().getByName("ParagraphStyles")
        tiene_sep = pstyles.hasByName("Separador de escena")
        res(tiene_sep, "RT01",
            "UNO conectado al perfil %s y documento nuevo hereda AQUARIUS.ott" % a.perfil,
            "perfil=%s sep_escena=%s" % (user_dir, tiene_sep))

        # RT02: Ribbon no destructivo + esquema Aquarius Word Gris Oscuro
        aw = lo.leer(ctx, "/org.openoffice.Office.UI.ToolbarMode", "ActiveWriter")
        wa = lo.leer(ctx, "/org.openoffice.Office.UI.ToolbarMode/Applications/Writer", "Active")
        cur_sch = lo.leer(ctx, "/org.openoffice.Office.UI/ColorScheme", "CurrentColorScheme")
        ws_est = ui_guard.cargar_estado_workspace(user_dir)
        ok_rt02 = (aw == "notebookbar.ui" and wa == "notebookbar.ui" and cur_sch == "Aquarius Word Gris Oscuro")
        res(ok_rt02, "RT02",
            "Ribbon no destructivo (notebookbar.ui) y esquema Aquarius Word Gris Oscuro activos en vivo",
            "ActiveWriter=%r Writer/Active=%r scheme=%r ws=%r" % (aw, wa, cur_sch, ws_est.get("workspace")))

        # RT03: HUD + Paleta bajo foco real y DPI actual (en modo visible)
        m_json = os.path.join(datos_tmp, "contador-metricas.json")
        m_txt = os.path.join(datos_tmp, "contador-metrica.txt")
        m_log = os.path.join(datos_tmp, "contador-overlay.log")

        t1 = doc1.Text
        t1.insertString(t1.createTextCursor(), "Primer documento de prueba round-trip para Aquarius.", False)
        doc1.setModified(False)

        if not a.headless:
            hwnd_writer = None
            for _ in range(30):
                for v in _enum_ventanas():
                    if "libreoffice writer" in v["titulo"].lower() and v["dueno"] == 0 and v["clase"] != "#32770":
                        hwnd_writer = v["hwnd"]
                        break
                if hwnd_writer:
                    break
                time.sleep(0.25)
            dpi_sys = 96
            try:
                dpi_sys = int(user32.GetDpiForSystem())
            except Exception:
                pass
            try:
                doc1.getCurrentController().getFrame().getContainerWindow().toFront()
            except Exception:
                pass
            for _int in range(8):
                if _int >= 2:
                    user32.ShowWindow(wintypes.HWND(hwnd_writer), 6)  # SW_MINIMIZE
                    time.sleep(0.08)
                    user32.ShowWindow(wintypes.HWND(hwnd_writer), 9)  # SW_RESTORE
                if _forzar_foco_writer(hwnd_writer):
                    break
                time.sleep(0.25)
            time.sleep(0.4)
            r_hud = _py_user(ctx, "iniciar_contador", doc1, m_json, m_txt, True, m_log)
            hwnd_hud = None
            for _ in range(30):
                for v in _enum_ventanas():
                    if v["titulo"] == "AQUARIUSContador":
                        hwnd_hud = v["hwnd"]
                        break
                if hwnd_hud:
                    break
                time.sleep(0.2)
            time.sleep(0.5)
            fg_hud = int(user32.GetForegroundWindow() or 0) == hwnd_writer
            ex_hud = int(user32.GetWindowLongW(hwnd_hud, -20)) if hwnd_hud else 0
            topmost_hud = bool(ex_hud & 0x00000008)
            noact_hud = bool(ex_hud & 0x08000000)

            # Abrir Paleta y cerrar con Escape
            _py_user(ctx, "abrir_paleta_comandos", doc1)
            hwnd_pal = None
            for _ in range(30):
                for v in _enum_ventanas():
                    if v["titulo"] == "AQUARIUSPaleta":
                        hwnd_pal = v["hwnd"]
                        break
                if hwnd_pal:
                    break
                time.sleep(0.15)
            fg_after_pal = False
            if hwnd_pal:
                time.sleep(0.25)
                user32.PostMessageW(hwnd_pal, 0x0100, 0x1B, 0)
                time.sleep(0.5)
                fg_after_pal = int(user32.GetForegroundWindow() or 0) == hwnd_writer
            ok_rt03 = (r_hud == "OK" and bool(hwnd_hud) and fg_hud and topmost_hud and noact_hud
                       and bool(hwnd_pal) and fg_after_pal)
            res(ok_rt03, "RT03",
                "HUD + Paleta en foco real (z-order TOPMOST, NOACTIVATE, DPI=%d, FG preservado)" % dpi_sys,
                "r=%r hud=%s fg_hud=%s top=%s noact=%s pal=%s fg_pal=%s" % (
                    r_hud, hwnd_hud, fg_hud, topmost_hud, noact_hud, hwnd_pal, fg_after_pal))
        else:
            r_hud = _py_user(ctx, "iniciar_contador", doc1, m_json, m_txt, False, m_log)
            res(r_hud == "OK", "RT03", "Contador UNO iniciado en modo headless", r_hud)

        # RT04: Reconexión multi-documento UNO (2do doc simultaneo + cierre de doc1/doc2 + 3er doc)
        doc2 = desk.loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
        assert doc2 is not None
        t2 = doc2.Text
        t2.insertString(t2.createTextCursor(), "Segundo documento simultaneo con diez palabras exactas para verificar reconexion.", False)
        doc2.setModified(False)
        r_c2 = _py_user(ctx, "iniciar_contador", doc2, m_json, m_txt, False, m_log)
        time.sleep(0.3)
        d2 = json.load(open(m_json, encoding="utf-8"))
        pal_doc2 = int(d2.get("palabras", 0))

        # Cerrar doc1 (el primero) y verificar que doc2 y UNO siguen sanos
        doc1.setModified(False)
        doc1.close(True)
        time.sleep(0.25)
        t2.insertString(t2.getEnd(), " Extra.", False)
        doc2.setModified(False)
        time.sleep(0.6)
        d2_post = json.load(open(m_json, encoding="utf-8"))
        pal_doc2_post = int(d2_post.get("palabras", 0))

        # Abrir doc3 y luego cerrar doc2 (disposing del listener activo sin cerrar soffice) -> reconexion limpia
        doc3 = desk.loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
        assert doc3 is not None
        doc2.setModified(False)
        doc2.close(True)
        time.sleep(0.35)
        t3 = doc3.Text
        t3.insertString(t3.createTextCursor(), "Tercer documento tras cierre completo del anterior.", False)
        doc3.setModified(False)
        r_c3 = _py_user(ctx, "iniciar_contador", doc3, m_json, m_txt, False, m_log)
        time.sleep(0.3)
        d3 = json.load(open(m_json, encoding="utf-8"))
        pal_doc3 = int(d3.get("palabras", 0))
        _py_user(ctx, "detener_contador")
        doc3.setModified(False)
        doc3.close(True)

        ok_rt04 = (r_c2 == "OK" and pal_doc2 == 10 and pal_doc2_post == 11
                   and r_c3 == "OK" and pal_doc3 == 7)
        res(ok_rt04, "RT04",
            "Reconexion UNO multi-documento (2.o doc simultaneo, cierre doc1/doc2, 3.er doc limpio)",
            "doc2=%d->%d doc3=%d r2=%s r3=%s" % (pal_doc2, pal_doc2_post, pal_doc3, r_c2, r_c3))
    finally:
        if ctx is not None:
            try:
                lo.terminar(ctx, proc, segundos=25)
            except Exception:
                try:
                    proc.terminate()
                    proc.wait(timeout=10)
                except Exception:
                    pass
        else:
            try:
                proc.terminate()
                proc.wait(timeout=10)
            except Exception:
                pass
        shutil.rmtree(datos_tmp, ignore_errors=True)

    # RT05: Cierre limpio y 0 procesos zombis
    time.sleep(1.0)
    st_post = _procesos_vivos()
    res(st_post == "cerrado", "RT05",
        "Cierre limpio de soffice.bin tras reescritura nativa de XCU (0 procesos zombis)",
        "estado=%s" % st_post)

    # RT06: Re-verificacion inmediata post-cierre nativo (ui_guard + probar_aquarius AQ07-09)
    filas, derivas = ui_guard.verificar(user_dir)
    drifts = [f for f in filas if f.startswith("DRIFT")]
    res(derivas == 0, "RT06a",
        "Post-cierre nativo: ui_guard.verificar(%s) = 0 derivas" % a.perfil,
        "derivas=%d %s" % (derivas, drifts[:3]))

    py_aq = r"D:\LibreOffice\program\python.exe" if os.path.isfile(r"D:\LibreOffice\program\python.exe") else sys.executable
    r_aq = subprocess.run(
        [py_aq, os.path.join(AQUI, "probar_aquarius.py"), "--perfil", a.perfil],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
    )
    aq_ok = (r_aq.returncode == 0
             and "PASS     AQ07" in r_aq.stdout
             and "PASS     AQ08" in r_aq.stdout
             and "PASS     AQ09" in r_aq.stdout)
    res(aq_ok, "RT06b",
        "Post-cierre nativo: probar_aquarius.py --perfil %s (AQ07-AQ09 PASS, 0 FAIL)" % a.perfil,
        "exit=%d" % r_aq.returncode if aq_ok else (r_aq.stdout + r_aq.stderr)[-300:])

    print("Resumen roundtrip (%s): %d FAIL" % (a.perfil, fallos))
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
