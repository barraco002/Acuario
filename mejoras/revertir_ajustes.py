# Reversion de la Fase 1: deja los ajustes de aplicar_ajustes.py en sus valores de fabrica.
#   D:\LibreOffice\program\python.exe mejoras\revertir_ajustes.py --perfil clon|real
# Alternativa total: restaurar registrymodifications.xcu desde el respaldo de T0.2 (respaldos\perfil-<sello>).
# Llama a main() en el mismo proceso: el Python de LibreOffice no puede relanzarse con subprocess
# (sys.executable da "Acceso denegado", visto el 2026-12-05).
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.argv.insert(1, "--revertir")
import aplicar_ajustes  # noqa: E402

aplicar_ajustes.main()
