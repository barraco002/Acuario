# -*- coding: utf-8 -*-
# Fase 5 del plan: diccionario personal (T5.2, G4), tildes automaticas (T5.3, G3) y autotexto legal (T5.4, G5).
# Python de LibreOffice:
#   D:\LibreOffice\program\python.exe mejoras\aplicar_idioma.py [--perfil clon|real] [--pipe P]
#                                     [--gate datos\gate.json] [--forzar] [--quitar] [--sin-pruebas]
# Usa las listas de listas\*.csv tal como queden despues del Gate (el usuario borra las filas que no quiere).
# Sin respuesta en el Gate, esa parte queda PENDIENTE; --forzar aplica las tres (solo para probar en el clon).
# Lo agregado se anota en datos\aplicado-idioma-<perfil>.json (o --registro) para poder quitarlo: --quitar.
# Con --perfil real exige LibreOffice cerrado (R1). El archivo de autocorreccion se escribe ANTES de arrancar
# soffice (B11: con LO cerrado), partiendo del archivo del usuario si existe o del de la instalacion.
import argparse, csv, json, os, re, shutil, sys, zipfile
import xml.dom.minidom
from xml.sax.saxutils import quoteattr
import uno
from com.sun.star.lang import Locale

PROYECTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROYECTO, "herramientas"))
import lo  # noqa: E402

PE = Locale("es", "PE", "")
LANG_PE = 0x280A
LISTAS = os.path.join(PROYECTO, "listas")
ACOR_INSTALACION = r"D:\LibreOffice\share\autocorr\acor_es.dat"
ACOR_USUARIO = "acor_es-PE.dat"
DICCIONARIO = "escritura.dic"
NS_BL = "http://openoffice.org/2001/block-list"


def leer_csv(nombre):
    with open(os.path.join(LISTAS, nombre), encoding="utf-8-sig", newline="") as f:
        return [fila for fila in csv.DictReader(f, delimiter=";")]


def decision(gate, clave, forzar):
    if forzar:
        return True
    v = gate.get(clave)
    return None if v is None else bool(v)


# ---------------- T5.3 tildes: archivo de autocorreccion (sin soffice) ----------------
def bloques_de(datos_xml):
    dom = xml.dom.minidom.parseString(datos_xml)
    return [(b.getAttribute("block-list:abbreviated-name"), b.getAttribute("block-list:name"))
            for b in dom.getElementsByTagName("block-list:block")]


def escribir_acor(destino, origen, quitar, agregar, restaurar=()):
    """Copia el ZIP de origen entrada por entrada (mismo orden y compresion; mimetype primero y sin comprimir)
    y reescribe solo DocumentList.xml: quita las abreviaturas de `quitar`, restaura `restaurar` y aplica `agregar`
    (sobrescribiendo entradas de fabrica que chocan, como `mostro -> monstruo` por `mostro -> mostró`)."""
    with zipfile.ZipFile(origen) as zin:
        infos = zin.infolist()
        contenidos = {i.filename: zin.read(i.filename) for i in infos}
    mapa_agregar = dict(agregar)
    mapa_restaurar = dict(restaurar)
    reemplazadas = {}
    bloques = []
    for a, c in bloques_de(contenidos["DocumentList.xml"]):
        if a in quitar:
            if a in mapa_restaurar:
                bloques.append((a, mapa_restaurar[a]))
            continue
        if a in mapa_agregar and mapa_agregar[a] != c:
            reemplazadas[a] = c
            bloques.append((a, mapa_agregar[a]))
            continue
        bloques.append((a, c))
    existentes = {a for a, _ in bloques}
    nuevos = [(a, c) for a, c in agregar if a not in existentes]
    bloques += nuevos
    xml_txt = ('<?xml version="1.0" encoding="UTF-8"?>\n<block-list:block-list xmlns:block-list="%s">' % NS_BL +
               "".join('<block-list:block block-list:abbreviated-name=%s block-list:name=%s/>'
                       % (quoteattr(a), quoteattr(c)) for a, c in bloques) + "</block-list:block-list>")
    xml.dom.minidom.parseString(xml_txt.encode("utf-8"))  # valida
    contenidos["DocumentList.xml"] = xml_txt.encode("utf-8")
    temporal = destino + ".nuevo"
    with zipfile.ZipFile(temporal, "w") as zout:
        for info in infos:
            zout.writestr(info, contenidos[info.filename])
    os.replace(temporal, destino)
    tocadas = [a for a, _ in nuevos] + list(reemplazadas.keys())
    return tocadas, reemplazadas, len(bloques)


