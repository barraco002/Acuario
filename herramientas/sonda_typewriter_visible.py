# -*- coding: utf-8 -*-
r"""Sonda S1 (maquina de escribir) en VENTANA VISIBLE sobre el CLON. PREPARADA, NO ejecutada aun.

SOLO correr cuando el usuario este ausente de la PC: abre una ventana real de LibreOffice con el
perfil clon (puede robar el foco unos segundos; --minimized no lo evita, trampa del plan), hace la
sonda y se cierra sola. Nunca toca el perfil real, la boveda ni documentos del usuario.

Uso (Python de LibreOffice), con el usuario lejos del teclado:
  D:\LibreOffice\program\python.exe herramientas\sonda_typewriter_visible.py

Que decide:
  1. Si los dispatch de scroll (.uno:ScrollLineDown/.uno:ScrollDown) mueven ViewData en visible.
  2. Si reescribir el campo de scroll de ViewData via restoreViewData() desplaza la vista
     (y el cursor queda visible y centrado) sin romper la seleccion.
  3. Si el controlador acepta XSelectionChangeListener (via para centrar al teclear).
Si 1 o 2 funcionan de forma estable, S1 se implementa en el motor con prueba de regresion;
si no, se descarta con esta evidencia (criterio del plan, Fase 8 S1).
"""
import os, subprocess, sys, time
sys.stdout.reconfigure(encoding="utf-8")
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import lo  # noqa: E402
import uno  # noqa: E402

PIPE = "lotipo"


def centrar_con_viewdata(ctrl, vc):
    """Intenta centrar el cursor modificando el campo de scroll vertical de ViewData.

    Campos decodificados (foro Ask LibreOffice, hilo LocationOnScreen, post de Racho;
    confirmado con mediciones propias): 0=X cursor, 1=Y cursor, 2=% zoom, 3=scroll horizontal,
    4=scroll vertical, 5=ancho ventana, 6=fondo visible (scroll+alto), 7/8=sin uso claro.
    Unidades: twips (1/1440 pulgada). Objetivo: campo4 = campo1 - (campo6-campo4)//2."""
    vd = ctrl.getViewData()
    print("ViewData inicial:", vd)
    campos = [int(x) for x in vd.split(";")]
    alto = campos[6] - campos[4]
    objetivo = campos[1] - alto // 2
    print("alto_visible_twips=%d Y_cursor_twips=%d scroll_objetivo=%d" % (alto, campos[1], objetivo))
    copia = list(campos)
    copia[4] = objetivo
    ctrl.restoreViewData(";".join(str(x) for x in copia))
    vd2 = [int(x) for x in ctrl.getViewData().split(";")]
    print("tras restore: campo4=%d (retiene=%s) visible=%s ViewData=%s" % (
        vd2[4], vd2[4] == objetivo, vc.isVisible(), vd2))


def main():
    lo.preparar_perfil("clon")
    url = lo.PERFILES["clon"]
    proc = subprocess.Popen([lo.SOFFICE, "-env:UserInstallation=" + url, "--norestore", "--nologo",
                             "--nodefault", "--accept=pipe,name=%s;urp;" % PIPE])
    ctx = lo.conectar(PIPE, 90)
    lo.comprobar_perfil(ctx, "clon")
    desk = lo.escritorio(ctx)
    doc = desk.loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
    try:
        t = doc.Text
        cur = t.createTextCursor()
        paras = []
        for i in range(120):
            if i:
                t.insertControlCharacter(cur, 0, False)
            t.insertString(cur, "Parrafo %d de relleno para desplazar la vista con texto suficiente." % i, False)
        enum = t.createEnumeration()
        lista = []
        while enum.hasMoreElements():
            lista.append(enum.nextElement())
        ctrl = doc.CurrentController
        vc = ctrl.ViewCursor
        print("listener de seleccion disponible:", hasattr(ctrl, "addSelectionChangeListener"))
        vc.gotoRange(lista[60].getStart(), False)
        print("para 60: Position=%s visible=%s" % (vc.getPosition(), vc.isVisible()))
        disp = lo.servicio(ctx, "com.sun.star.frame.DispatchHelper")
        frame = ctrl.getFrame()
        for cmd in (".uno:ScrollLineDown", ".uno:ScrollLineDown", ".uno:ScrollDown"):
            try:
                disp.executeDispatch(frame, cmd, "", 0, ())
                print("dispatch", cmd, "ok; ViewData=", ctrl.getViewData())
            except Exception as e:
                print("dispatch", cmd, "error", type(e).__name__, repr(e)[:160])
        centrar_con_viewdata(ctrl, vc)
        print("Position final:", vc.getPosition(), "visible:", vc.isVisible())
    finally:
        try:
            doc.close(True)
        except Exception:
            pass
        lo.terminar(ctx, proc)
    print("sonda terminada (ventana cerrada)")


if __name__ == "__main__":
    main()
