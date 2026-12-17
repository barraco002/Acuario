# -*- coding: utf-8 -*-
"""Ganchos de arranque livianos de AQUARIUS (OnViewCreated y OnFocus).

Se instala en <perfil>/user/Scripts/python/aquarius_eventos.py. LibreOffice compila desde el
código fuente cada script de Scripts/python en cada arranque (pythonscript.py no usa caché
.pyc), así que estos ganchos se mantienen mínimos: en una ventana oculta o que no es de Writer
salen al instante sin cargar el motor. Solo cuando hay una vista de Writer visible importan
`motor_escritura` desde Scripts/python/pythonpath, donde el instalador deja su .pyc compilado.

Una vez cargado el motor, todo se delega tal cual a sus funciones: el comportamiento es el mismo
que cuando los eventos apuntaban directo a motor_escritura.py.
"""
import sys

_MOTOR = "motor_escritura"


def _doc_de_evento(args):
    """Igual que el motor sin HUD activo: la fuente del evento o, si no, el componente activo."""
    try:
        src = getattr(args[0], "Source", None) if args else None
        if src is not None and src.supportsService("com.sun.star.text.TextDocument"):
            return src
    except Exception:
        pass
    try:
        import uno
        ctx = uno.getComponentContext()
        desk = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        comp = desk.getCurrentComponent()
        if comp is not None and comp.supportsService("com.sun.star.text.TextDocument"):
            return comp
    except Exception:
        pass
    return None


def _vista_writer_visible(doc):
    """Misma regla que `motor_escritura._es_vista_writer_visible`."""
    if doc is None:
        return False
    try:
        if not doc.supportsService("com.sun.star.text.TextDocument"):
            return False
        ctrl = doc.getCurrentController()
        if ctrl is None:
            return False
        cw = ctrl.getFrame().getContainerWindow()
        if cw is None or not cw.isVisible():
            return False
        ps = cw.getPosSize()
        return ps.Width > 0 and ps.Height > 0
    except Exception:
        return False


def _motor_si_hace_falta(args):
    m = sys.modules.get(_MOTOR)
    if m is not None:
        return m
    if not _vista_writer_visible(_doc_de_evento(args)):
        return None
    import motor_escritura
    return motor_escritura


def evento_vista_creada(*args):
    m = _motor_si_hace_falta(args)
    if m is not None:
        m.evento_vista_creada(*args)


def evento_foco_vista(*args):
    m = _motor_si_hace_falta(args)
    if m is not None:
        m.evento_foco_vista(*args)


def motor_cargado(*_args):
    """Diagnóstico para las pruebas: True si el motor ya se cargó en este proceso."""
    return _MOTOR in sys.modules


g_exportedScripts = (evento_vista_creada, evento_foco_vista)