def nombres_acor(ruta):
    """Nombres abreviados (abbreviated-name) de un .dat de autocorreccion; set() si no se puede leer."""
    import zipfile
    try:
        with zipfile.ZipFile(ruta) as z:
            xml = z.read("DocumentList.xml").decode("utf-8", "replace")
        return set(re.findall(r'abbreviated-name="([^"]*)"', xml))
    except Exception:
        return set()


def tildes(user, registro, aplicar, quitar):
    destino = os.path.join(user, "autocorr", ACOR_USUARIO)
    previas = registro.get("tildes", [])
    reemp_prev = registro.get("tildes_reemplazadas", {})
    if quitar:
        if previas and os.path.exists(destino):
            escribir_acor(destino, destino, set(previas), [], list(reemp_prev.items()))
            if registro.get("acor_creado") and not registro.get("acor_tenia_entradas_propias"):
                # No borrar el archivo entero si el usuario añadió entradas propias después:
                # solo se borra si lo que queda es exactamente la copia de fábrica.
                extras = nombres_acor(destino) - nombres_acor(ACOR_INSTALACION)
                if extras:
                    print("tildes: quitadas las del registro; se conserva %s con %d entradas propias posteriores (no se borra el archivo)" % (destino, len(extras)))
                else:
                    os.remove(destino)
        print("tildes: quitadas %d entradas" % len(previas))
        registro["tildes"] = []
        registro["tildes_reemplazadas"] = {}
        return
    if not aplicar:
        print("tildes: %s" % ("PENDIENTE (G3 sin respuesta)" if aplicar is None else "no pedidas (G3 = no)"))
        return
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    if not os.path.exists(destino):
        registro["acor_creado"] = True
        registro["acor_tenia_entradas_propias"] = False
        origen = ACOR_INSTALACION
    else:
        origen = destino
    pares = [(f["incorrecta"].strip(), f["correcta"].strip()) for f in leer_csv("tildes.csv") if f["incorrecta"].strip()]
    # LO no corrige la forma con mayuscula inicial ("Despues" a inicio de frase) si solo existe "despues":
    # se agrega tambien esa variante (2026-12-05, prueba L04).
    pares += [(a[:1].upper() + a[1:], c[:1].upper() + c[1:]) for a, c in pares if a[:1].islower()]
    nuevas, reemp, total = escribir_acor(destino, origen, set(), pares)
    for k, v in reemp.items():
        reemp_prev.setdefault(k, v)
    registro["tildes"] = sorted(set(previas) | set(nuevas))
    registro["tildes_reemplazadas"] = reemp_prev
    print("tildes: %d nuevas/actualizadas en %s (%d entradas en total)" % (len(nuevas), destino, total))


# ---------------- T5.2 diccionario y T5.4 autotexto (con soffice) ----------------
def diccionario(ctx, user, registro, aplicar, quitar):
    dl = lo.servicio(ctx, "com.sun.star.linguistic2.DictionaryList")
    d = dl.getDictionaryByName(DICCIONARIO)
    ruta = os.path.join(user, "wordbook", DICCIONARIO)
    if quitar:
        if d is not None:
            dl.removeDictionary(d)
        activar(ctx, dl, sin=DICCIONARIO)
        if os.path.exists(ruta):
            # Quitar SOLO las palabras del registro: las añadidas luego por la GUI se conservan
            propias = {p.lower() for p in registro.get("diccionario", [])}
            lineas = open(ruta, encoding="utf-8-sig").read().splitlines()
            resto = [l for l in lineas[4:] if l.strip() and l.strip().lower() not in propias]
            if resto:
                with open(ruta, "w", encoding="utf-8", newline="\n") as f:
                    f.write("\n".join(lineas[:4] + resto) + "\n")
                print("diccionario: quitadas las del registro; se conservan %d palabras propias posteriores en %s" % (len(resto), ruta))
            else:
                os.remove(ruta)
                print("diccionario: quitado %s" % DICCIONARIO)
        registro["diccionario"] = []
        return []
    if not aplicar:
        print("diccionario: %s" % ("PENDIENTE (G4 sin respuesta)" if aplicar is None else "no pedido (G4 = no)"))
        return []
    if d is None:
        tipo = uno.Enum("com.sun.star.linguistic2.DictionaryType", "POSITIVE")
        d = dl.createDictionary(DICCIONARIO, PE, tipo, uno.systemPathToFileUrl(ruta))
        dl.addDictionary(d)
    d.setActive(True)
    palabras = [f["palabra"].strip() for f in leer_csv("nombres-propios.csv") if f["palabra"].strip()]
    for p in palabras:
        if d.getEntry(p) is None:
            d.add(p, False, "")
    d.store()
    activar(ctx, dl)
    registro["diccionario"] = palabras
    print("diccionario: %d palabras en %s" % (len(palabras), ruta))
    return palabras


