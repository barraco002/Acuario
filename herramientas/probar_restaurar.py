# -*- coding: utf-8 -*-
# T9.4: prueba restaurar-mejoras.ps1 (-Parcial y -Total) en clones nuevos. Python del sistema:
#   python herramientas\probar_restaurar.py
# No toca el perfil real ni el clon principal: copia el clon a D:\temp\lo-pruebas\perfil-restaurar (Parcial) y a
# perfil-restaurar-total (Total). Salidas en evidencias\restaurar\. Codigo de salida = numero de FAIL.
# La linea base es verificar.py sobre la copia restaurada con -Total, que es byte a byte el respaldo de T0.2, el
# mismo estado que tenia el clon en T0.5 (verificar.py crecio desde entonces, asi que la cuenta 7/23/18 ya no sirve).
import hashlib, os, re, shutil, subprocess, sys, time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOPY = r"D:\LibreOffice\program\python.exe"
SOFFICE = r"D:\LibreOffice\program\soffice.exe"
T = r"D:\temp\lo-pruebas"
CLON = os.path.join(T, "perfil")
PARCIAL = os.path.join(T, "perfil-restaurar")
TOTAL = os.path.join(T, "perfil-restaurar-total")
RESP_PRUEBA = os.path.join(T, "respaldos-prueba")
RESPALDO = os.path.join(RAIZ, "respaldos", "perfil-20261205-0321")
EV = os.path.join(RAIZ, "evidencias", "restaurar")
APA = "Trabajo académico APA 7.ott"
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
fallos = 0
informe = []


def url(ruta):
    return "file:///" + ruta.replace("\\", "/")


REAL_URL = url(os.path.join(os.environ["APPDATA"], "LibreOffice", "4", "user")) + "/"


def nota(texto):
    print(texto, flush=True)
    informe.append(texto)


def res(ok, ident, desc, detalle=""):
    global fallos
    fallos += 0 if ok else 1
    nota("%-5s %-4s %s%s" % ("PASS" if ok else "FAIL", ident, desc, ("  -> %s" % detalle) if detalle else ""))


def decodificar(datos):
    """PowerShell escribe en la pagina OEM y los scripts de Python en UTF-8: decodifica linea por linea."""
    lineas = []
    for linea in datos.split(b"\n"):
        try:
            lineas.append(linea.decode("utf-8"))
        except UnicodeDecodeError:
            lineas.append(linea.decode("cp850", "replace"))
    return "\n".join(lineas).replace("\r", "")


def correr(args, salida, entrada=b"", tope=900):
    try:
        r = subprocess.run(args, input=entrada, capture_output=True, env=ENV, timeout=tope)
        codigo, texto = r.returncode, decodificar(r.stdout + r.stderr)
    except subprocess.TimeoutExpired:
        codigo, texto = -9, "TIEMPO AGOTADO (%d s)" % tope
    with open(os.path.join(EV, salida), "w", encoding="utf-8") as f:
        f.write(texto)
    return codigo, texto


def ps(salida, *args, entrada=b"", tope=900):
    return correr(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                   os.path.join(RAIZ, "restaurar-mejoras.ps1")] + list(args), salida, entrada, tope)


def espejo(de, a):
    r = subprocess.run(["robocopy", de, a, "/MIR", "/R:1", "/W:1", "/NFL", "/NDL", "/NJH", "/NJS", "/NP"],
                       capture_output=True)
    if r.returncode >= 8:
        sys.exit("robocopy %s -> %s: %d" % (de, a, r.returncode))


def repuntar(perfil):
    """registrymodifications.xcu guarda rutas absolutas (la plantilla por defecto): que apunten a la copia misma."""
    xcu = os.path.join(perfil, "user", "registrymodifications.xcu")
    with open(xcu, encoding="utf-8", newline="") as f:
        texto = f.read()
    n = 0
    for viejo in (REAL_URL, url(CLON) + "/user/"):
        n += texto.count(viejo)
        texto = texto.replace(viejo, url(perfil) + "/user/")
    with open(xcu, "w", encoding="utf-8", newline="") as f:
        f.write(texto)
    return n


