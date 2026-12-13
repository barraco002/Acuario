# Utilidades UNO del arnes de pruebas (recetas B1, B2 y B7 del plan).
# Se importa desde scripts que corren con el Python de LibreOffice:
#   D:\LibreOffice\program\python.exe herramientas\<script>.py
#
#   import lo
#   with lo.Sesion("clon", "lopruebas") as ctx:     # arranca soffice sin ventana y lo cierra al salir
#       print(lo.leer(ctx, "/org.openoffice.Office.Common/Undo", "Steps"))
import os, re, subprocess, sys, time, uno
from com.sun.star.beans import PropertyValue

SOFFICE = r"D:\LibreOffice\program\soffice.exe"
# UserInstallation apunta a la carpeta que CONTIENE "user"
PERFILES = {
    "clon": "file:///D:/temp/lo-pruebas/perfil",
    "real": uno.systemPathToFileUrl(os.path.join(os.environ["APPDATA"], "LibreOffice", "4")),
}


def carpeta_user(perfil):
    """Ruta del sistema de la carpeta user del perfil ("clon", "real" o una URL file:///...)."""
    url = PERFILES.get(perfil, perfil)
    return os.path.join(uno.fileUrlToSystemPath(url), "user")


def pv(nombre, valor):
    p = PropertyValue(); p.Name = nombre; p.Value = valor; return p


def soffice_abierto():
    salida = subprocess.run(["tasklist", "/FI", "IMAGENAME eq soffice.bin"],
                            capture_output=True, text=True, errors="ignore").stdout
    return "soffice.bin" in salida


def fijar_en_xcu(xcu, ruta, prop, valor):
    """Fija un valor en registrymodifications.xcu con LibreOffice CERRADO. Devuelve True si cambio el archivo."""
    with open(xcu, encoding="utf-8", newline="") as f:
        texto = f.read()
    item = '<item oor:path="%s"><prop oor:name="%s" oor:op="fuse"><value>%s</value></prop></item>' % (ruta, prop, valor)
    patron = re.compile(r'<item oor:path="%s"><prop oor:name="%s" oor:op="fuse">.*?</prop></item>'
                        % (re.escape(ruta), re.escape(prop)))
    nuevo = patron.sub(lambda m: item, texto, count=1) if patron.search(texto) else \
        texto.replace("</oor:items>", item + "\n</oor:items>", 1)
    if nuevo != texto:
        with open(xcu, "w", encoding="utf-8", newline="") as f:
            f.write(nuevo)
    return nuevo != texto


def preparar_perfil(perfil):
    """Antes de cada arranque, con o sin GUI (trampa 23). Se niega si el perfil quedo en modo a prueba de errores.
    En un clon ademas apaga el actualizador (si no, baja e instala versiones en D:\\LibreOffice y relanza soffice
    SIN -env:UserInstallation, o sea en el perfil real) y aparta crash\\dump.ini para que no salga el aviso de fallo."""
    url = PERFILES.get(perfil, perfil)
    raiz = uno.fileUrlToSystemPath(url)
    for marca in (os.path.join(raiz, "user", "SafeMode"), os.path.join(raiz, "safemode")):
        if os.path.exists(marca):
            raise SystemExit("El perfil quedo en modo a prueba de errores (%s): no lo arranques. "
                             "Si es un clon, rehazlo (trampa 23)." % marca)
    if url == PERFILES["real"]:
        return
    xcu = os.path.join(raiz, "user", "registrymodifications.xcu")
    if not os.path.exists(xcu):  # perfil nuevo: LibreOffice completa el resto al primer arranque y respeta este archivo
        os.makedirs(os.path.dirname(xcu), exist_ok=True)
        with open(xcu, "w", encoding="utf-8", newline="") as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n<oor:items xmlns:oor="http://openoffice.org/2001/registry"'
                    ' xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                    '\n</oor:items>\n')
    fijar_en_xcu(xcu, "/org.openoffice.Office.Update/Update", "Enabled", "false")
    # Un clon copiado del perfil real guarda rutas absolutas al perfil real (p. ej. la plantilla por defecto de
    # Writer, ooSetupFactoryTemplateFile): las prueba del clon leerian o escribirian archivos del perfil real.
    with open(xcu, encoding="utf-8", newline="") as f:
        texto = f.read()
    if PERFILES["real"] + "/" in texto:
        with open(xcu, "w", encoding="utf-8", newline="") as f:
            f.write(texto.replace(PERFILES["real"] + "/", url.rstrip("/") + "/"))
    aviso = os.path.join(raiz, "crash", "dump.ini")
    # LO reescribe dump.ini en cada arranque; solo hay aviso de fallo pendiente si trae DumpFile=
    if os.path.exists(aviso) and "DumpFile=" in open(aviso, encoding="utf-8", errors="replace").read():
        os.replace(aviso, os.path.join(raiz, "crash", "dump-visto-%d.ini" % int(os.path.getmtime(aviso))))


