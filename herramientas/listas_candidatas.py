# T0.6: listas candidatas para el Gate 0. Solo lee copias:
#   D:\temp\lo-pruebas\boveda\**\*.md y D:\temp\lo-pruebas\docs\texto-vigente.md
# Python de LibreOffice (usa el corrector es-PE por UNO; arranca su propio soffice sobre el clon):
#   D:\LibreOffice\program\python.exe herramientas\listas_candidatas.py [--pipe lolistas]
# Escribe en listas\ (UTF-8 sin BOM, separador ;):
#   tildes.csv          incorrecta;correcta;frecuencia;origen        (T5.3)
#   nombres-propios.csv palabra;frecuencia;contexto                  (T5.2)
#   frases-legales.csv  abreviatura;frase;frecuencia                 (T5.4)
import argparse, collections, csv, glob, os, re, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
PROYECTO = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
import lo  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BOVEDA = r"D:\temp\lo-pruebas\boveda"
TESIS = r"D:\temp\lo-pruebas\docs\texto-vigente.md"
LANG_PE = 0x280A   # es-PE; el corrector de LinguServiceManager pide el idioma como LANGID (trampa 17)
LETRAS = "A-Za-zÁÉÍÓÚÜÑáéíóúüñ"
TOKEN = re.compile("[%s]+" % LETRAS)
# En frases legales, "2195-2011-Ucayali" o "010-93-JUS" son una sola palabra.
TOKEN_FRASE = re.compile("[0-9%s°º]+(?:-[0-9%s]+)*" % (LETRAS, LETRAS))
NO_USAR = {"caca", "culo", "pene", "puta", "puto", "cojo", "mear", "pedo"}   # abreviaturas que no conviene sugerir
TILDES = str.maketrans("áéíóúüÁÉÍÓÚÜ", "aeiouuAEIOUU")   # la ñ no se toca
BASE = ("después también además así aquí ahí allí jamás según través día días país raíz ningún algún común "
        "razón corazón canción línea página cadáver sótano habitación sillón vacía párrafo párrafos método debería "
        "podría tendría código jurídico jurídica jurídicos jurídicas casación análisis hipótesis metodología "
        "carácter régimen cónyuge ilícito autónomo").split()
# Falsos positivos verificados en los textos reales del usuario:
# - "alien" en Magos-.md es el sustantivo "alien" (extraterrestre), no el subjuntivo "alíen" (de aliar).
# - "Hervias" en la tesis es el apellido del jurista Rómulo Morales Hervias (sin tilde), no el verbo "hervías".
EXCLUIR_TILDES = {"alien", "hervias"}
# Nombres propios solo en mayuscula (p. ej. "Maria" en Biblia.md -> "María").
SOLO_MAYUSCULA = {"maria": ("Maria", "María")}
# Palabras comunes en ingles en dialogos bilingües y erratas reales que el corrector SI debe seguir marcando:
EXCLUIR_NOMBRES = {
    "What", "Huh", "But", "Damn", "Good", "Hah", "Wow", "Pasted", "Plugins", "Importer",
    "Eats", "Hey", "Hmph", "Jeez", "Leave", "Okay", "Rapist", "Tiktok", "Uber", "Yeah", "You", "Yup", "Agh", "Ahm",
    "Rodriguez", "Diaz", "Chavarry", "Huamano", "Lumianaria", "Belzebu",
}
# Nombres propios verificados del autor, su tesis UNFV y su universo narrativo (incluidos los de frecuencia 1):
NOMBRES_EXTRA = [
    ("Josehp", "tesis: nombre del autor en la carátula aprobada («Josehp» no se corrige)"),
    ("Brayan", "tesis: segundo nombre del autor"),
    ("Povis", "tesis: segundo apellido del autor (Sánchez Povis)"),
    ("Villarreal", "tesis: Universidad Nacional Federico Villarreal"),
    ("Hervias", "tesis: apellido del jurista Rómulo Morales Hervias"),
    ("Gonzales", "tesis: apellido del jurista Gunther Gonzales Barrón"),
    ("Elder", "tesis: nombre del asesor Elder Jaime Miranda Aburto"),
    ("Aburto", "tesis: segundo apellido del asesor"),
    ("Loayza", "tesis: apellido citado en antecedentes/jurisprudencia"),
    ("Maita", "tesis: apellido citado en antecedentes"),
    ("Momboy", "tesis: apellido citado en antecedentes"),
    ("Mosqueira", "tesis: apellido citado en doctrina"),
    ("Tintaya", "tesis: apellido citado en antecedentes"),
    ("Distrital", "tesis: Corte/Fiscalía Distrital"),
    ("Subcategorías", "tesis: término metodológico de la matriz"),
    ("Kylian", "notas: personaje de Biblia.md"),
    ("Ellie", "notas: personaje"),
    ("Darién", "notas: variante acentuada del personaje Darien"),
    ("Stacy", "notas: personaje"),
    ("Tiferet", "notas: sefirá cabalística (variante de Tifaret)"),
    ("Binah", "notas: sefirá cabalística"),
    ("Apsu", "notas: deidad primordial mesopotámica en el relato"),
    ("Tiamat", "notas: deidad primordial mesopotámica en el relato"),
    ("Hyliaco", "notas: término gnóstico del universo narrativo"),
    ("Hyliacos", "notas: plural de término gnóstico del universo narrativo"),
    ("Viridyacon", "notas: nombre propio del universo narrativo"),
    ("Voorh", "notas: nombre propio del universo narrativo"),
    ("Bowley", "notas: Al Bowley (intérprete de Heartaches)"),
    ("Eraserhead", "notas: referencia cinematográfica"),
    ("Lynch", "notas: David Lynch"),
    ("alien", "notas: sustantivo 'alien' usado en Magos-.md"),
    ("aliens", "notas: plural 'aliens' usado en Magos-.md"),
]
# Lista del plan (T5.4) mas conectores que dejaban frases cortadas ("... futuro como").
VACIAS = set(("de la el los las y en a que del por con para se su al lo un una "
              "como o e ni sus este esta esto ese esa sin sobre entre es son fue ha").split())