def activar(ctx, dl, sin=None):
    """ActiveDictionaries = diccionarios activos (trampa 18: si no, escritura.dic queda apagado al reiniciar)."""
    nodo = lo.config(ctx, "/org.openoffice.Office.Linguistic/General/DictionaryList", escribir=True)
    activos = [x.getName() for x in dl.getDictionaries()
               if x.isActive() and x.getName().endswith(".dic") and x.getName() != sin]
    uno.invoke(nodo, "replaceByName", ("ActiveDictionaries", uno.Any("[]string", tuple(activos))))
    nodo.commitChanges()


def grupo_mytexts(ctx):
    atc = lo.servicio(ctx, "com.sun.star.text.AutoTextContainer")
    nombres = [n for n in atc.ElementNames if n.startswith("mytexts")]
    if not nombres:
        raise SystemExit("No hay grupo de autotexto «mytexts» en este perfil (¿perfil nuevo?): ábrelo una vez en Writer y vuelve a intentarlo.")
    return atc.getByName(nombres[0])


def autotexto(ctx, registro, aplicar, quitar):
    grupo = grupo_mytexts(ctx)
    previas = registro.get("autotexto", [])
    if quitar:
        for a in previas:
            if grupo.hasByName(a):
                grupo.removeByName(a)
        print("autotexto: quitadas %d entradas" % len(previas))
        registro["autotexto"] = []
        return []
    if not aplicar:
        print("autotexto: %s" % ("PENDIENTE (G5 sin respuesta)" if aplicar is None else "no pedido (G5 = no)"))
        return []
    filas = [(f["abreviatura"].strip(), f["frase"].strip()) for f in leer_csv("frases-legales.csv") if f["abreviatura"].strip()]
    doc = lo.abrir_oculto(ctx, "private:factory/swriter")
    hechas, choques = [], []
    try:
        t = doc.Text
        for abrev, frase in filas:
            if grupo.hasByName(abrev):
                if abrev in previas:
                    grupo.removeByName(abrev)       # nuestra: se reemplaza por la version actual de la lista
                else:
                    choques.append(abrev)           # de otro origen: no se pisa
                    continue
            t.setString(frase)
            rango = t.createTextCursor()
            rango.gotoStart(False)
            rango.gotoEnd(True)
            grupo.insertNewByName(abrev, frase[:80], rango)
            hechas.append(abrev)
    finally:
        doc.close(True)
    registro["autotexto"] = sorted(set(previas) | set(hechas))
    print("autotexto: %d entradas en %s%s" % (len(hechas), grupo.getName(),
                                             "; NO se pisaron (ya existían): " + ", ".join(choques) if choques else ""))
    return hechas


