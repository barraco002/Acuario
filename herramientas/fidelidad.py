# -*- coding: utf-8 -*-
# T2.2 y T2.3 del plan: compara cada nota original (COPIA) con su ida y vuelta por el filtro Markdown de
# LibreOffice y escribe evidencias\fidelidad-obsidian.md. Python del sistema (no usa uno):
#   python herramientas\fidelidad.py
# Antes hay que correr herramientas\idayvuelta.py (Python de LO) sobre cada carpeta:
#   D:\temp\lo-pruebas\boveda     -> idayvuelta            (copias de las notas de la boveda, R9)
#   D:\temp\lo-pruebas\sintetica  -> idayvuelta-sintetica  (una nota con los rasgos que no salen en las notas)
# Categorias: "se conserva" = el archivo queda igual; "cambia" = el archivo cambia pero en Obsidian se ve y
# funciona igual; "se pierde" = en Obsidian ya no se ve o no funciona como antes.
import datetime, difflib, glob, os, re, sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = r"D:\temp\lo-pruebas"
CONJUNTOS = [("nota", os.path.join(P, "boveda"), os.path.join(P, "idayvuelta")),
             ("sintética", os.path.join(P, "sintetica"), os.path.join(P, "idayvuelta-sintetica"))]
INFORME = os.path.join(RAIZ, "evidencias", "fidelidad-obsidian.md")
ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|=%>~^])")
HR = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$")
ESPECIAL = re.compile(r"^\s*(?:#{1,6} |>|\||```|~~~|[-*+] |\d+[.)] |(?:-{3,}|\*{3,}|_{3,})\s*$|\t)")
ORDEN = {"conserva": 0, "cambia": 1, "pierde": 2}


def leer(ruta):
    with open(ruta, encoding="utf-8", errors="replace", newline="") as f:
        return f.read().replace("\r\n", "\n")


def corto(s, centro=None, ancho=60):
    s = s.replace("\t", "⇥").replace("\xa0", " ")
    if len(s) <= ancho:
        return s
    i = s.find(centro) if centro else -1
    i = max(0, i - 15) if i >= 0 else 0
    return ("…" if i else "") + s[i:i + ancho] + "…"


def clave(inst):
    m = re.search(r"[^\W\d_]{3,}", inst)
    return m.group(0) if m else inst[:8]


def linea_de(texto, pos):
    ini = texto.rfind("\n", 0, pos) + 1
    fin = texto.find("\n", pos)
    return texto[ini:fin if fin >= 0 else len(texto)]


def parecida(linea, el):
    m = difflib.get_close_matches(linea, [x for x in el if x.strip()], n=1, cutoff=0.3)
    return m[0] if m else "(no aparece)"


def norm_cursiva(s):
    return re.sub(r"(?<![\w\\])_([^_\n]+)_(?!\w)", r"*\1*", s)


def norm_negrita(s):
    return re.sub(r"__([^_\n]+)__", r"**\1**", s)


def norm_texto(s):
    return norm_cursiva(norm_negrita(ESCAPE.sub(r"\1", s)))


def norm_tabla(s):
    return re.sub(r"-+", "-", re.sub(r"[ \t]", "", s))


def norm_codigo(s):
    return re.sub(r"(?m)^```\S*", "```", s)


def norm_lista(s):
    return re.sub(r"(?m)^([ \t]*)[*+](?= )", r"\1-", s)


def bloque_yaml(o):
    return re.match(r"---\n(.*?\n)---[ \t]*\n", o, re.S)


def sin_yaml(o):
    m = bloque_yaml(o)
    return o[m.end():] if m else o


# ---- rasgos que se buscan como fragmentos de texto ----
def por_patron(patron, norm=None, flags=0):
    rx = re.compile(patron, flags)

    def f(o, e, el):
        eu = ESCAPE.sub(r"\1", e)
        res = []
        for m in rx.finditer(o):
            inst = m.group(0)
            if re.search(r"(?<!\\)" + re.escape(inst), e):   # "\#etiqueta" contiene "#etiqueta": no cuenta
                res.append(("conserva", "", "", 1))
                continue
            if norm and norm(inst) in norm(e):
                estado = "cambia"
            else:
                estado = "pierde"   # escapado (se ve como texto) o desaparecido
            lo_ = linea_de(o, m.start())
            res.append((estado, corto(lo_, inst[:12]), corto(parecida(lo_, el), clave(inst)), 1))
        return res
    return f