def perfil_de(ctx):
    """Carpeta user (ruta del sistema) de la instancia conectada."""
    ps = servicio(ctx, "com.sun.star.util.PathSubstitution")
    return uno.fileUrlToSystemPath(ps.substituteVariables("$(user)", True))


def comprobar_perfil(ctx, perfil):
    """Se niega a seguir si la pipe la atiende una instancia de otro perfil (trampa 23)."""
    real, esperado = (os.path.normcase(os.path.normpath(p)) for p in (perfil_de(ctx), carpeta_user(perfil)))
    if real != esperado:
        raise SystemExit("La pipe la atiende otro perfil (%s, no %s): no sigo (trampa 23)." % (real, esperado))


def arrancar(perfil="clon", pipe="lopruebas"):
    """Lanza soffice sin ventana con el perfil dado. Nunca con el perfil real si la GUI esta abierta (R4)."""
    if perfil == "real" and soffice_abierto():
        raise SystemExit("LibreOffice esta abierto: pide al usuario que lo cierre antes de tocar el perfil real (R1, R4).")
    preparar_perfil(perfil)
    url = PERFILES.get(perfil, perfil)
    return subprocess.Popen([SOFFICE, "-env:UserInstallation=" + url, "--headless", "--invisible",
                             "--norestore", "--nologo", "--nodefault",
                             "--accept=pipe,name=%s;urp;" % pipe])


def conectar(pipe="lopruebas", segundos=90):
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
    for _ in range(segundos):
        try:
            return resolver.resolve("uno:pipe,name=%s;urp;StarOffice.ComponentContext" % pipe)
        except Exception:
            time.sleep(1)
    raise SystemExit("No conecte con soffice (pipe %s)" % pipe)


def servicio(ctx, nombre):
    return ctx.ServiceManager.createInstanceWithContext(nombre, ctx)


def escritorio(ctx):
    return servicio(ctx, "com.sun.star.frame.Desktop")


def terminar(ctx, proceso=None, segundos=60):
    try:
        escritorio(ctx).terminate()
    except Exception:
        pass  # al cerrarse se corta el puente: es normal
    if proceso is not None:
        try:
            proceso.wait(segundos)
        except subprocess.TimeoutExpired:
            print("AVISO: soffice no termino en %d s" % segundos, file=sys.stderr)


class Sesion:
    """with Sesion(perfil, pipe) as ctx: ...  Con reusar=True se conecta a un soffice ya abierto y no lo cierra."""

    def __init__(self, perfil="clon", pipe="lopruebas", reusar=False):
        self.perfil, self.pipe, self.reusar = perfil, pipe, reusar
        self.proceso = self.ctx = None

    def __enter__(self):
        if not self.reusar:
            self.proceso = arrancar(self.perfil, self.pipe)
        self.ctx = conectar(self.pipe)
        comprobar_perfil(self.ctx, self.perfil)
        return self.ctx

    def __exit__(self, *_):
        if not self.reusar:
            terminar(self.ctx, self.proceso)
        return False


def config(ctx, ruta, escribir=False):
    prov = servicio(ctx, "com.sun.star.configuration.ConfigurationProvider")
    svc = ("com.sun.star.configuration.ConfigurationUpdateAccess" if escribir
           else "com.sun.star.configuration.ConfigurationAccess")
    return prov.createInstanceWithArguments(svc, (pv("nodepath", ruta),))


