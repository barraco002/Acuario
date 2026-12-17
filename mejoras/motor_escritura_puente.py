# -*- coding: utf-8 -*-
"""Puente de compatibilidad: se instala como <perfil>/user/Scripts/python/motor_escritura.py.

El motor real se instala en Scripts/python/pythonpath/motor_escritura.py con su .pyc ya
compilado por el instalador (el Python de LibreOffice corre con dont_write_bytecode y no lo
crea solo). Este puente lo importa por el mecanismo normal de Python y expone sus mismas
funciones, así que la biblioteca Basic, los menús, los atajos y las pruebas siguen usando
`vnd.sun.star.script:motor_escritura.py$<función>` sin cambios.

Si el instalador reemplaza el motor con LibreOffice abierto, LibreOffice vuelve a ejecutar
este puente (cambió su fecha) y el motor se recarga, como antes de la separación; el estado
vivo sobrevive gracias a `_singleton_proceso`.
"""
import importlib
import os
import sys

_motor = sys.modules.get("motor_escritura")
if _motor is None:
    import motor_escritura as _motor
else:
    try:
        if os.path.getmtime(_motor.__file__) != getattr(_motor, "_aq_mtime_fuente", None):
            _motor = importlib.reload(_motor)
    except Exception:
        pass
try:
    _motor._aq_mtime_fuente = os.path.getmtime(_motor.__file__)
except Exception:
    pass

globals().update({k: v for k, v in vars(_motor).items() if not (k.startswith("__") and k.endswith("__"))})
g_exportedScripts = _motor.g_exportedScripts


def ruta_modulo_motor(*_args):
    """Diagnóstico para las pruebas: ruta del motor que cargó este proceso."""
    return str(_motor.__file__)
