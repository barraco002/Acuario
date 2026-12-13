# Aplica el esquema de color al perfil de LibreOffice. F3.1: la paleta vive SOLO en
# mejoras\aquarius_theme.json (sin hex repetidos aqui).
# LibreOffice debe estar cerrado.
#   python aplicar_tema.py                        AQUARIUS en el perfil real (defecto desde F3.1)
#   python aplicar_tema.py --perfil <user>        AQUARIUS en un clon (primero en el clon: R3)
#   python aplicar_tema.py --tema dark-castle     reversion al esquema legacy "Dark Castle"
# Decision F3.1: --tema por defecto = aquarius (es la identidad vigente; la puerta F3.4 la usara
# tal cual). Reversion explicita con --tema dark-castle; restaurar-aquarius.ps1 restaura el XCU
# completo desde el respaldo pre-F3, sin depender de este defecto.
import argparse, datetime, json, os, re, shutil, sys, xml.dom.minidom

ap = argparse.ArgumentParser()
ap.add_argument("--perfil", default=os.path.join(os.environ["APPDATA"], "LibreOffice", "4", "user"),
                help="carpeta user del perfil; por defecto la del perfil real")
ap.add_argument("--tema", default="aquarius", choices=["aquarius", "dark-castle"],
                help="paleta a aplicar desde mejoras\\aquarius_theme.json (defecto: aquarius)")
_args = ap.parse_args()
PERFIL = os.path.abspath(_args.perfil)
XCU = os.path.join(PERFIL, "registrymodifications.xcu")
_RUTA_TEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mejoras", "aquarius_theme.json")
with open(_RUTA_TEMA, encoding="utf-8") as _f:
    _TEMA_JSON = json.load(_f)
SECCION = _TEMA_JSON if _args.tema == "aquarius" else _TEMA_JSON["dark_castle"]
ESQUEMA = SECCION["scheme_name"]

# Guarda F2.3: reutiliza la consulta compartida de mejoras\ui_guard.py (wmic -> Get-CimInstance,
# con timeouts; fallo total de consulta o linea de comando ilegible = perfil en uso, fail-closed).
# La ruta se deriva de __file__ para que funcione con el Python del sistema desde la raiz del repo.
_mejoras = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mejoras")
if _mejoras not in sys.path:
    sys.path.insert(0, _mejoras)
from ui_guard import soffice_usa_perfil as _soffice_usa_perfil  # noqa: E402

_en_uso, _detalle = _soffice_usa_perfil(PERFIL)
if _en_uso:
    sys.exit("LibreOffice sigue abierto con EL PERFIL destino (%s): ciérralo primero. %s"
             % (PERFIL, "; ".join(_detalle[-1:]) if _detalle else ""))

def hx(c):
    return int(c.lstrip("#"), 16)

# Paleta completa (documento + interfaz + autores) y visibilidad, desde la fuente unica.
# AQUARIUS: ver "palette"/"visibles" en la raiz; dark-castle: la paleta legacy en "dark_castle".
colores = dict(SECCION["palette"])
visibles = {k: bool(v) for k, v in SECCION["visibles"].items()}

plantilla = "file:///" + os.path.join(PERFIL, "template", SECCION["template_filename"]).replace("\\", "/").replace(" ", "%20")

def item(path, props):
    # una propiedad por <item>, igual que las escribe LibreOffice
    return "\n".join('<item oor:path="%s"><prop oor:name="%s" oor:op="fuse"><value>%s</value></prop></item>' % (path, n, v)
                     for n, v in props)

raiz = "/org.openoffice.Office.UI/ColorScheme/ColorSchemes/org.openoffice.Office.UI:ColorScheme['%s']" % ESQUEMA
nuevos = []
# El esquema es un elemento de un conjunto: hay que crearlo como <node oor:op="replace">,
# si no LibreOffice ignora sus colores y al cerrar los borra.
hijos = ""
for nombre, color in colores.items():
    props = '<prop oor:name="Color" oor:op="fuse"><value>%d</value></prop>' % hx(color)
    if nombre in visibles:
        props = '<prop oor:name="IsVisible" oor:op="fuse"><value>%s</value></prop>' % (
            "true" if visibles[nombre] else "false") + props
    hijos += '<node oor:name="%s" oor:op="fuse">%s</node>' % (nombre, props)
nodo_esquema = ('<item oor:path="/org.openoffice.Office.UI/ColorScheme/ColorSchemes">'
                '<node oor:name="%s" oor:op="replace">%s</node></item>' % (ESQUEMA, hijos))
nuevos.append(item("/org.openoffice.Office.UI/ColorScheme", [("CurrentColorScheme", ESQUEMA)]))
nuevos.append(item("/org.openoffice.Office.Common/Appearance", [
    ("LibreOfficeTheme", 1),            # 1 = colores propios para la interfaz
    ("ApplicationAppearance", 2),       # 2 = oscuro
    ("UseOnlyWhiteDocBackground", "false"),
]))
nuevos.append(item("/org.openoffice.Office.Common/Misc", [("SymbolStyle", "sifr_dark_svg")]))
nuevos.append(item("/org.openoffice.Setup/Office/Factories/org.openoffice.Setup:Factory['com.sun.star.text.TextDocument']",
                   [("ooSetupFactoryTemplateFile", plantilla)]))

texto = open(XCU, encoding="utf-8").read()
lineas = texto.split("\n")
claves = set()
for n in nuevos:
    path = re.search(r'oor:path="([^"]+)"', n).group(1)
    for nom in re.findall(r'oor:name="([^"]+)"', n):
        claves.add((path, nom))

def sobra(linea):
    m = re.match(r'<item oor:path="([^"]+)"><prop oor:name="([^"]+)"', linea)
    return bool(m) and (m.group(1), m.group(2)) in claves

def esquema_viejo(linea):
    return ESQUEMA in linea and "ColorScheme" in linea and "CurrentColorScheme" not in linea

limpias = [l for l in lineas if not sobra(l) and not esquema_viejo(l)]
i = max(k for k, l in enumerate(limpias) if "</oor:items>" in l)
final = limpias[:i] + [nodo_esquema] + nuevos + limpias[i:]
salida = "\n".join(final)
# Guardas antes de escribir: un solo nodo del esquema y XML valido (si LibreOffice reserializo
# el nodo en varias lineas, el filtro por linea no basta y aqui se aborta sin tocar el archivo).
# OJO: tras usar la plantilla, LO crea un nodo del mismo nombre en "Mis plantillas";
# el unico conteo valido es el item ColorSchemes del esquema.
n_esquemas = salida.count('ColorSchemes"><node oor:name="%s"' % ESQUEMA)
if n_esquemas != 1:
    sys.exit("ABORTADO: el esquema '%s' apareceria %d veces; no escribi nada. Revisa el XCU a mano."
             % (ESQUEMA, n_esquemas))
try:
    xml.dom.minidom.parseString(salida)
except Exception as e:
    sys.exit("ABORTADO: el XCU resultante no es XML valido (%s); no escribi nada." % e)
# Respaldo fechado + escritura atomica (temporal en la misma carpeta y renombrar)
respaldo = XCU + ".bak-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
shutil.copy2(XCU, respaldo)
tmp_xcu = XCU + ".tmp"
with open(tmp_xcu, "w", encoding="utf-8", newline="\n") as f:
    f.write(salida)
os.replace(tmp_xcu, XCU)
print("quitadas:", len(lineas) - len(limpias), "agregadas:", len(nuevos), "| respaldo:", respaldo)