def leer(ctx, ruta, propiedad):
    return config(ctx, ruta).getByName(propiedad)


def url_macro(nombre, biblioteca="Escritura", modulo="Escritura"):
    return "vnd.sun.star.script:%s.%s.%s?language=Basic&location=application" % (biblioteca, modulo, nombre)


def ejecutar_macro(ctx, nombre, args=(), biblioteca="Escritura", modulo="Escritura"):
    """Ojo: un error de Basic invocado asi NO lanza excepcion, devuelve vacio. Comprueba el valor (B7)."""
    prov = servicio(ctx, "com.sun.star.script.provider.MasterScriptProviderFactory").createScriptProvider("")
    return prov.getScript(url_macro(nombre, biblioteca, modulo)).invoke(tuple(args), (), ())[0]


def cerrar_gui(pipe):
    """Cierra un soffice de PRUEBA que escucha en `pipe` (GUI del clon), descartando cambios de sus documentos.
    La GUI del usuario no escucha en ningun pipe. Excepcion (trampa 23): el actualizador relanza soffice en el perfil
    real con los argumentos de la prueba, pipe incluida; a esa instancia no la cierra."""
    ctx = conectar(pipe, 15)
    if os.path.normcase(os.path.normpath(perfil_de(ctx))) == os.path.normcase(os.path.normpath(carpeta_user("real"))):
        raise SystemExit("La pipe %s la atiende una instancia con el perfil REAL: no la cierro (trampa 23)." % pipe)
    comps = escritorio(ctx).Components.createEnumeration()
    while comps.hasMoreElements():
        try:
            comps.nextElement().setModified(False)
        except Exception:
            pass
    terminar(ctx)


def plantillas_de_usuario(ctx):
    """Lista lo que el gestor de plantillas muestra como grupos y plantillas (jerarquia vnd.sun.star.hier)."""
    servicio(ctx, "com.sun.star.frame.DocumentTemplates").update()
    sfa = servicio(ctx, "com.sun.star.ucb.SimpleFileAccess")
    salida = {}

    def recorrer(url, nivel):
        for x in sfa.getFolderContents(url, True):
            if sfa.isFolder(x) and nivel < 3:
                recorrer(x, nivel + 1)
            else:
                salida.setdefault(uno.fileUrlToSystemPath(url) if url.startswith("file:") else
                                  uno_decodificar(url.rsplit("/", 1)[-1]), []).append(uno_decodificar(x.rsplit("/", 1)[-1]))
    recorrer("vnd.sun.star.hier:/templates", 0)
    return salida


def uno_decodificar(s):
    from urllib.parse import unquote
    return unquote(s)


def abrir_oculto(ctx, ruta_o_url, *propiedades):
    """Abre un documento oculto. ruta_o_url: ruta del sistema, URL file:/// o private:factory/swriter."""
    url = ruta_o_url
    if not (url.startswith("file:") or url.startswith("private:")):
        url = uno.systemPathToFileUrl(os.path.abspath(url))
    return escritorio(ctx).loadComponentFromURL(url, "_blank", 0, (pv("Hidden", True),) + tuple(propiedades))


if __name__ == "__main__":
    # D:\LibreOffice\program\python.exe herramientas\lo.py cerrar <pipe>       cierra la GUI de prueba de ese pipe
    # D:\LibreOffice\program\python.exe herramientas\lo.py plantillas <pipe>   grupos y plantillas del gestor
    if len(sys.argv) == 3 and sys.argv[1] == "cerrar":
        cerrar_gui(sys.argv[2])
        print("cerrado")
    elif len(sys.argv) == 3 and sys.argv[1] == "plantillas":
        for grupo, lista in plantillas_de_usuario(conectar(sys.argv[2], 15)).items():
            print(grupo)
            for x in lista:
                print("    " + x)
    elif len(sys.argv) == 3 and sys.argv[1] == "preparar":
        # antes de abrir un clon con GUI desde PowerShell (trampa 23)
        preparar_perfil(sys.argv[2])
        print("perfil listo:", carpeta_user(sys.argv[2]))
    else:
        print("uso: lo.py cerrar|plantillas <pipe>  |  lo.py preparar clon|<URL file:///>")
