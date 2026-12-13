# Lista que comando ocupa cada combinacion Ctrl+Alt+Shift+letra (y Ctrl+Alt+-) en Writer y en el nivel global.
# Uso: D:\LibreOffice\program\python.exe atajos_libres.py   (con soffice headless escuchando en pipe "darkcastle")
import time, string, uno
from com.sun.star.awt import KeyEvent
local = uno.getComponentContext()
r = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
for _ in range(60):
    try:
        ctx = r.resolve("uno:pipe,name=darkcastle;urp;StarOffice.ComponentContext"); break
    except Exception:
        time.sleep(1)
sm = ctx.ServiceManager
writer = sm.createInstanceWithContext("com.sun.star.ui.ModuleUIConfigurationManagerSupplier", ctx) \
    .getUIConfigurationManager("com.sun.star.text.TextDocument").getShortCutManager()
glob = sm.createInstanceWithContext("com.sun.star.ui.GlobalAcceleratorConfiguration", ctx)
def cmd(cfg, k):
    try:
        return cfg.getCommandByKeyEvent(k)
    except Exception:
        return ""
combos = [(c, 1 | 2 | 4) for c in string.ascii_uppercase] + [("SUBTRACT", 2 | 4), ("SUBTRACT", 1 | 2 | 4)]
for tecla, mods in combos:
    k = KeyEvent(); k.KeyCode = uno.getConstantByName("com.sun.star.awt.Key." + tecla); k.Modifiers = mods
    w, g = cmd(writer, k), cmd(glob, k)
    nombre = ("Ctrl+Alt+Shift+" if mods == 7 else "Ctrl+Alt+") + ("-" if tecla == "SUBTRACT" else tecla)
    print(f"{nombre:22} writer={w or 'LIBRE'}  global={g or 'LIBRE'}")