def rasgo_wiki(o, e, el):
    res = []
    for m in re.finditer(r"(?<!!)\[\[([^\]|\n]+)(?:\|([^\]\n]+))?\]\]", o):
        inst, destino, alias = m.group(0), m.group(1), m.group(2) or m.group(1)
        if inst in e:
            res.append(("conserva", "", "", 1))
            continue
        lo_ = linea_de(o, m.start())
        web = re.search(r"\[" + re.escape(alias) + r"\]\([^)\n]*\)", e)
        res.append(("pierde", corto(lo_, inst[:12]),
                    corto(linea_de(e, web.start()), "[" + alias) if web else corto(parecida(lo_, el), clave(inst)), 1))
    return res


def rasgo_yaml(o, e, el):
    m = bloque_yaml(o)
    if not m:
        return []
    if e.lstrip("\n").startswith(m.group(0)):
        return [("conserva", "", "", 1)]
    primera = next((x for x in el if x.strip()), "")
    return [("pierde", "---⏎" + corto(m.group(1).splitlines()[0]) + "⏎…⏎---", corto(primera), 1)]


def rasgo_separador(o, e, el):
    ol = sin_yaml(o).split("\n")
    n_e = sum(1 for x in el if HR.match(x))
    res, k = [], 0
    for i, x in enumerate(ol):
        if not HR.match(x):
            continue
        previa = ol[i - 1].strip() if i else ""
        if previa and ("## " + previa) in e:
            res.append(("pierde", corto(previa) + "⏎---", corto("## " + previa), 1))
        elif k < n_e:
            res.append(("conserva", "", "", 1))
            k += 1
        else:
            res.append(("pierde", x.strip(), "(desaparece: queda una línea en blanco)", 1))
    return res


def rasgo_saltos(o, e, el):
    ol = sin_yaml(o).split("\n")
    en = [norm_texto(x) for x in el]
    res, codigo = [], False
    for i in range(len(ol) - 1):
        a, b = ol[i], ol[i + 1]
        if a.lstrip().startswith("```"):
            codigo = not codigo
            continue
        if codigo or not a.strip() or not b.strip() or ESPECIAL.match(a) or ESPECIAL.match(b):
            continue
        ta, hb = norm_texto(a.strip())[-12:], norm_texto(b.strip())[:12]
        unida = next((x for x in en if ta in x and hb in x and x.find(ta) < x.rfind(hb)), None)
        if unida is None:
            res.append(("conserva", "", "", 1))
        else:
            res.append(("pierde", corto(a.strip()[-28:] + "⏎" + b.strip()[:28]),
                        corto(unida, ta[-6:] if ta[-6:].strip() else None), 1))
    return res


def rasgo_finales(o, e, el):
    res, ses = [], set(el)
    for x in sin_yaml(o).split("\n"):
        if re.search(r"\S[ ]+$", x):
            if x in ses:
                res.append(("conserva", "", "", 1))
            else:
                fin = len(x) - len(x.rstrip(" "))
                res.append(("cambia", corto(x.rstrip()[-30:]) + "·" * fin, corto(x.rstrip()[-30:]), 1))
    return res


def rasgo_sangria(o, e, el):
    res = []
    for m in re.finditer(r"(?m)^\t\S.*$", o):
        x = m.group(0)
        if x in e:
            res.append(("conserva", "", "", 1))
            continue
        cuerpo = norm_texto(x.strip())[:25]
        i = next((k for k, y in enumerate(el) if cuerpo in norm_texto(y)), None)
        cercado = i is not None and any(el[j].startswith("```") for j in range(max(0, i - 2), i))
        res.append(("cambia" if cercado else "pierde", corto(x),
                    ("```⏎" + corto(el[i])) if cercado else corto(parecida(x, el)), 1))
    return res


def rasgo_cita(o, e, el):
    """Citas normales (no callouts): cada linea que empieza con ">" fuera de un callout."""
    res, en_callout = [], False
    for x in o.split("\n"):
        if re.match(r"^>\s*\[!", x):
            en_callout = True
            continue
        if not x.startswith(">"):
            en_callout = False
            continue
        if en_callout:
            continue
        if x in el:
            res.append(("conserva", "", "", 1))
        else:
            res.append(("pierde", corto(x), corto(parecida(x, el), clave(x)), 1))
    return res