def verificar(perfil, salida):
    _, texto = correr([LOPY, os.path.join(RAIZ, "herramientas", "verificar.py"), "--perfil", url(perfil),
                       "--pipe", "lorestprueba"], salida)
    estados = {m.group(2): m.group(1) for m in re.finditer(r"^(PASS|FAIL|OMITIDO|AVISO)\s+(\S+)", texto, re.M)}
    m = re.search(r"^Resumen:.*$", texto, re.M)
    return estados, (m.group(0) if m else "sin resumen")


def huellas(carpeta):
    salida = {}
    for raiz, _, archivos in os.walk(carpeta):
        for a in archivos:
            ruta = os.path.join(raiz, a)
            with open(ruta, "rb") as f:
                salida[os.path.relpath(ruta, carpeta)] = hashlib.sha256(f.read()).hexdigest()
    return salida


def lineas_esquema(carpeta_user):
    """Lineas del esquema Dark Castle en registrymodifications.xcu (T6.3 solo cambia esa linea)."""
    with open(os.path.join(carpeta_user, "registrymodifications.xcu"), encoding="utf-8") as f:
        return [l.rstrip("\r\n") for l in f if "Dark Castle" in l and "ColorScheme" in l and "CurrentColorScheme" not in l]


def poner_esquema(carpeta_user, nuevas):
    """Reemplaza la línea del esquema Dark Castle por `nuevas`, como hace T6.3. Devuelve cuántas líneas cambió."""
    xcu = os.path.join(carpeta_user, "registrymodifications.xcu")
    with open(xcu, encoding="utf-8", newline="") as f:
        lineas = f.read().split("\n")
    salida, n = [], 0
    for l in lineas:
        if "Dark Castle" in l and "ColorScheme" in l and "CurrentColorScheme" not in l:
            if n == 0:
                salida.extend(x + ("\r" if l.endswith("\r") else "") for x in nuevas)
            n += 1
        else:
            salida.append(l)
    with open(xcu, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(salida))
    return n


def soffice_en(perfil):
    """True si un soffice.bin usa `perfil` (raiz del perfil o su carpeta user). F2.3: misma consulta
    compartida que ui_guard (wmic -> Get-CimInstance); fallo total de consulta o linea de comando
    ilegible = True (en uso, fail-closed). Conserva el limite de palabra de antes (?![-\\w.]) para
    que perfil-restaurar no cuente como el perfil clon."""
    mejoras = os.path.join(RAIZ, "mejoras")
    if mejoras not in sys.path:
        sys.path.insert(0, mejoras)
    from ui_guard import _lineas_de_comando_soffice

    salida = _lineas_de_comando_soffice()
    if salida is None:
        return True
    objetivos = [url(perfil)]
    if os.path.basename(perfil.rstrip("\\/")).lower() == "user":
        objetivos.append(url(os.path.dirname(perfil.rstrip("\\/"))))
    for linea in salida.splitlines():
        if "CommandLine=" not in linea:
            continue
        cmd = linea.split("=", 1)[1].strip()
        if not cmd:  # soffice ilegible (otro usuario/elevado): ante la duda, en uso
            return True
        if any(re.search(re.escape(o) + r"(?![-\w.])", cmd, re.I) for o in objetivos):
            return True
    return False