# ---------------- pruebas por UNO ----------------
def probar(ctx, registro):
    fallos = 0

    def res(ok, ident, desc, detalle=""):
        nonlocal fallos
        fallos += 0 if ok else 1
        print("%-5s %-5s %s%s" % ("PASS" if ok else "FAIL", ident, desc, ("  -> " + detalle) if detalle else ""))

    sp = lo.servicio(ctx, "com.sun.star.linguistic2.LinguServiceManager").getSpellChecker()
    if registro.get("diccionario"):
        malas = [p for p in registro["diccionario"] if not sp.isValid(p, LANG_PE, ())]
        res(not malas, "L01", "Palabras del diccionario personal válidas (%d)" % len(registro["diccionario"]),
            ", ".join(malas[:10]))
    disp = lo.servicio(ctx, "com.sun.star.frame.DispatchHelper")
    if registro.get("tildes"):
        doc = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            # .uno:AutoFormatApply aplica la tabla de reemplazos al texto ya escrito (columna [M] de las
            # opciones). Tambien pone mayuscula al inicio de frase: por eso las palabras ambiguas van a media frase.
            doc.Text.setString("Mi sotano tiene un cadaver y despues vino. Despues vino. Pero esta mas el si no.")
            disp.executeDispatch(doc.CurrentController.Frame, ".uno:AutoFormatApply", "", 0, ())
            texto = doc.Text.getString()
        finally:
            doc.close(True)
        res("sótano" in texto and "cadáver" in texto, "L02", "Autocorrección: sotano -> sótano, cadaver -> cadáver", texto)
        res("y después vino" in texto, "L03", "despues -> después", texto)
        res("Después vino." in texto, "L04", "Despues (mayúscula inicial) -> Después", texto)
        ambiguas = [w for w in ("está", "más", "él", "sí") if (" %s " % w) in texto]
        res("esta mas el si" in texto and not ambiguas, "L05", "esta, mas, el y si no cambian", texto)
    if registro.get("autotexto"):
        grupo = grupo_mytexts(ctx)
        faltan = [a for a in registro["autotexto"] if not grupo.hasByName(a)]
        res(not faltan, "L06", "Autotextos en el grupo %s (%d)" % (grupo.getName(), len(registro["autotexto"])),
            ", ".join(faltan))
        primera = registro["autotexto"][0]
        doc = lo.abrir_oculto(ctx, "private:factory/swriter")
        try:
            doc.Text.setString("Según la " + primera)
            vc = doc.CurrentController.ViewCursor
            vc.gotoEnd(False)
            disp.executeDispatch(doc.CurrentController.Frame, ".uno:ExpandGlossary", "", 0, ())
            texto = doc.Text.getString()
        finally:
            doc.close(True)
        esperado = grupo.getByName(primera).getString() if hasattr(grupo.getByName(primera), "getString") else ""
        res(texto != "Según la " + primera and (not esperado or esperado in texto), "L07",
            "F3 (.uno:ExpandGlossary) expande '%s'" % primera, texto[:90])
    return fallos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", default="clon")
    ap.add_argument("--pipe", default="loidioma")
    ap.add_argument("--gate", default=os.path.join(PROYECTO, "datos", "gate.json"))
    ap.add_argument("--forzar", action="store_true", help="aplica las tres partes sin Gate (solo para el clon)")
    ap.add_argument("--quitar", action="store_true")
    ap.add_argument("--sin-pruebas", action="store_true")
    ap.add_argument("--registro", help="JSON con lo agregado (por defecto datos\\aplicado-idioma-<perfil>.json)")
    a = ap.parse_args()
    if a.forzar and a.perfil == "real":
        raise SystemExit("--forzar es solo para el clon: en el perfil real manda el Gate")
    if a.perfil == "real" and lo.soffice_abierto():
        raise SystemExit("LibreOffice está abierto: pide al usuario que lo cierre (R1).")
    user = lo.carpeta_user(a.perfil)
    ruta_reg = a.registro or os.path.join(PROYECTO, "datos", "aplicado-idioma-%s.json"
                                          % (a.perfil if a.perfil in ("clon", "real") else "otro"))
    os.makedirs(os.path.dirname(ruta_reg), exist_ok=True)
    registro = json.load(open(ruta_reg, encoding="utf-8")) if os.path.exists(ruta_reg) else {}
    gate = json.load(open(a.gate, encoding="utf-8")) if os.path.exists(a.gate) else {}

    tildes(user, registro, decision(gate, "G3", a.forzar), a.quitar)
    # Persistir ya: si lo de abajo falla, lo aplicado por tildes queda revertible con --quitar
    with open(ruta_reg, "w", encoding="utf-8") as f:
        json.dump(registro, f, ensure_ascii=False, indent=1)
    with lo.Sesion(a.perfil, a.pipe) as ctx:
        diccionario(ctx, user, registro, decision(gate, "G4", a.forzar), a.quitar)
        autotexto(ctx, registro, decision(gate, "G5", a.forzar), a.quitar)
        with open(ruta_reg, "w", encoding="utf-8") as f:
            json.dump(registro, f, ensure_ascii=False, indent=1)
        fallos = 0 if (a.quitar or a.sin_pruebas) else probar(ctx, registro)
    print("registro:", ruta_reg)
    print("FAIL: %d" % fallos)
    return fallos


if __name__ == "__main__":
    sys.exit(main())