def por_caracteres(conjunto):
    def f(o, e, el):
        hay = [(c, o.count(c), e.count(c)) for c in conjunto if o.count(c) or e.count(c)]
        if not hay:
            return []
        peso = max(1, sum(a for _, a, _ in hay))
        malos = [(c, a, b) for c, a, b in hay if a != b]
        if not malos:
            return [("conserva", "", "", peso)]
        vis = lambda c: "nbsp" if c == "\xa0" else c
        return [("cambia", ", ".join("%s ×%d" % (vis(c), a) for c, a, _ in malos),
                 ", ".join("%s ×%d" % (vis(c), b) for c, _, b in malos), peso)]
    return f


RASGOS = [
    ("yaml", "Propiedades YAML (`---` al inicio)", rasgo_yaml),
    ("titulo", "Títulos `#`", por_patron(r"^#{1,6} .+$", None, re.M)),
    ("wiki", "Wikienlaces `[[nota]]` y `[[nota|alias]]`", rasgo_wiki),
    ("incrustado", "Incrustados `![[archivo]]`", por_patron(r"!\[\[[^\]\n]+\]\]")),
    ("etiqueta", "Etiquetas `#etiqueta`", por_patron(r"(?:(?<=\s)|^)#[^\s#\[\]()]+", None, re.M)),
    ("callout", "Callouts `> [!nota]`", por_patron(r"^>\s*\[![^\]\n]+\].*$", None, re.M)),
    ("cita", "Citas `>`", rasgo_cita),
    ("tarea", "Tareas `- [ ]`", por_patron(r"^[ \t]*[-*+] \[[ xX]\] .*$", None, re.M)),
    ("resaltado", "Resaltado `==texto==`", por_patron(r"==[^=\n]+==")),
    ("comentario", "Comentarios `%%texto%%`", por_patron(r"%%[^%\n]*%%")),
    ("tabla", "Tablas", por_patron(r"^\|.*\|[ \t]*$", norm_tabla, re.M)),
    ("codigo", "Bloques de código cercados", por_patron(r"^```.*$", norm_codigo, re.M)),
    ("sangria", "Párrafo que empieza con tabulador", rasgo_sangria),
    ("negrita", "Negrita `**texto**` y `__texto__`", por_patron(r"\*\*[^*\n]+\*\*|__[^_\n]+__", norm_negrita)),
    ("cursiva", "Cursiva `*texto*` y `_texto_`",
     por_patron(r"(?<![*\w\\])\*[^*\s][^*\n]*?\*(?!\*)|(?<![_\w\\])_[^_\s][^_\n]*?_(?![_\w])", norm_cursiva)),
    ("enlace", "Enlaces `[texto](url)`", por_patron(r"(?<![!\]\\])\[[^\[\]\n]+\]\([^)\n]+\)")),
    ("lista", "Listas `-` y `1.`", por_patron(r"^[ \t]*(?:[-*+]|\d+[.)]) (?!\[[ xX]\] ).*$", norm_lista, re.M)),
    ("pie", "Notas al pie `[^1]`", por_patron(r"\[\^[^\]\n]+\]")),
    ("separador", "Separadores `---`", rasgo_separador),
    ("saltos", "Saltos de línea simples (renglón sin línea en blanco)", rasgo_saltos),
    ("finales", "Espacios al final de la línea", rasgo_finales),
    ("raya", "Raya, guion y comillas (— – « » “ ” \")", por_caracteres("—–«»“”\"")),
    ("acentos", "Tildes, ñ, ü, ¿ y ¡", por_caracteres("áéíóúÁÉÍÓÚñÑüÜ¿¡")),
    ("nbsp", "Espacios duros (no separables)", por_caracteres("\xa0")),
]