LANG_EN = 0x0409  # en-US: marca palabras que tambien son inglesas


def sin_tildes(s):
    return s.translate(TILDES)


def limpiar_md(texto):
    texto = re.sub(r"https?://\S+", " ", texto)
    texto = re.sub(r"!\[\[[^\]]*\]\]", " ", texto)   # incrustados de Obsidian: ![[Pasted image ...]]
    texto = re.sub(r"```.*?```", " ", texto, flags=re.S)
    return texto


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipe", default="lolistas")
    ap.add_argument("--perfil", default="clon")
    a = ap.parse_args()

    textos = []  # (origen, texto)
    notas = sorted(glob.glob(os.path.join(BOVEDA, "**", "*.md"), recursive=True))
    for ruta in notas:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            textos.append(("notas", limpiar_md(f.read())))
    with open(TESIS, encoding="utf-8", errors="replace") as f:
        tesis = limpiar_md(f.read())
    textos.append(("tesis", tesis))
    titulos = {t for ruta in notas for t in TOKEN.findall(os.path.splitext(os.path.basename(ruta))[0])}
    print("Notas: %d | caracteres de la tesis: %d" % (len(notas), len(tesis)))

    os.makedirs(os.path.join(PROYECTO, "listas"), exist_ok=True)
    with lo.Sesion(a.perfil, a.pipe) as ctx:
        sp = lo.servicio(ctx, "com.sun.star.linguistic2.LinguServiceManager").getSpellChecker()
        cache_v, cache_a = {}, {}

        def valida(w):
            if w not in cache_v:
                cache_v[w] = bool(sp.isValid(w, LANG_PE, ()))
            return cache_v[w]

        def alternativas(w):
            if w not in cache_a:
                r = sp.spell(w, LANG_PE, ())
                cache_a[w] = list(r.getAlternatives()) if r else []
            return cache_a[w]

        def nota(w):
            try:
                return "revisar: tambien es palabra inglesa" if sp.isValid(w, LANG_EN, ()) else ""
            except Exception:
                return ""

        def correccion_unica(w):
            """La unica alternativa del corrector que es w con tildes (en minuscula), o None."""
            if valida(w):
                return None
            buenas = sorted({x for x in alternativas(w) if x == x.lower() and x != w and sin_tildes(x) == w})
            return buenas[0] if len(buenas) == 1 else None

        # ---- tildes.csv (T5.3)
        frec, origen = collections.Counter(), collections.defaultdict(set)
        for org, texto in textos:
            for t in TOKEN.findall(texto):
                w = t.lower()
                if len(w) >= 3 and w == sin_tildes(w):
                    frec[w] += 1
                    origen[w].add(org)
        tildes = {}
        for w in frec:
            if w in EXCLUIR_TILDES:
                continue
            c = correccion_unica(w)
            if c:
                tildes[w] = [c, frec[w], "+".join(sorted(origen[w])), nota(w)]
        for c in BASE:
            w = sin_tildes(c)
            if w in EXCLUIR_TILDES:
                continue
            if w in tildes:
                tildes[w][2] += "+lista base"
            elif correccion_unica(w) == c:
                tildes[w] = [c, frec.get(w, 0), "lista base", nota(w)]
        filas_t_raw = []
        for w, v in tildes.items():
            if w in SOLO_MAYUSCULA:
                inc, cor = SOLO_MAYUSCULA[w]
                filas_t_raw.append([inc, cor, v[1], v[2], "nombre propio"])
            else:
                filas_t_raw.append([w] + v)
        filas_t = sorted(filas_t_raw, key=lambda f: (-f[2], f[0].lower()))
        escribir("tildes.csv", ["incorrecta", "correcta", "frecuencia", "origen", "nota"], filas_t)

        # ---- nombres-propios.csv (T5.2)
        frec_n, contexto = collections.Counter(), {}
        for org, texto in textos:
            for m in TOKEN.finditer(texto):
                t = m.group(0)
                if len(t) >= 3 and t[0].isupper() and not t.isupper():
                    frec_n[t] += 1
                    if t not in contexto:
                        trozo = texto[max(0, m.start() - 35): m.end() + 35]
                        contexto[t] = "%s: …%s…" % (org, re.sub(r"\s+", " ", trozo).strip())
        filas_n, vistos_n = [], set()
        for t, n in frec_n.items():
            if t in EXCLUIR_NOMBRES:
                continue
            if valida(t) or valida(t.lower()):
                continue
            if n < 2 and t not in titulos:
                continue
            w = t.lower()
            if w not in EXCLUIR_TILDES and (w in tildes or any(sin_tildes(x).lower() == w for x in alternativas(t))):
                continue   # solo le falta una tilde: va a tildes.csv
            filas_n.append([t, n, contexto[t], nota(t)])
            vistos_n.add(t)
        for palabra_extra, ctx_extra in NOMBRES_EXTRA:
            if palabra_extra not in vistos_n and not valida(palabra_extra):
                filas_n.append([palabra_extra, max(1, frec_n.get(palabra_extra, 1)), ctx_extra, ""])
                vistos_n.add(palabra_extra)
        filas_n.sort(key=lambda f: (-f[1], f[0].lower()))
        escribir("nombres-propios.csv", ["palabra", "frecuencia", "contexto", "nota"], filas_n)

        # ---- frases-legales.csv (T5.4), solo de la tesis
        cont, formas = collections.Counter(), collections.defaultdict(collections.Counter)
        tesis_f = re.sub(r"\bN\.\s?[°º]", "N°", tesis)   # que "N.°" no corte la frase en el punto
        for seg in re.split(r"[.,;:()\[\]«»\"“”¿?¡!\n—–]+", tesis_f):
            pal = TOKEN_FRASE.findall(seg)
            low = [p.lower() for p in pal]
            for n in range(3, 8):
                for i in range(len(low) - n + 1):
                    g = low[i:i + n]
                    if g[0] in VACIAS or g[-1] in VACIAS:
                        continue
                    frase = " ".join(g)
                    if len(frase) < 20:
                        continue
                    cont[frase] += 1
                    formas[frase][" ".join(pal[i:i + n])] += 1
        frecuentes = {f: c for f, c in cont.items() if c >= 4}
        quedan = [f for f in frecuentes
                  if not any(len(g) > len(f) and frecuentes[g] == frecuentes[f] and (" %s " % f) in (" %s " % g)
                             for g in frecuentes)]
        quedan.sort(key=lambda f: (-frecuentes[f] * len(f), f))
        atc = lo.servicio(ctx, "com.sun.star.text.AutoTextContainer")
        usadas = {x.lower() for nombre in atc.ElementNames for x in atc.getByName(nombre).ElementNames}
        filas_f = []
        for f in quedan[:30]:
            utiles = [p for p in f.split() if p not in VACIAS] or f.split()
            ini = lambda p: re.match(r"\d+", p).group(0) if p[0].isdigit() else p.rstrip("°º")[0]
            abrev, n = "".join(ini(p) for p in utiles), 1
            while (abrev in usadas or abrev in NO_USAR) and n < len(utiles[0]):
                n += 1   # si choca: mas letras de la primera palabra (calificacion del arrendatario -> caa)
                abrev = utiles[0][:n] + "".join(ini(p) for p in utiles[1:])
            base, k = abrev, 2
            while abrev in usadas:
                abrev, k = "%s%d" % (base, k), k + 1
            usadas.add(abrev)
            frase = formas[f].most_common(1)[0][0].replace("N°", "N.°")
            filas_f.append([abrev, frase, frecuentes[f]])
        escribir("frases-legales.csv", ["abreviatura", "frase", "frecuencia"], filas_f)


def escribir(nombre, encabezado, filas):
    ruta = os.path.join(PROYECTO, "listas", nombre)
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\n")
        w.writerow(encabezado)
        w.writerows(filas)
    print("%s: %d filas" % (nombre, len(filas)))


if __name__ == "__main__":
    main()
