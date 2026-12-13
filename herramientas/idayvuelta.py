# T2.1 (v3): ida y vuelta de las notas de Obsidian por el puente Markdown de LibreOffice.
# Python de LibreOffice:
#   D:\LibreOffice\program\python.exe herramientas\idayvuelta.py [--origen ...] [--destino ...] [--crudo]
# Lee las COPIAS de D:\temp\lo-pruebas\boveda y escribe en D:\temp\lo-pruebas\idayvuelta:
#   <nota>.md          = abrir el original en LO y guardarlo como Markdown (primera vuelta)
#   vuelta2\<nota>.md  = abrir esa salida y guardarla otra vez (para comprobar estabilidad)
# Por defecto usa el puente de alta fidelidad instalado en el perfil (`motor_escritura.py`); con --crudo usa el filtro nativo.
# Nunca escribe en la boveda real (R9).
import argparse, glob, os, shutil, sys
import uno

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import lo  # noqa: E402

PROHIBIDO = os.path.normcase(r"D:\OBsid")


def url(ruta):
    return uno.systemPathToFileUrl(os.path.abspath(ruta))


def py_user(ctx, fn, *args):
    prov = lo.servicio(ctx, "com.sun.star.script.provider.MasterScriptProviderFactory").createScriptProvider("")
    uri = "vnd.sun.star.script:motor_escritura.py$%s?language=Python&location=user" % fn
    return prov.getScript(uri).invoke(tuple(args), (), ())[0]


def vuelta(ctx, origen, destino, crudo=False):
    if crudo:
        doc = lo.abrir_oculto(ctx, origen, lo.pv("FilterName", "Markdown"))
        if doc is None:
            return "no abrio"
        try:
            doc.storeToURL(url(destino), (lo.pv("FilterName", "Markdown"), lo.pv("Overwrite", True)))
            return "ok (%d parrafos)" % sum(1 for _ in doc.Text.createEnumeration())
        finally:
            doc.close(True)
    doc = py_user(ctx, "abrir_markdown_obsidian", os.path.abspath(origen), True, os.path.dirname(os.path.abspath(origen)))
    if doc is None:
        return "no abrio"
    try:
        err = py_user(ctx, "exportar_markdown_obsidian", doc, os.path.abspath(destino))
        if err:
            return err
        return "ok (%d parrafos)" % sum(1 for _ in doc.Text.createEnumeration())
    finally:
        doc.close(True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--origen", default=r"D:\temp\lo-pruebas\boveda")
    ap.add_argument("--destino", default=r"D:\temp\lo-pruebas\idayvuelta")
    ap.add_argument("--pipe", default="loidayvuelta")
    ap.add_argument("--crudo", action="store_true", help="usar el filtro Markdown nativo sin el puente de alta fidelidad")
    a = ap.parse_args()
    for ruta in (a.origen, a.destino):
        if os.path.normcase(os.path.abspath(ruta)).startswith(PROHIBIDO):
            raise SystemExit("R9: nada de la boveda real (%s)" % ruta)
    if os.path.isdir(a.destino):
        shutil.rmtree(a.destino)
    segunda = os.path.join(a.destino, "vuelta2")
    os.makedirs(segunda, exist_ok=True)

    with lo.Sesion("clon", a.pipe) as ctx:
        for origen in sorted(glob.glob(os.path.join(a.origen, "*.md"))):
            nombre = os.path.basename(origen)
            uno_ = os.path.join(a.destino, nombre)
            dos = os.path.join(segunda, nombre)
            r1 = vuelta(ctx, origen, uno_, a.crudo)
            r2 = vuelta(ctx, uno_, dos, a.crudo) if os.path.exists(uno_) else "sin primera vuelta"
            print("%-55s %7d B | vuelta 1: %-18s %7s B | vuelta 2: %s" % (
                nombre, os.path.getsize(origen), r1,
                os.path.getsize(uno_) if os.path.exists(uno_) else "-", r2))


if __name__ == "__main__":
    main()