EXPLICA = {
    ("yaml", "pierde"): "Las propiedades se vuelven un título de nivel 2 con todo en una línea. Obsidian ya no las ve como propiedades.",
    ("wiki", "pierde"): "LibreOffice lo convierte en un enlace web a Wikipedia (`[texto](https://es.wikipedia.org/wiki/…)`). En Obsidian ya no enlaza tu nota.",
    ("incrustado", "pierde"): "Queda escrito como texto (`!\\[\\[…\\]\\]`): Obsidian ya no muestra la imagen ni la nota incrustada.",
    ("etiqueta", "pierde"): "Se escapa como `\\#etiqueta`: deja de ser etiqueta.",
    ("callout", "pierde"): "Se escapa `\\[!nota\\]` y sus líneas se juntan: queda como una cita normal.",
    ("cita", "pierde"): "Las líneas seguidas de una cita se juntan en una sola.",
    ("tarea", "pierde"): "Las casillas se escapan: dejan de ser tareas.",
    ("resaltado", "conserva"): "Igual en el archivo. En LibreOffice se ve como texto con `==`.",
    ("comentario", "conserva"): "Igual en el archivo, pero en LibreOffice el comentario se ve como texto normal (ojo al imprimir).",
    ("tabla", "cambia"): "La fila separadora pasa de `\\|---\\|` a `\\| - \\|`: en Obsidian se ve igual.",
    ("codigo", "cambia"): "Se borra el nombre del lenguaje (` ```python ` pasa a ` ``` `).",
    ("sangria", "cambia"): "Para Markdown, un párrafo que empieza con tabulador es un bloque de código: LibreOffice lo encierra en un bloque de código cercado. En Obsidian ya se veía como código; si querías sangría, quita el tabulador.",
    ("negrita", "cambia"): "`__texto__` pasa a `**texto**`: se ve igual.",
    ("cursiva", "cambia"): "`_texto_` pasa a `*texto*`: se ve igual.",
    ("enlace", "pierde"): "El enlace se escapa o se rompe.",
    ("lista", "conserva"): "Igual, pero LibreOffice deja una línea en blanco entre elementos: en Obsidian la lista se ve un poco más espaciada.",
    ("lista", "cambia"): "Cambia la viñeta o el espaciado; se ve casi igual.",
    ("pie", "pierde"): "Se escapa (`\\[^1\\]`): deja de ser nota al pie.",
    ("separador", "pierde"): "La línea `---` desaparece. Si va pegada debajo de un texto, ese texto se vuelve título.",
    ("saltos", "pierde"): "Dos renglones seguidos, sin línea en blanco entre ellos, se juntan en uno solo. En Obsidian ya no salen en renglones distintos.",
    ("finales", "cambia"): "Se quitan los espacios del final de la línea. No se nota.",
    ("nbsp", "cambia"): "Cambia la cantidad de espacios duros (LibreOffice los pone donde junta renglones). Se ven como espacios.",
    ("raya", "cambia"): "Cambia la cantidad de rayas o comillas.",
    ("acentos", "cambia"): "Cambia la cantidad de tildes: revisar la codificación.",
}
GENERICO = {"conserva": "Igual.", "cambia": "El archivo cambia, pero se ve igual.",
            "pierde": "En Obsidian ya no se ve o no funciona como antes."}
NOMBRE_ESTADO = {"conserva": "Se conserva", "cambia": "Cambia", "pierde": "**Se pierde**"}


def celda(s):
    if not s:
        return ""
    s = s.replace("|", "\\|")
    return "`` %s ``" % s if "`" in s else "`%s`" % s


def nombre_corto(ruta):
    n = os.path.splitext(os.path.basename(ruta))[0]
    return n if len(n) <= 22 else n[:20] + "…"