def main():
    os.makedirs(EV, exist_ok=True)
    shutil.rmtree(RESP_PRUEBA, ignore_errors=True)
    os.makedirs(RESP_PRUEBA)
    apa_parcial = os.path.join(PARCIAL, "user", "template", APA)

    # Copia con todas las mejoras: Fases 1, 3 y 5 del clon principal, mas la Fase 4 instalada aqui.
    espejo(os.path.join(CLON, "user"), os.path.join(PARCIAL, "user"))
    # T6.3 en la copia: la línea del esquema del perfil real actual. aplicar_tema.py no sirve aquí porque se niega
    # si hay cualquier soffice abierto, aunque sea una instancia de prueba en otro clon.
    n = poner_esquema(os.path.join(PARCIAL, "user"),
                      lineas_esquema(os.path.join(os.environ["APPDATA"], "LibreOffice", "4", "user")))
    autores = any(re.search(r'<node oor:name="Author1"><prop oor:name="Color" oor:op="fuse"><value>\d+</value>', l)
                  for l in lineas_esquema(os.path.join(PARCIAL, "user")))
    res(n == 1 and autores, "R0A", "Colores de autores (T6.3) en la copia, tomados del perfil real", "%d línea(s)" % n)
    nota("Preparación: %d rutas absolutas repuntadas a la copia" % repuntar(PARCIAL))
    reg = os.path.join(T, "aplicado-idioma-restaurar.json")
    shutil.copyfile(os.path.join(RAIZ, "datos", "aplicado-idioma-clon.json"), reg)
    datos = os.path.join(T, "datos-restaurar")
    os.makedirs(datos, exist_ok=True)
    cod, _ = correr([LOPY, os.path.join(RAIZ, "mejoras", "instalar_escritura.py"), "--perfil", url(PARCIAL),
                     "--pipe", "lorestprueba", "--boveda", os.path.join(T, "boveda"), "--datos", datos, "--barra"],
                    "0-instalar-escritura.txt")
    res(cod == 0, "R00", "Escritura (Fase 4, con barra) instalada en la copia", "código %d" % cod)
    antes, resumen = verificar(PARCIAL, "1-verificar-antes.txt")
    nota("Antes de -Parcial: " + resumen)

    # R1: con LibreOffice usando el perfil, el script no hace nada. Trampa 23: perfil preparado antes de arrancar.
    correr([LOPY, os.path.join(RAIZ, "herramientas", "lo.py"), "preparar", url(PARCIAL)], "2a-preparar.txt")
    guardia = subprocess.Popen([SOFFICE, "-env:UserInstallation=" + url(PARCIAL), "--headless", "--invisible",
                                "--norestore", "--nologo", "--nodefault", "--accept=pipe,name=lorestguardia;urp;"])
    for _ in range(60):
        if soffice_en(PARCIAL):
            break
        time.sleep(1)
    cod, texto = ps("2-parcial-con-lo-abierto.txt", "-Parcial", "-Perfil", PARCIAL, "-Respaldos", RESP_PRUEBA,
                    "-RegistroIdioma", reg)
    res(cod == 1 and "abierto" in texto and os.path.exists(apa_parcial) and not os.listdir(RESP_PRUEBA),
        "R01", "Con LibreOffice usando ese perfil no cambia nada", "código %d" % cod)
    correr([LOPY, os.path.join(RAIZ, "herramientas", "lo.py"), "cerrar", "lorestguardia"], "2b-cerrar-guardia.txt")
    guardia.wait(90)

    # -Parcial
    cod, _ = ps("3-parcial.txt", "-Parcial", "-Perfil", PARCIAL, "-Respaldos", RESP_PRUEBA, "-RegistroIdioma", reg)
    res(cod == 0, "R02", "-Parcial termina sin fallos", "código %d" % cod)
    copias = sorted(d for d in os.listdir(RESP_PRUEBA) if d.endswith("-antes-de-restaurar"))
    ultima = os.path.join(RESP_PRUEBA, copias[-1]) if copias else ""
    res(bool(ultima) and os.path.exists(os.path.join(ultima, "user", "template", APA))
        and os.path.exists(os.path.join(ultima, os.path.basename(reg))),
        "R03", "Guardó la copia del perfil y la lista de lo agregado antes de cambiar", ultima or "sin copia")
    user = os.path.join(PARCIAL, "user")
    quedan = [x for x in ("template\\" + APA, "template\\Manuscrito literario.ott", "template\\Escrito judicial.ott",
                          "wordbook\\escritura.dic", "autocorr\\acor_es-PE.dat", "basic\\Escritura",
                          "Scripts\\python\\motor_escritura.py", "Scripts\\python\\aquarius_eventos.py",
                          "Scripts\\python\\pythonpath\\motor_escritura.py", "Scripts\\python\\pythonpath\\__pycache__",
                          "Scripts\\python\\__pycache__")
              if os.path.exists(os.path.join(user, x))]
    res(not quedan, "R04", "Quitó las 3 plantillas nuevas, el diccionario, las tildes, la biblioteca Escritura, "
                           "el motor (puente, pythonpath y .pyc) y aquarius_eventos.py",
        ", ".join(quedan) or "no queda nada")
    dc = huellas(os.path.join(user, "template")).get("Dark Castle.ott")
    dc0 = huellas(os.path.join(RESPALDO, "user", "template")).get("Dark Castle.ott")
    res(dc is not None and dc == dc0, "R05", "Dark Castle.ott volvió a la versión del respaldo de T0.2")
    res(lineas_esquema(user) == lineas_esquema(os.path.join(RESPALDO, "user")), "R11",
        "El esquema Dark Castle volvió a la línea del respaldo de T0.2 (sin los colores de T6.3)")
    despues, resumen = verificar(PARCIAL, "4-verificar-despues-parcial.txt")
    nota("Después de -Parcial: " + resumen)
    cod, _ = ps("5-parcial-otra-vez.txt", "-Parcial", "-Perfil", PARCIAL, "-Respaldos", RESP_PRUEBA,
                "-RegistroIdioma", reg)
    res(cod == 0, "R06", "-Parcial por segunda vez (ya no hay nada que quitar) no falla", "código %d" % cod)

    # -Total
    espejo(os.path.join(CLON, "user"), os.path.join(TOTAL, "user"))
    bak = os.path.join(TOTAL, "user", "backup", "prueba-restaurar.bak")  # como una copia .bak de un documento
    os.makedirs(os.path.dirname(bak), exist_ok=True)
    with open(bak, "w", encoding="utf-8") as f:
        f.write("copia de un documento del usuario")
    apa_total = os.path.join(TOTAL, "user", "template", APA)
    cod, texto = ps("6-total-cancelado.txt", "-Total", "-Perfil", TOTAL, "-Respaldos", RESP_PRUEBA,
                    entrada=b"no\r\n", tope=120)
    res(cod == 0 and "Cancelado" in texto and os.path.exists(apa_total), "R07",
        "-Total sin confirmar no cambia nada", "código %d" % cod)
    cod, _ = ps("7-total.txt", "-Total", "-Perfil", TOTAL, "-Respaldos", RESP_PRUEBA, "-Si")
    res(cod == 0, "R08", "-Total termina sin fallos", "código %d" % cod)
    fuera = "backup" + os.sep  # -Total no toca user\backup
    a = {k: v for k, v in huellas(os.path.join(TOTAL, "user")).items() if not k.startswith(fuera)}
    b = {k: v for k, v in huellas(os.path.join(RESPALDO, "user")).items() if not k.startswith(fuera)}
    distintos = sorted(set(a) ^ set(b)) + sorted(k for k in set(a) & set(b) if a[k] != b[k])
    res(not distintos, "R09", "El perfil quedó idéntico al respaldo de T0.2, fuera de user\\backup (%d archivos)" % len(b),
        ", ".join(distintos[:5]))
    res(os.path.exists(bak), "R12", "-Total no tocó user\\backup (copias .bak de documentos y recuperación)")
    nota("Línea base: %d rutas absolutas repuntadas a la copia" % repuntar(TOTAL))
    base, resumen = verificar(TOTAL, "8-verificar-linea-base.txt")
    nota("Línea base (respaldo de T0.2 = estado de T0.5): " + resumen)
    difs = ["%s: base %s / tras -Parcial %s" % (k, base.get(k, "-"), despues.get(k, "-"))
            for k in sorted(set(base) | set(despues)) if base.get(k) != despues.get(k)]
    res(not difs, "R10", "Tras -Parcial, verificar.py da lo mismo que la línea base", "; ".join(difs))
    cambiadas = sorted(k for k in antes if antes[k] != despues.get(k))
    nota("Comprobaciones que -Parcial devolvió a la base: %d (%s)" % (len(cambiadas), ", ".join(cambiadas)))
    with open(os.path.join(EV, "resumen.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(informe) + "\nFAIL: %d\n" % fallos)
    print("FAIL: %d" % fallos)
    return fallos


if __name__ == "__main__":
    sys.exit(main())