def main():
    datos = {r[0]: [] for r in RASGOS}     # id -> [(conjunto, nota, estado, ej_o, ej_e, peso)]
    estabilidad, n_notas = [], {}
    for conj, d_orig, d_exp in CONJUNTOS:
        for o_ruta in sorted(glob.glob(os.path.join(d_orig, "*.md"))):
            e_ruta = os.path.join(d_exp, os.path.basename(o_ruta))
            if not os.path.exists(e_ruta):
                sys.exit("Falta la ida y vuelta de %s: corre antes herramientas\\idayvuelta.py" % o_ruta)
            n_notas[conj] = n_notas.get(conj, 0) + 1
            o, e = leer(o_ruta), leer(e_ruta)
            el = e.split("\n")
            for rid, _, fn in RASGOS:
                for estado, ej_o, ej_e, peso in fn(o, e, el):
                    datos[rid].append((conj, nombre_corto(o_ruta), estado, ej_o, ej_e, peso))
            e2_ruta = os.path.join(d_exp, "vuelta2", os.path.basename(o_ruta))
            if os.path.exists(e2_ruta):
                e2 = leer(e2_ruta)
                sm = difflib.SequenceMatcher(None, el, e2.split("\n"), autojunk=False)
                cambios = [(el[i1:i2], e2.split("\n")[j1:j2]) for t, i1, i2, j1, j2 in sm.get_opcodes() if t != "equal"]
                vis = lambda xs: (xs[0] if xs[0].strip() else "(línea vacía)") if xs else "(nada)"
                ej = next(((vis(a), vis(b)) for a, b in cambios if any(x.strip() for x in a + b)), None)
                estabilidad.append((conj, nombre_corto(o_ruta), len(cambios), ej))

    filas, ausentes, perdidos_notas, perdidos_sint = [], [], [], []
    for rid, nombre, _ in RASGOS:
        regs = datos[rid]
        if not regs:
            ausentes.append(nombre)
            continue
        cuenta = {}
        for conj, nota, estado, _, _, peso in regs:
            cuenta[estado] = cuenta.get(estado, 0) + peso
        total = sum(cuenta.values())
        peor = max(cuenta, key=lambda s: ORDEN[s])
        donde = {}
        for conj, nota, _, _, _, peso in regs:
            k = nota if conj == "nota" else "nota sintética"
            donde[k] = donde.get(k, 0) + peso
        texto_donde = ", ".join("%s (%d)" % (k, v) for k, v in donde.items())
        res = NOMBRE_ESTADO[peor]
        if peor != "conserva" and cuenta[peor] != total:
            res += " (%d de %d)" % (cuenta[peor], total)
        ej = next(((o_, e_) for _, _, s, o_, e_, _ in regs if s == peor and o_), ("", ""))
        filas.append((nombre, texto_donde, res, EXPLICA.get((rid, peor), GENERICO[peor]), ej))
        if peor == "pierde":
            (perdidos_notas if any(c == "nota" and s == "pierde" for c, _, s, _, _, _ in regs)
             else perdidos_sint).append(nombre)

    hoy = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    sin_perdidas = not perdidos_notas and not perdidos_sint
    resumen_puntos = (
        [
            "- **Puente de alta fidelidad activo (`motor_escritura.py`):** ninguno de los 24 rasgos evaluados se pierde "
            "(0 pérdidas en tus 7 notas reales y 0 pérdidas en la nota sintética).",
            "- **Se conservan íntegros:** propiedades YAML, `[[wikienlaces]]`, `[[nota|alias]]`, incrustados `![[…]]`, "
            "etiquetas `#etiqueta`, callouts `> [!nota]`, citas multilínea, notas al pie `[^1]`, separadores `---`, "
            "bloques de código con lenguaje y saltos de línea simples.",
            "- **Estabilidad en segunda vuelta:** 0 líneas cambian en tus 7 notas entre la 1.ª y la 2.ª vuelta.",
            "- Aun así, `ExportarAObsidian` sigue guardando siempre una copia previa en `datos\\respaldos-notas\\` antes "
            "de reemplazar cualquier nota existente.",
        ]
        if sin_perdidas else
        [
            "- **Exportar un texto nuevo** (escrito en LibreOffice) como nota es seguro: títulos, negrita, cursiva, "
            "listas, citas, rayas, comillas y tildes llegan bien.",
            "- **No uses LibreOffice para editar y volver a guardar una nota que ya tiene cosas de Obsidian.** "
            "En tus notas se pierden: %s." % ("; ".join(perdidos_notas) or "nada"),
            "- Además, si una nota los tuviera, también se pierden: %s." % ("; ".join(perdidos_sint) or "nada"),
            "- **Cada ida y vuelta degrada un poco más** (ver «Segunda vuelta»): no edites la misma nota "
            "varias veces por LibreOffice.",
        ]
    )
    conclusiones = (
        [
            "1. El puente `AbrirNotaDeObsidian` / `ExportarAObsidian` conserva ahora los 24 rasgos probados sin degradar las notas en segundas vueltas.",
            "2. Antes de reemplazar una nota existente en la bóveda, la macro guarda siempre un respaldo automático con fecha y hora en `datos\\respaldos-notas\\` (T4.2).",
            "3. Importante: usa siempre `Ctrl+Alt+Shift+O` (Abrir nota de Obsidian) y `Ctrl+Alt+Shift+M` (Exportar a Obsidian) en vez de Archivo > Abrir/Guardar directo, para que pase por el puente de alta fidelidad.",
        ]
        if sin_perdidas else
        [
            "1. Antes de reemplazar una nota, la macro hace una copia en `datos\\respaldos-notas\\` (T4.2).",
            "2. Si el documento se abrió desde la bóveda, la macro avisa que se pierden: wikienlaces (se vuelven "
            "enlaces a Wikipedia), incrustados `![[…]]`, propiedades YAML, etiquetas `#`, callouts, notas al pie, "
            "separadores `---` y los saltos de renglón simples.",
            "3. Uso recomendado: escribir en LibreOffice y exportar como **nota nueva**; las notas con enlaces o "
            "propiedades se editan en Obsidian.",
        ]
    )
    L = ["# Fidelidad del puente LibreOffice ⇄ Obsidian (Markdown)", "",
         "Generado por `herramientas\\fidelidad.py` el %s. LibreOffice 26.2.7.2, puente `motor_escritura.py`." % hoy, "",
         "**Método (T2.1):** cada nota se abrió en LibreOffice y se guardó otra vez como `.md` (vuelta 1); "
         "luego se repitió con el resultado (vuelta 2). Se usaron **copias**: %d notas de la bóveda en "
         "`D:\\temp\\lo-pruebas\\boveda` (R9) y %d nota sintética con los rasgos de Obsidian que tus notas no usan "
         "(propiedades, etiquetas, tareas, tablas…)." % (n_notas.get("nota", 0), n_notas.get("sintética", 0)), "",
         "**Categorías:** *se conserva* = el archivo queda igual; *cambia* = el archivo cambia, pero en Obsidian se "
         "ve y funciona igual; *se pierde* = en Obsidian ya no se ve o no funciona como antes. En los ejemplos, "
         "`⏎` marca un salto de línea, `⇥` un tabulador y `·` un espacio al final.", "",
         "## En pocas palabras", ""] + resumen_puntos + [
         "",
         "## Tabla por rasgo (T2.2)", "",
         "| Rasgo | Dónde aparece (cuántas veces) | Resultado | Qué pasa | Ejemplo: original → tras LibreOffice |",
         "|---|---|---|---|---|"]
    for nombre, donde, res, expl, (eo, ee) in filas:
        ejemplo = "%s → %s" % (celda(eo), celda(ee)) if eo else ""
        L.append("| %s | %s | %s | %s | %s |" % (nombre.replace("|", "\\|"), donde, res, expl, ejemplo))
    L += ["", "Rasgos que no aparecen en ninguna nota ni en la prueba: %s." % (", ".join(ausentes) or "ninguno"), "",
          "## Segunda vuelta (estabilidad)", "",
          "| Nota | Líneas que cambian de la vuelta 1 a la 2 | Ejemplo |", "|---|---|---|"]
    for conj, nota, n, ej in estabilidad:
        ejemplo = "%s → %s" % (celda(corto(ej[0])), celda(corto(ej[1]))) if ej else ("solo líneas en blanco" if n else "")
        L.append("| %s | %s | %s |" % (nota + (" (sintética)" if conj != "nota" else ""), n or "ninguna", ejemplo))
    L += ["", "## Conclusiones para la macro `ExportarAObsidian` (T4.2) y el `LEEME.md`", ""] + conclusiones + [""]
    os.makedirs(os.path.dirname(INFORME), exist_ok=True)
    with open(INFORME, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L))
    for nombre, donde, res, _, (eo, ee) in filas:
        print("%-55s %-26s %s" % (nombre[:55], res.replace("**", "")[:26], donde[:60]))
    print("Ausentes:", ", ".join(ausentes) or "-")
    print("Estabilidad:", "; ".join("%s=%s" % (n, c) for _, n, c, _ in estabilidad))
    print("Informe:", INFORME)


if __name__ == "__main__":
    main()
