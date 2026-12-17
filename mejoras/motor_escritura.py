# -*- coding: utf-8 -*-
"""Motor avanzado de escritura para LibreOffice Writer (AQUARIUS; compatibilidad Dark Castle legacy).

Se instala en <perfil>/user/Scripts/python/pythonpath/motor_escritura.py (con .pyc; lo expone el puente Scripts/python/motor_escritura.py) y se invoca en proceso desde la biblioteca Basic
`Escritura` (sin abrir subprocesos salvo para verificar_tesis.py, que usa python-docx del sistema).

Funciones principales:
  1. Puente Obsidian ⇄ Writer de alta fidelidad (conserva YAML, [[wikienlaces]], ![[incrustados]], #etiquetas,
     callouts > [!nota], citas multilínea, notas al pie [^1], separadores --- / * * *, lenguajes de bloques ```
     y saltos de línea simples de diálogo, sin degradación en segundas vueltas).
  2. Normalizador ortotipográfico y de diálogos RAE (guiones -> rayas, paridad de incisos —dijo—, ¡apertura!,
     puntos tras ?/!, puntos suspensivos …, espacios dobles y N.° con espacio duro), preservando cursivas,
     negritas, enlaces y campos mediante edición quirúrgica por opcodes y un solo paso de Deshacer (Ctrl+Z).
  3. Radiografía y auditoría de prosa (inspirada en novelWriter y Manuskript: ratio diálogo/narración, ritmo
     oracional, oraciones largas, mapa de escenas, ecos léxicos cercanos, densidad de adverbios en -mente,
     legibilidad INFLESZ y frecuencia de palabras).
  4. Progreso de sprint en vivo en la barra de estado (XModifyListener con throttle, S2) + meta diaria y racha
     (estilo FocusWriter).
  5. Panel de estadísticas en Calc con tabla diaria, resumen por obra y gráfico de barras (S3).
  6. Exportación limpia a EPUB sin colores forzados del tema oscuro, lista para Lunaria / Calibre (S4).
  7. Revisor de tesis UNFV sobre copia temporal .docx sin tocar el archivo original (S5).
  8. Adaptación reversible de colores de estilos del documento al alternar entre tema AQUARIUS (y legacy Dark Castle) y tema claro.
  9. Selector de tipografía del documento (solo estilos) con las fuentes literarias realmente instaladas.
"""
import base64
import collections
import csv
import datetime
import difflib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time


def _singleton_proceso(clave, fabrica):
    """Comparte estado mutable entre múltiples instancias de PythonScriptProvider en el mismo proceso."""
    almacen = getattr(sys, "_aquarius_motor_singleton", None)
    if almacen is None:
        almacen = {}
        setattr(sys, "_aquarius_motor_singleton", almacen)
    if clave not in almacen:
        almacen[clave] = fabrica()
    return almacen[clave]

try:
    import uno
    import unohelper
    from com.sun.star.beans import PropertyValue
    from com.sun.star.util import XModifyListener
    from com.sun.star.view import XSelectionChangeListener
    try:
        from com.sun.star.awt import XCallback
    except Exception:
        XCallback = object
    try:
        # XCloseListener/XCloseBroadcaster ya no existen en esta build de LO (tipo desconocido):
        # el cierre se escucha con los eventos de documento (OnClose/disposing).
        from com.sun.star.document import XDocumentEventListener
    except Exception:
        XDocumentEventListener = object
except Exception:  # permite pruebas unitarias puras en Python del sistema
    uno = None
    unohelper = object
    PropertyValue = None
    XCallback = object
    XDocumentEventListener = object
    XModifyListener = object
    XSelectionChangeListener = object


# ==============================================================================
# Utilidades UNO básicas
# ==============================================================================
def _pv(nombre, valor):
    p = PropertyValue()
    p.Name = nombre
    p.Value = valor
    return p


def _ctx():
    return uno.getComponentContext()


def _servicio(nombre, ctx=None):
    c = ctx or _ctx()
    return c.ServiceManager.createInstanceWithContext(nombre, c)


def _b64e(texto):
    return base64.urlsafe_b64encode(texto.encode("utf-8")).decode("ascii").rstrip("=")


def _b64d(token):
    pad = "=" * ((4 - len(token) % 4) % 4)
    return base64.urlsafe_b64decode((token + pad).encode("ascii")).decode("utf-8")


def _prop_usuario_leer(doc, nombre, defecto=""):
    try:
        udp = doc.getDocumentProperties().getUserDefinedProperties()
        if udp.getPropertySetInfo().hasPropertyByName(nombre):
            v = udp.getPropertyValue(nombre)
            return v if isinstance(v, str) else str(v)
    except Exception:
        pass
    return defecto


def _prop_usuario_fijar(doc, nombre, valor):
    try:
        udp = doc.getDocumentProperties().getUserDefinedProperties()
        psi = udp.getPropertySetInfo()
        if not psi.hasPropertyByName(nombre):
            udp.addProperty(nombre, 0, str(valor))
        else:
            udp.setPropertyValue(nombre, str(valor))
    except Exception:
        pass


# ==============================================================================
# 1. Puente Obsidian ⇄ LibreOffice Writer de alta fidelidad
# ==============================================================================
MARCA_SEP_PRE = "⟦OBSIDIAN_SEP:"
MARCA_SEP_FIN = "⟧"
MARCA_SALTO_SIMPLE = "\u2063"          # Invisible Separator: marca renglon simple unido
MARCA_CITA_NL = "\u2060\u200b"         # Word Joiner + ZWSP: salto interno en cita/callout
MARCA_NOTA_IND = "\u2060\u200c"        # WJ + ZWNJ: l\u00ednea de continuaci\u00f3n indentada de una nota al pie
MARCA_NOTA_LZ = "\u2060\u2064"         # WJ + INVISIBLE PLUS: continuaci\u00f3n perezosa de nota al pie (el ZWJ lo descarta LO)
URL_OBS = "https://obsidian.local/"

_RE_YAML = re.compile(r"\A(---[ \t]*\n.*?\n---[ \t]*\n)", re.S)
_RE_FENCE = re.compile(r"^([ \t]*)(```+|~~~+)(.*)$")
_RE_HR = re.compile(r"^[ \t]*(-{3,}|\*{3,}|_{3,})[ \t]*$")
_RE_ESPECIAL_MD = re.compile(
    r"^[ \t]*(?:#{1,6}[ \t]|>|```|~~~|\|.*\|[ \t]*$|[-*+][ \t]|\d+[.)][ \t]|(?:-{3,}|\*{3,}|_{3,})[ \t]*$|\t|\[\^[^\]]+\]:)"
)
_RE_EMBED = re.compile(r"!\[\[([^\]\n]+)\]\]")
_RE_WIKI = re.compile(r"(?<!!)\[\[([^\]|\n]+)(?:\|([^\]\n]+))?\]\]")
_RE_FOOT_DEF = re.compile(r"^\[\^([^\]\n]+)\]:[ \t]*(.*)$")
_RE_FOOT_REF = re.compile(r"\[\^([^\]\n]+)\](?!:)")
_RE_TAREA_MD = re.compile(r"^([ \t]*[-*+][ \t]+)\[( |x|X)\](?=[ \t]+|$)")
_TOK_TAREA = "dGFyZWE"  # base64url de "tarea"; el token no se decodifica: el estado va en la clase del enlace


def preprocesar_md_obsidian(texto):
    """Transforma sintaxis propia de Obsidian en Markdown estándar seguro para LibreOffice.
    Devuelve (md_seguro, metadatos_dict)."""
    texto = texto.replace("\r\n", "\n")
    meta = {"yaml": "", "langs": [], "langs_firmas": []}

    m_yaml = _RE_YAML.match(texto)
    if m_yaml:
        meta["yaml"] = m_yaml.group(1)
        texto = texto[m_yaml.end():]

    lineas = texto.split("\n")
    bloques = []
    en_codigo = False
    cerca_actual = ""
    cerca_salida = ""  # cerca normalizada con la que se escribe el fence al pasarlo por LibreOffice

    # Paso 1: proteger bloques de código, recolectar lenguajes, unir citas multilínea y marcar separadores
    i = 0
    while i < len(lineas):
        ln = lineas[i]
        m_f = _RE_FENCE.match(ln)
        if m_f:
            indent, cerca, resto = m_f.groups()
            if not en_codigo:
                en_codigo = True
                cerca_actual = cerca[0] * len(cerca)
                meta["langs"].append(resto.strip())
                meta["langs_firmas"].append(_firma_bloque(lineas, i + 1, cerca_actual))
                # Dos bloques cercados seguidos se fusionan en el importador de LibreOffice aunque
                # haya blanco entre ellos; un parrafo con U+200B (invisible) los mantiene separados.
                for _tipo_prev, _cont_prev in reversed(bloques):
                    if _cont_prev.strip():
                        if _tipo_prev == "codigo":
                            bloques.append(("linea", "\u200b"))
                        break
                # El importador Markdown de LibreOffice fusiona dos bloques seguidos si el primero
                # abre con ~~~ y el segundo con ```: las cercas de tilde se normalizan a ````.
                if cerca.startswith("~"):
                    cerca_salida = "````"
                    bloques.append(("codigo", indent + cerca_salida + resto))
                else:
                    cerca_salida = ""
                    bloques.append(("codigo", ln))
            elif resto.strip() == "" and cerca.startswith(cerca_actual[0]) and len(cerca) >= len(cerca_actual):
                en_codigo = False
                cerca_actual = ""
                bloques.append(("codigo", (indent + cerca_salida) if cerca_salida else ln))
                cerca_salida = ""
            else:
                bloques.append(("codigo", ln))
            i += 1
            continue

        if en_codigo:
            bloques.append(("codigo", ln))
            i += 1
            continue

        # Citas y callouts: agrupar líneas contiguas que empiezan con ">"
        if ln.lstrip().startswith(">"):
            grupo_cita = []
            while i < len(lineas) and lineas[i].lstrip().startswith(">"):
                cuerpo_c = re.sub(r"^[ \t]*>[ \t]?", "", lineas[i])
                grupo_cita.append(_proteger_inline_obsidian(cuerpo_c))
                i += 1
            bloques.append(("cita", "> " + MARCA_CITA_NL.join(grupo_cita)))
            continue

        # Setext (texto pegado + línea ===/--- sin blanco): en Markdown manda el setext, no el
        # separador; se pasa a ATX para que en Writer sí sea un título (# / ##) y no párrafo + "---".
        m_setext = re.match(r"^[ \t]*(=+|-{3,})[ \t]*$", ln)
        if m_setext and bloques and bloques[-1][0] == "linea" and bloques[-1][1].strip() \
                and not _RE_ESPECIAL_MD.match(bloques[-1][1]):
            nivel = "#" if m_setext.group(1).startswith("=") else "##"
            bloques[-1] = ("linea", "%s %s" % (nivel, bloques[-1][1].strip()))
            i += 1
            continue

        # Separadores horizontales --- / *** / ___
        m_hr = _RE_HR.match(ln)
        if m_hr:
            bloques.append(("hr", "%s%s%s" % (MARCA_SEP_PRE, m_hr.group(1).strip(), MARCA_SEP_FIN)))
            i += 1
            continue

        # Definición de nota al pie [^1]: texto (+ continuaciones). En Obsidian la nota sigue en las
        # líneas con sangría de 4 espacios o tabulador (también tras líneas en blanco: segundo párrafo)
        # y en las líneas perezosas pegadas al párrafo. Sin agruparlas, LibreOffice convertía la
        # sangría en bloque de código y la nota quedaba truncada al volver a Obsidian.
        m_fd = _RE_FOOT_DEF.match(ln)
        if m_fd:
            fid, ftxt = m_fd.group(1), _proteger_inline_obsidian(m_fd.group(2))
            cont = []
            parrafo_abierto = bool(ftxt.strip())
            i += 1
            while i < len(lineas):
                sig = lineas[i]
                m_ind = re.match(r"^(?: {4}|\t)(.*)$", sig)
                if m_ind:
                    cont.append(MARCA_NOTA_IND + " " + _proteger_inline_obsidian(m_ind.group(1)))
                    parrafo_abierto = bool(m_ind.group(1).strip())
                    i += 1
                    continue
                if sig.strip() == "":
                    j = i
                    while j < len(lineas) and lineas[j].strip() == "":
                        j += 1
                    if j < len(lineas) and re.match(r"^(?: {4}|\t)", lineas[j]):
                        cont.extend([MARCA_NOTA_IND] * (j - i))
                        parrafo_abierto = False
                        i = j
                        continue
                    break
                if parrafo_abierto and not _RE_ESPECIAL_MD.match(sig) and not _RE_FENCE.match(sig):
                    cont.append(MARCA_NOTA_LZ + " " + _proteger_inline_obsidian(sig))
                    i += 1
                    continue
                break
            bloques.append(("footdef", "[fn:%s](%sfd/%s) %s%s" % (fid, URL_OBS, _b64e(fid), ftxt, "".join(cont))))
            continue

        bloques.append(("linea", _proteger_inline_obsidian(ln)))
        i += 1

    # Paso 2: ensamblar preservando saltos simples entre renglones normales y aislando separadores/notas al pie
    salida = []
    for idx, (tipo, contenido) in enumerate(bloques):
        if tipo in ("hr", "footdef"):
            if salida and salida[-1] != "":
                salida.append("")
            salida.append(contenido)
            salida.append("")
            continue
        if tipo == "cita":
            if salida and salida[-1] != "":
                salida.append("")
            salida.append(contenido)
            salida.append("")
            continue
        if tipo == "linea" and contenido.strip() != "":
            prev_tipo, prev_txt = bloques[idx - 1] if idx > 0 else ("", "")
            if (
                prev_tipo == "linea"
                and prev_txt.strip() != ""
                and not _RE_ESPECIAL_MD.match(prev_txt)
                and not _RE_ESPECIAL_MD.match(contenido)
            ):
                salida.append("")
                salida.append(MARCA_SALTO_SIMPLE + contenido)
                continue
        salida.append(contenido)

    return "\n".join(salida), meta


def _proteger_inline_obsidian(linea):
    """Protege ![[incrustados]], [[wikienlaces]] y [^notas] fuera de spans de código inline `...`."""
    # Tareas "- [ ] texto": se protegen como enlace codificado; si no, LibreOffice parte el ítem
    # ("- [ ]" y "- texto" en viñetas separadas) al reimportar la lista suelta que él mismo exporta.
    def _rep_tarea(m):
        hecha = m.group(2) in ("x", "X")
        return "%s[%s](%s%s/%s)" % (m.group(1), "☑" if hecha else "☐",
                                    URL_OBS, "tx" if hecha else "t", _TOK_TAREA)

    linea = _RE_TAREA_MD.sub(_rep_tarea, linea, count=1)
    partes = re.split(r"(`+[^`]*`+)", linea)
    out = []
    for k, trozo in enumerate(partes):
        if k % 2 == 1:  # codigo inline
            out.append(trozo)
            continue
        trozo = _RE_EMBED.sub(lambda m: "[![[%s]]](%se/%s)" % (m.group(1), URL_OBS, _b64e(m.group(1))), trozo)

        def _rep_wiki(m):
            dest, alias = m.group(1), m.group(2)
            if alias is not None:
                return "[%s](%swa/%s)" % (alias, URL_OBS, _b64e(dest))
            return "[%s](%sw/%s)" % (dest, URL_OBS, _b64e(dest))

        trozo = _RE_WIKI.sub(_rep_wiki, trozo)
        # El circunflejo va escapado: con «[^1](url)» el importador Markdown de LibreOffice 26.8 tira la URL
        # y crea un enlace a es.wikipedia.org/wiki/1 (sonda v36); «[\^1](url)» llega intacto y vuelve como [^1].
        trozo = _RE_FOOT_REF.sub(lambda m: "[\\^%s](%sfr/%s)" % (_escapar_md_inline(m.group(1)), URL_OBS,
                                                                  _b64e(m.group(1))), trozo)
        out.append(trozo)
    return "".join(out)


def _escapar_md_inline(s):
    return re.sub(r"([\\`*_\[\]])", r"\\\1", s)


def _desescapar_md_inline(s):
    return re.sub(r"\\([\\`*_{}\[\]()#+\-.!|=%>~^])", r"\1", s)


def _fuera_de_codigo(texto, fn):
    """Aplica fn solo a los tramos fuera de bloques cercados (``` o ~~~): el contenido de un bloque de código es
    literal y no debe perder espacios finales, líneas en blanco, «* * *» ni ejemplos de enlaces."""
    lineas = texto.split("\n")
    salida, tramo, en_cod, cerca_abierta = [], [], False, ""

    def _volcar():
        if tramo:
            salida.append(("txt", "\n".join(tramo)))
            tramo.clear()

    for ln in lineas:
        m_f = _RE_FENCE.match(ln)
        if not en_cod and m_f:
            _volcar()
            en_cod, cerca_abierta = True, m_f.group(2)
            salida.append(("cod", ln))
        elif en_cod:
            salida.append(("cod", ln))
            # Cierra solo una cerca del mismo carácter y al menos igual de larga, sin info-string:
            # un ``` dentro de un bloque ```` es contenido (ejemplo de cercas), no su cierre.
            if (m_f and m_f.group(2)[0] == cerca_abierta[0] and len(m_f.group(2)) >= len(cerca_abierta)
                    and not m_f.group(3).strip()):
                en_cod = False
        else:
            tramo.append(ln)
    _volcar()
    return "\n".join(fn(t) if tipo == "txt" else t for tipo, t in salida)


def _cierra_cerca(ln, cerca_abierta):
    """¿La línea cierra un bloque abierto con cerca_abierta? (CommonMark: mismo carácter, longitud ≥, sin info)."""
    m_f = _RE_FENCE.match(ln)
    return bool(m_f and m_f.group(2)[0] == cerca_abierta[0] and len(m_f.group(2)) >= len(cerca_abierta)
                and not m_f.group(3).strip())


def _firma_bloque(lineas, inicio, cerca_abierta):
    """Primera línea no vacía del contenido de un bloque cercado (sin espacios a los lados): ancla el
    lenguaje al bloque, para que insertar o borrar bloques en Writer no reasigne lenguajes por orden."""
    for k in range(inicio, len(lineas)):
        if _cierra_cerca(lineas[k], cerca_abierta):
            return ""
        if lineas[k].strip():
            return lineas[k].strip()
    return ""


def _restaurar_lenguajes(lineas, langs, firmas):
    """Devuelve las líneas con el info-string de cada bloque cercado restaurado. Con firmas se asigna por
    contenido; por posición solo si el número de bloques no cambió (si no, mejor sin lenguaje que con otro)."""
    bloques = []  # (indice_linea_apertura, tiene_lenguaje, firma)
    abierta = ""
    for idx, ln in enumerate(lineas):
        if abierta:
            if _cierra_cerca(ln, abierta):
                abierta = ""
            continue
        m_f = _RE_FENCE.match(ln)
        if m_f:
            abierta = m_f.group(2)
            bloques.append((idx, bool(m_f.group(3).strip()), _firma_bloque(lineas, idx + 1, abierta)))
    usar_firmas = bool(firmas) and len(firmas) == len(langs)
    asignado = {}
    usados = set()
    if usar_firmas:
        for b, (_idx, _tiene, firma) in enumerate(bloques):
            for j, f_j in enumerate(firmas):
                if j not in usados and f_j == firma:
                    asignado[b] = j
                    usados.add(j)
                    break
    if len(bloques) == len(langs):
        for b in range(len(bloques)):
            if b not in asignado and b not in usados:
                asignado[b] = b
                usados.add(b)
    salida = list(lineas)
    for b, j in asignado.items():
        idx, tiene, _f = bloques[b]
        if not tiene and langs[j]:
            indent, cerca, _resto = _RE_FENCE.match(salida[idx]).groups()
            salida[idx] = "%s%s%s" % (indent, cerca, langs[j])
    return salida


def postprocesar_md_obsidian_json(texto, meta_json="{}"):
    """Puerta para pruebas por UNO (no se pueden pasar dict de Python): meta en JSON."""
    try:
        meta = json.loads(meta_json or "{}")
    except Exception:
        meta = {}
    return postprocesar_md_obsidian(texto, meta)


def postprocesar_md_obsidian(texto, meta=None):
    """Restaura todos los rasgos de Obsidian tras exportar con el filtro Markdown de LibreOffice."""
    meta = meta or {}
    texto = texto.replace("\r\n", "\n")

    # 1) Restaurar saltos de línea simples marcados con U+2063
    texto = re.sub(r"\n+\u2063", "\n", texto)
    texto = texto.replace("\u2063", "")

    # 2) Restaurar citas multilínea y callouts > [!nota]
    def _restaurar_cita(m):
        pref, cuerpo = m.group(1), m.group(2)
        partes = cuerpo.split(MARCA_CITA_NL)
        lineas_c = []
        for p in partes:
            p = re.sub(r"^\\\[!([^\]\n\\]+)\\\]", r"[!\1]", p.strip())
            p = re.sub(r"^\[!([^\]\n]+)\]", r"[!\1]", p)
            lineas_c.append("> " + p if p else ">")
        return pref + "\n".join(lineas_c)

    texto = re.sub(r"(?m)(^)[ \t]*>[ \t]?(.*" + re.escape(MARCA_CITA_NL) + r".*)$", _restaurar_cita, texto)
    texto = texto.replace(MARCA_CITA_NL, "\n> ")
    texto = re.sub(r"(?m)^([ \t]*>[ \t]*)\\\[!([^\]\n\\]+)\\\]", r"\1[!\2]", texto)

    # 2b) Quitar las lineas-parrafo U+200B que el preprocesador inserta entre bloques cercados
    # adyacentes (el importador de LibreOffice los fusionaria sin esa separacion invisible).
    texto = re.sub(r"(?m)^[ \t\u200b]+$", "", texto)

    # 3) Restaurar enlaces codificados hacia obsidian.local (incrustados, wikienlaces, notas al pie)
    # LibreOffice puede escapar corchetes dentro del texto visible: \[!\[...\]\]
    re_obs_link = re.compile(r"\[((?:\\.|[^\[\]\n])*)\]\(<?https://obsidian\.local/(e|w|wa|fr|fd|tx|t)/([A-Za-z0-9_-]+)>?\)")

    def _dec_link(m):
        vis_crudo, clase, tok = m.group(1), m.group(2), m.group(3)
        vis = _desescapar_md_inline(vis_crudo)
        dato = _b64d(tok)
        if clase == "e":
            return "![[%s]]" % dato
        if clase == "w":
            if vis and vis != dato and vis != "[[%s]]" % dato:
                return "[[%s|%s]]" % (dato, vis)
            return "[[%s]]" % dato
        if clase == "wa":
            return "[[%s|%s]]" % (dato, vis or dato)
        if clase == "fr":
            return "[^%s]" % dato
        if clase == "fd":
            return "[^%s]:" % dato
        if clase == "t":
            return "[ ]"
        if clase == "tx":
            return "[x]"
        return m.group(0)

    texto = _fuera_de_codigo(texto, lambda t: re_obs_link.sub(_dec_link, t))

    # 3a) Continuaciones de notas al pie multilínea: sangría de 4 espacios, línea en blanco o perezosa.
    def _restaurar_notas(t):
        t = re.sub(re.escape(MARCA_NOTA_IND) + " ?", lambda _m: "\n    " if _m.group(0).endswith(" ") else "\n", t)
        return re.sub(re.escape(MARCA_NOTA_LZ) + " ?", "\n", t)

    texto = _fuera_de_codigo(texto, _restaurar_notas)

    # 3b) Si LibreOffice convirtió un [[enlace]] escrito directo sin preprocesar a es.wikipedia.org/wiki/...
    # NO tocamos enlaces reales que el usuario haya puesto a Wikipedia salvo que no tengan protocolo o vengan escapados:
    # para nuevos [[wikienlaces]] o ![[embeds]] escritos en Writer, LibreOffice los exporta escapados como \[\[x\]\]:
    def _wikienlaces(t):
        t = re.sub(r"\\?!\\\[\\\[([^\]\n\\]+)\\\]\\\]", r"![[\1]]", t)
        t = re.sub(r"\\\[\\\[([^\]|\n\\]+)(?:\\?\|([^\]\n\\]+))?\\\]\\\]",
                   lambda m: ("[[%s|%s]]" % (m.group(1), m.group(2))) if m.group(2) else ("[[%s]]" % m.group(1)),
                   t)
        return re.sub(r"\\\[\^([^\]\n\\]+)\\\]", r"[^\1]", t)

    texto = _fuera_de_codigo(texto, _wikienlaces)

    # 4) Restaurar separadores de escena (tanto marcadores ⟦OBSIDIAN_SEP:...⟧ como párrafos "* * *" o "\* \* \*")
    def _dec_sep(m):
        hr = _desescapar_md_inline(m.group(1)).strip()
        return hr if hr in ("---", "***", "___") else "---"

    texto = _fuera_de_codigo(texto, lambda t: re.sub(r"⟦OBSIDIAN_SEP:([^⟧\n]+)⟧", _dec_sep, t))
    # Los "* * *" de escena vienen de marcadores cuyo glifo original guardó el documento
    # (ObsidianSeps); solo se consume si el número coincide, para no desordenar separadores nuevos.
    _pat_sep = r"(?m)^[ \t]*(?:\\\*[ \t]*\\\*[ \t]*\\\*|\*[ \t]+\*[ \t]+\*)[ \t]*$"
    _seps_meta = [s for s in (meta.get("seps") or []) if s in ("---", "***", "___")]
    _tramos_prosa = []
    _fuera_de_codigo(texto, lambda t: _tramos_prosa.append(t) or t)
    _n_sep = sum(len(re.findall(_pat_sep, t)) for t in _tramos_prosa)
    _usar_seps = _n_sep > 0 and len(_seps_meta) == _n_sep
    _idx_sep = [0]

    def _rep_sep(_m):
        if _usar_seps:
            v = _seps_meta[_idx_sep[0]]
            _idx_sep[0] += 1
            return v
        return "---"

    texto = _fuera_de_codigo(texto, lambda t: re.sub(_pat_sep, _rep_sep, t))

    # 5) Lenguajes de los bloques cercados (anclados por contenido) y etiquetas #etiqueta escapadas por
    # LibreOffice fuera de bloques de código (las cercas cierran con la regla CommonMark, como en
    # _fuera_de_codigo: un ``` dentro de un bloque ```` es contenido).
    lineas = _restaurar_lenguajes(texto.split("\n"), list(meta.get("langs") or []),
                                  list(meta.get("langs_firmas") or []))
    abierta = ""
    for idx, ln in enumerate(lineas):
        if abierta:
            if _cierra_cerca(ln, abierta):
                abierta = ""
            continue
        m_f = _RE_FENCE.match(ln)
        if m_f:
            abierta = m_f.group(2)
            continue
        # Desescapar \#etiqueta cuando contiene al menos una letra (las etiquetas de Obsidian no son solo números)
        lineas[idx] = re.sub(
            r"(^|(?<=\s))\\#([A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9_/-]*[A-Za-zÁÉÍÓÚÜÑáéíóúüñ_][A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9_/-]*)",
            r"\1#\2",
            ln,
        )

    texto = "\n".join(lineas)
    # Limpiar posibles espacios duros espurios al final de línea y exceso de líneas vacías (>2)
    texto = _fuera_de_codigo(texto, lambda t: re.sub(r"\n{3,}", "\n\n", re.sub(r"(?m)[ \t]+$", "", t)))
    texto = texto.strip("\n") + "\n"

    yaml_str = meta.get("yaml") or ""
    if yaml_str:
        if not yaml_str.endswith("\n"):
            yaml_str += "\n"
        texto = yaml_str + texto
    return texto


def _aplicar_separadores_en_doc(doc):
    """Convierte los párrafos marcador ⟦OBSIDIAN_SEP:...⟧ en estilo 'Separador de escena' con texto '* * *'
    y guarda el tipo original de separador en UserDefinedProperties."""
    para_fam = doc.StyleFamilies.getByName("ParagraphStyles")
    if not para_fam.hasByName("Separador de escena"):
        sep = doc.createInstance("com.sun.star.style.ParagraphStyle")
        para_fam.insertByName("Separador de escena", sep)
        sep.ParentStyle = "Standard"
        sep.ParaAdjust = 3  # CENTER
        sep.ParaFirstLineIndent = 0
        sep.ParaTopMargin = 400
        sep.ParaBottomMargin = 400
        sep.FollowStyle = "Text body"

    seps = []
    enum = doc.Text.createEnumeration()
    while enum.hasMoreElements():
        p = enum.nextElement()
        if not p.supportsService("com.sun.star.text.Paragraph"):
            continue
        s = p.getString().strip()
        if s.startswith(MARCA_SEP_PRE) and s.endswith(MARCA_SEP_FIN):
            orig = s[len(MARCA_SEP_PRE):-len(MARCA_SEP_FIN)].strip() or "---"
            seps.append(orig)
            p.ParaStyleName = "Separador de escena"
            p.setString("* * *")
    if seps:
        _prop_usuario_fijar(doc, "ObsidianSeps", ",".join(seps))


# ==============================================================================
# Ciclo de vida de temporales Obsidian (F1.3)
# ==============================================================================
# Writer mantiene abierto el temporal lo-obs-open-*.md mientras el documento vive (en Windows), así que
# borrarlo justo tras cargar falla en silencio y deja restos. Se registra un listener de cierre por
# documento: borra el temporal al cerrar (con reintentos, porque el archivo puede seguir bloqueado unos
# instantes), se desengancha solo y tolera que el archivo ya no exista. El janitor explícito
# (limpiar_temporales_obsidian) solo borra restos que no están entre los componentes UNO abiertos.
_TEMP_REGISTRO = _singleton_proceso("temp_registro", dict)  # ruta normalizada -> _EscuchaCierreTemporal pendiente de cierre
_REINTENTOS_EN_CURSO = _singleton_proceso("reintentos_en_curso", set)
_REINTENTOS_LOCK = _singleton_proceso("reintentos_lock", threading.Lock)
_FALLOS_REGISTRO_TEMPORAL = _singleton_proceso("fallos_registro_temporal", list)
_LOG_REGISTRO_TEMPORAL = None  # destino del log de fallos de registro (las pruebas lo apuntan a un temporal)

try:
    import ctypes as _ctypes_temp
    _KERNEL32_TEMP = _ctypes_temp.windll.kernel32 if os.name == "nt" else None
except Exception:
    _KERNEL32_TEMP = None

_TEMP_BASES = (unohelper.Base, XDocumentEventListener) if uno is not None else (object,)


def _ruta_larga_temp(ruta):
    """Nombre largo Win32 (deshace 8.3) vía GetLongPathNameW; '' si no está disponible."""
    if _KERNEL32_TEMP is None or not ruta:
        return ""
    try:
        necesario = _KERNEL32_TEMP.GetLongPathNameW(ruta, None, 0)
        if not necesario:
            return ""
        buf = _ctypes_temp.create_unicode_buffer(necesario + 1)
        if _KERNEL32_TEMP.GetLongPathNameW(ruta, buf, necesario + 1):
            return buf.value
    except Exception:
        pass
    return ""


def _norma_ruta_temp(ruta):
    """Forma canónica comparable: sin prefijo \\?\\, absoluta, nombre largo Win32 si existe, realpath
    (enlaces/junctions) y normcase. Así alias de la misma ruta normalizan igual en ambos lados."""
    if not ruta:
        return ""
    try:
        r = str(ruta)
        if r.startswith("\\\\?\\UNC\\"):
            r = "\\\\" + r[8:]
        elif r.startswith("\\\\?\\"):
            r = r[4:]
        r = os.path.abspath(r)
        larga = _ruta_larga_temp(r)
        if larga:
            r = larga
        r = os.path.realpath(r)
        return os.path.normcase(os.path.normpath(r))
    except Exception:
        return ""


def _borrar_temporal_obsidian(ruta, intentos=3):
    """Borra `ruta` con reintentos cortos. True si quedó borrado o ya no existía; False si sigue bloqueado."""
    if not ruta:
        return True
    for i in range(max(1, int(intentos))):
        try:
            os.remove(ruta)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            try:
                if not os.path.exists(ruta):
                    return True
            except Exception:
                pass
            if i + 1 < intentos:
                time.sleep(0.1)
    return False


def _reintentar_borrado_temporal(ruta):
    """Un solo hilo daemon por ruta normalizada (dedupe con conjunto protegido); se retira al salir.
    Solo lo llama la ruta de cierre confirmado; el janitor nunca lanza reintentos."""
    norma = _norma_ruta_temp(ruta)
    with _REINTENTOS_LOCK:
        if norma in _REINTENTOS_EN_CURSO:
            return False
        _REINTENTOS_EN_CURSO.add(norma)

    def _hilo():
        try:
            for _ in range(120):
                if _borrar_temporal_obsidian(ruta, intentos=1):
                    return
                time.sleep(0.5)
        finally:
            with _REINTENTOS_LOCK:
                _REINTENTOS_EN_CURSO.discard(norma)

    try:
        threading.Thread(target=_hilo, daemon=True).start()
        return True
    except Exception:
        with _REINTENTOS_LOCK:
            _REINTENTOS_EN_CURSO.discard(norma)
        return False


def _es_evento_cierre_temp(nombre_evento):
    """Solo eventos de cierre confirmado borran el temporal. OnPrepareUnload queda fuera a propósito."""
    return nombre_evento in ("OnClose", "OnUnload")


class _EscuchaCierreTemporal(*_TEMP_BASES):
    """Listener de eventos de documento de un temporal Obsidian: al cerrar/disposer borra el archivo
    y se desengancha. En esta build el evento OnClose puede no llegar; disposing sí llega al cerrar."""

    def __init__(self, doc, ruta_temp):
        self.doc = doc
        self.ruta_temp = ruta_temp
        self._hecho = False
        self._desenganchado = False

    def notifyEvent(self, ev):
        try:
            nombre = getattr(ev, "EventName", "") or ""
        except Exception:
            nombre = ""
        # OnPrepareUnload es pre-cierre: el cierre puede abortarse (Cancelar en el aviso de
        # guardar) y el documento seguir vivo; jamás borrar su temporal en ese evento.
        if _es_evento_cierre_temp(nombre):
            self._al_cerrar()

    def disposing(self, ev):
        # DEUDA C15: en disposing el documento se esta destruyendo: NO llamar de vuelta a
        # su UNO (removeDocumentEventListener reentraria en el dispose); solo soltar el
        # registro y borrar el temporal. La ruta OnClose si desengancha del documento vivo.
        self._al_cerrar(desde_disposing=True)

    def _al_cerrar(self, desde_disposing=False):
        if self._hecho:
            return
        self._hecho = True
        self._quitar(con_remove=not desde_disposing)
        if not _borrar_temporal_obsidian(self.ruta_temp, intentos=5):
            _reintentar_borrado_temporal(self.ruta_temp)
        self.doc = None

    def _quitar(self, con_remove=True):
        if self._desenganchado:
            return
        self._desenganchado = True
        if con_remove:
            try:
                if self.doc is not None:
                    self.doc.removeDocumentEventListener(self)
            except Exception:
                pass
        _TEMP_REGISTRO.pop(_norma_ruta_temp(self.ruta_temp), None)

    def desenganchar(self):
        """Se quita sin borrar (el temporal ya se borró de inmediato): idempotente y sin filtrar."""
        self._hecho = True
        self._quitar()
        self.doc = None


def _log_fallo_registro_temp(ruta_temp, error):
    linea = "%s FALLO registro temporal Obsidian ruta=%r error=%r" % (
        time.strftime("%Y-%m-%d %H:%M:%S"), ruta_temp, error)
    _FALLOS_REGISTRO_TEMPORAL.append(linea)
    destino = _LOG_REGISTRO_TEMPORAL
    if not destino:
        try:
            destino = os.path.join(_dir_junto_motor(), "registro-temporales-obsidian.log")
        except Exception:
            destino = None
    if destino:
        try:
            with open(destino, "a", encoding="utf-8") as f:
                f.write(linea + "\n")
        except Exception:
            pass


def _registrar_temporal_obsidian(doc, ruta_temp):
    esc = _EscuchaCierreTemporal(doc, ruta_temp)
    try:
        doc.addDocumentEventListener(esc)
    except Exception as e:
        _log_fallo_registro_temp(ruta_temp, e)
        # aunque falle el enganche, queda en el registro y el barrido del janitor lo recogerá al cerrar
    _TEMP_REGISTRO[_norma_ruta_temp(ruta_temp)] = esc
    return esc


def notificar_evento_temporal_obsidian(ruta_temp, nombre_evento):
    """Diagnóstico/pruebas: entrega un evento (p. ej. OnPrepareUnload) al listener registrado de esa
    ruta. True si había listener registrado; False si no."""
    esc = _TEMP_REGISTRO.get(_norma_ruta_temp(ruta_temp))
    if esc is None:
        return False

    class _EventoSimulado:
        pass

    ev = _EventoSimulado()
    ev.EventName = nombre_evento
    esc.notifyEvent(ev)
    return True


def temporales_obsidian_registrados():
    """Rutas de temporales Obsidian aún registrados (documento abierto o cierre pendiente). Para pruebas/diagnóstico."""
    return sorted(esc.ruta_temp for esc in list(_TEMP_REGISTRO.values()))


def _rutas_componentes_abiertos():
    """Rutas normalizadas de los componentes UNO abiertos, o None si la enumeración no fue completa
    y segura (fail-closed: servicio, enumeración o cualquier getURL/conversión en fallo)."""
    try:
        desk = _servicio("com.sun.star.frame.Desktop")
        if desk is None:
            return None
        enum = desk.Components.createEnumeration()
        rutas = set()
        while enum.hasMoreElements():
            comp = enum.nextElement()
            u = comp.getURL() or ""
            if u.startswith("file:"):
                rutas.add(_norma_ruta_temp(uno.fileUrlToSystemPath(u)))
        return rutas
    except Exception:
        return None


def _abiertas_seguro(proveedor):
    """Llama al proveedor de rutas abiertas; None ante cualquier fallo o resultado no utilizable."""
    try:
        rutas = proveedor()
    except Exception:
        return None
    if rutas is None or not isinstance(rutas, (set, frozenset, list, tuple)):
        return None
    return {str(r) for r in rutas}


def _barrer_registro_temporales(_proveedor_rutas=None):
    """Recoge entradas del registro cuyo documento ya no está abierto (p. ej. registro sin enganche):
    re-enumerando antes de cada borrado y abortando en fail-closed. Devuelve borrados."""
    proveedor = _proveedor_rutas or _rutas_componentes_abiertos
    abiertas = _abiertas_seguro(proveedor)
    if abiertas is None:
        return 0
    borrados = 0
    for norma, esc in list(_TEMP_REGISTRO.items()):
        if norma in abiertas:
            continue
        frescas = _abiertas_seguro(proveedor)
        if frescas is None or norma in frescas:
            continue
        if _borrar_temporal_obsidian(esc.ruta_temp, intentos=2):
            borrados += 1
            _TEMP_REGISTRO.pop(norma, None)
    return borrados


def limpiar_temporales_obsidian(carpeta_temp=None, _proveedor_rutas=None):
    """Janitor: borra los lo-obs-open-*.md de `carpeta_temp` (por defecto %TEMP%) que no pertenezcan a
    ningún componente UNO abierto. Fail-closed: si no se puede enumerar con seguridad, no borra nada.
    Re-enumera antes de cada borrado (una ruta abierta tras el listado queda protegida). Nunca lanza
    hilos de reintento: lo bloqueado se deja para el siguiente pase. Idempotente."""
    carpeta = carpeta_temp or tempfile.gettempdir()
    proveedor = _proveedor_rutas or _rutas_componentes_abiertos
    abiertas = _abiertas_seguro(proveedor)
    if abiertas is None:
        return 0
    borrados = 0
    try:
        nombres = os.listdir(carpeta)
    except Exception:
        return 0
    for nombre in nombres:
        if not (nombre.startswith("lo-obs-open-") and nombre.endswith(".md")):
            continue
        ruta = os.path.join(carpeta, nombre)
        norma = _norma_ruta_temp(ruta)
        if norma in abiertas:
            continue
        frescas = _abiertas_seguro(proveedor)
        if frescas is None:
            break
        if norma in frescas:
            continue
        if _borrar_temporal_obsidian(ruta, intentos=2):
            borrados += 1
            _TEMP_REGISTRO.pop(norma, None)
    for norma in list(_TEMP_REGISTRO.keys()):
        if not os.path.exists(norma):
            _TEMP_REGISTRO.pop(norma, None)
    borrados += _barrer_registro_temporales(proveedor)
    return borrados


_JANITOR_LOCK = _singleton_proceso("janitor_lock", threading.Lock)
_JANITOR_ESTADO = _singleton_proceso("janitor_estado", lambda: {"corridas": 0, "ya": False})


def janitor_obsidian_corridas():
    """Veces que el janitor automático corrió en este proceso (throttled a 1). Para pruebas/diagnóstico."""
    return int(_JANITOR_ESTADO["corridas"])


def _janitor_al_abrir(carpeta_temp=None):
    """Punto de entrada real del janitor: una vez por proceso, al abrir la primera nota. Con carpeta
    explícita barre esa carpeta; sin ella solo recoge el registro (la limpieza total de %TEMP% sigue
    siendo el paso explícito de salud_perfil --limpiar). Nunca rompe la apertura."""
    with _JANITOR_LOCK:
        if _JANITOR_ESTADO["ya"]:
            return False
        _JANITOR_ESTADO["ya"] = True
        _JANITOR_ESTADO["corridas"] += 1
    try:
        if carpeta_temp:
            limpiar_temporales_obsidian(carpeta_temp)
        else:
            _barrer_registro_temporales()
    except Exception:
        pass
    return True


def abrir_markdown_obsidian(ruta_md, oculto=False, boveda="", carpeta_temp=None, _fallo_post_carga=False,
                            _fallo_en_carga=False):
    """Abre un archivo .md en Writer aplicando el preprocesador de alta fidelidad de Obsidian.
    Devuelve el documento UNO abierto. El temporal se borra de inmediato si ya es posible; si Writer lo
    mantiene abierto (Windows), queda registrado y un listener lo borra al cerrar el documento.
    DEUDA C14: `_fallo_post_carga`/`_fallo_en_carga` son un seam PRIVADO de inyeccion de las
    pruebas F1.3 (probar_temporales T04b/T08); la API productiva no los expone."""
    _janitor_al_abrir(carpeta_temp)
    ruta_sis = uno.fileUrlToSystemPath(ruta_md) if ruta_md.startswith("file:") else os.path.abspath(ruta_md)
    with open(ruta_sis, encoding="utf-8", errors="replace") as f:
        crudo = f.read()
    md_seguro, meta = preprocesar_md_obsidian(crudo)

    fd, tmp_md = tempfile.mkstemp(prefix="lo-obs-open-", suffix=".md", dir=carpeta_temp or None)
    os.close(fd)
    doc = None
    try:
        with open(tmp_md, "w", encoding="utf-8", newline="\n") as f:
            f.write(md_seguro)
        if _fallo_en_carga:
            raise RuntimeError("Fallo simulado en carga del documento (prueba F1.3)")
        desk = _servicio("com.sun.star.frame.Desktop")
        args = [_pv("FilterName", "Markdown")]
        if oculto:
            args.append(_pv("Hidden", True))
        doc = desk.loadComponentFromURL(uno.systemPathToFileUrl(tmp_md), "_blank", 0, tuple(args))
    except Exception:
        _borrar_temporal_obsidian(tmp_md)  # sin documento abierto: nada necesita el temporal
        raise

    try:
        esc = _registrar_temporal_obsidian(doc, tmp_md)
    except Exception:
        esc = None  # no ocultar una apertura ya exitosa: el janitor protege el componente abierto
    if esc is not None and _borrar_temporal_obsidian(tmp_md, intentos=1):
        esc.desenganchar()  # borrado inmediato posible: sin listener pendiente
    try:
        if _fallo_post_carga:
            raise RuntimeError("Fallo simulado tras cargar el documento (prueba F1.3)")
        _aplicar_separadores_en_doc(doc)
        _prop_usuario_fijar(doc, "ObsidianYAML", meta.get("yaml") or "")
        _prop_usuario_fijar(doc, "ObsidianLangs", json.dumps(meta.get("langs") or [], ensure_ascii=False))
        _prop_usuario_fijar(doc, "ObsidianLangsFirmas", json.dumps(meta.get("langs_firmas") or [], ensure_ascii=False))
        _prop_usuario_fijar(doc, "ObsidianOrigen", ruta_sis)
    except Exception:
        # Fallo tras cargar: no se pierde en silencio el temporal que el documento aún necesita ni se
        # filtra el listener. Se cierra el documento (el listener borra el temporal al cerrar); si el
        # cierre fallara, el registro queda para el janitor cuando el componente ya no esté abierto.
        try:
            doc.close(True)
        except Exception:
            pass
        raise
    try:
        doc.setTitle(os.path.basename(ruta_sis))
    except Exception:
        pass
    try:
        doc.setModified(False)
    except Exception:
        pass
    return doc


def _escribir_atomico(ruta, texto):
    """Escribe `texto` (UTF-8, saltos \n) al lado de `ruta` y lo sustituye de una vez: un corte, un disco lleno o
    un cierre a mitad ya no dejan la nota de la bóveda vacía o truncada (open(..., "w") la vaciaba al empezar)."""
    carpeta = os.path.dirname(ruta) or "."
    fd, tmp = tempfile.mkstemp(prefix=".escritura-", suffix=".tmp", dir=carpeta)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(texto)
            f.flush()
            os.fsync(f.fileno())
        # Obsidian (u otro lector) puede tener la nota abierta un instante: reintentar ~0,5 s antes
        # de rendirse. Si no se pudo, la nota anterior queda intacta y se avisa con error.
        if not _reemplazar_con_reintentos(tmp, ruta, intentos=10, espera=0.05):
            raise PermissionError(13, "la nota esta bloqueada por otro programa", ruta)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def exportar_markdown_obsidian(doc, ruta_destino):
    """Exporta `doc` a `ruta_destino` (.md) aplicando el postprocesador de alta fidelidad de Obsidian.
    Devuelve '' si todo salió bien o el mensaje de error."""
    try:
        ruta_sis = uno.fileUrlToSystemPath(ruta_destino) if ruta_destino.startswith("file:") else os.path.abspath(ruta_destino)
        os.makedirs(os.path.dirname(ruta_sis), exist_ok=True)

        fd, tmp_md = tempfile.mkstemp(prefix="lo-obs-exp-", suffix=".md")
        os.close(fd)
        try:
            doc.storeToURL(
                uno.systemPathToFileUrl(tmp_md),
                (_pv("FilterName", "Markdown"), _pv("Overwrite", True)),
            )
            with open(tmp_md, encoding="utf-8", errors="replace") as f:
                exportado = f.read()
        finally:
            try:
                os.remove(tmp_md)
            except Exception:
                pass

        yaml_str = _prop_usuario_leer(doc, "ObsidianYAML", "")
        langs_json = _prop_usuario_leer(doc, "ObsidianLangs", "[]")
        try:
            langs = json.loads(langs_json)
        except Exception:
            langs = []
        try:
            firmas = json.loads(_prop_usuario_leer(doc, "ObsidianLangsFirmas", "[]"))
        except Exception:
            firmas = []
        seps = [s.strip() for s in _prop_usuario_leer(doc, "ObsidianSeps", "").split(",") if s.strip()]
        limpio = postprocesar_md_obsidian(exportado, {"yaml": yaml_str, "langs": langs, "langs_firmas": firmas,
                                                      "seps": seps})
        _escribir_atomico(ruta_sis, limpio)
        return ""
    except Exception as e:
        return "Error al exportar Markdown: %s" % e


def origen_obsidian_de(doc):
    """Devuelve la ruta del sistema de origen si el documento se abrió desde una nota .md, o doc.getURL()."""
    orig = _prop_usuario_leer(doc, "ObsidianOrigen", "")
    if orig:
        return orig
    try:
        u = doc.getURL()
        return uno.fileUrlToSystemPath(u) if u and u.startswith("file:") else ""
    except Exception:
        return ""


# ==============================================================================
# 2. Normalizador ortotipográfico y de diálogos RAE (con edición quirúrgica + Ctrl+Z)
# ==============================================================================
_RE_GUION_DIALOGO_INI = re.compile(
    r"^([ \t]*)(?:--[ \t]*|—[ \t]+|-[ \t]+|-(?=[A-ZÁÉÍÓÚÑa-záéíóúñ¿¡!?«\"“]))"
)
_RE_EXCLAM_ASCII = re.compile(r"(^|[—\-\s«\"“(])!([A-ZÁÉÍÓÚÑ][^!?\n]{1,60}?)(?=!)")
_RE_PUNTO_TRAS_CIERRE = re.compile(r"([?!])\.(?!\.)")
_RE_NUMERO_LEGAL = re.compile(r"\bN(?:\.\s*[°º]|[°º])[ \t]*(?=\d)")


def _convertir_comillas_segmento(seg):
    """Convierte comillas rectas de un segmento sin código: pares sueltos a «», y si ya hay
    comillas tipográficas («»/“”), las rectas restantes van como nivel interior “”. La comilla
    tras dígito (pulgadas) no se toca. Devuelve (texto, n_convertidas)."""
    if '"' not in seg:
        return seg, 0
    if any(c in seg for c in "«»“”"):
        return re.subn(r'(?<!\d)"([^"\n]{1,200})"', r"“\1”", seg)
    return re.subn(r'(?<!\d)"([^"\n]{1,200})"', r"«\1»", seg)


def _convertir_comillas(texto):
    """Aplica _convertir_comillas_segmento fuera de los spans de código `...` (esos no se tocan)."""
    partes = re.split(r"(`+[^`]*`+)", texto)
    total = 0
    for k, trozo in enumerate(partes):
        if k % 2 == 0:
            conv, n = _convertir_comillas_segmento(trozo)
            partes[k] = conv
            total += n
    return "".join(partes), total


def normalizar_texto_parrafo(texto):
    """Aplica las reglas ortotipográficas literarias y académicas RAE a un párrafo de texto plano.
    Devuelve (nuevo_texto, dict_conteos)."""
    conteos = {"guiones_dialogo": 0, "incisos_raya": 0, "signos_apertura": 0,
               "puntuacion": 0, "espacios": 0, "numero_legal": 0, "comillas_rectas": 0}
    s = texto
    if not s or not s.strip():
        return s, conteos
    limpio = s.strip()
    if limpio in ("* * *", "#", "---", "***") or limpio.startswith("```"):
        return s, conteos

    # Proteger URLs/correos y rangos numéricos con doble guion ("pp. 23--25" -> "23–25"):
    # sin esto, las reglas de rayas/elipsis degradan el token ("http://x--y.com/final...ok").
    protegidos = []

    def _proteger(m):
        protegidos.append(m.group(0))
        return "\uE000%d\uE001" % (len(protegidos) - 1)

    s = re.sub(r"\b(?:https?://|www\.)[^\s<>\"']+", _proteger, s)
    s = re.sub(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b", _proteger, s)
    s, n_rangos = re.subn(r"(\d)[ \t]*--[ \t]*(\d)", r"\1–\2", s)
    if n_rangos:
        conteos["incisos_raya"] += n_rangos

    # 1) Inicio de diálogo: "-Hola", "- Hola", "--Hola", "— Hola" -> "—Hola"
    s_nuevo, n1 = _RE_GUION_DIALOGO_INI.subn(r"\1—", s, count=1)
    if n1 and s_nuevo != s:
        conteos["guiones_dialogo"] += 1
        s = s_nuevo

    # 2) Doble guion interno "--" (no triple "---") -> raya "—"
    s_nuevo = re.sub(r"(?<!-)--(?!-)", "—", s)
    if s_nuevo != s:
        conteos["incisos_raya"] += 1
        s = s_nuevo

    # 3) Paridad de rayas de inciso RAE:
    #    - Si el párrafo empieza con "—", esa raya #0 es apertura de parlamento (pegada a la derecha).
    #    - Las rayas internas siguen paridad: 1.ª (impar) abre inciso (" —dijo"), 2.ª (par) cierra inciso ("ella—, " o "ella— ").
    s_rayas = _espaciar_rayas_inciso(s)
    if s_rayas != s:
        conteos["incisos_raya"] += 1
        s = s_rayas

    # 4) "!SARA!" -> "¡SARA!"
    s_nuevo, n_ex = _RE_EXCLAM_ASCII.subn(r"\1¡\2", s)
    if n_ex:
        conteos["signos_apertura"] += n_ex
        s = s_nuevo

    # 4b) Comillas rectas -> «» (nivel 2: “”) fuera de spans de código; la de pulgadas (12") se
    # conserva y las URLs ya van protegidas con marcadores en este punto.
    s_nuevo, n_com = _convertir_comillas(s)
    if n_com:
        conteos["comillas_rectas"] += n_com
        s = s_nuevo

    # 5) Punto inválido tras cierre de ? o ! ("¿Qué?." -> "¿Qué?") y "..." -> "…"
    s_nuevo, n_pt = _RE_PUNTO_TRAS_CIERRE.subn(r"\1", s)
    s_nuevo2, n_el = re.subn(r"\.{3}", "…", s_nuevo)
    s_nuevo2, n_esp_el = re.subn(r"…(?=[¿¡A-ZÁÉÍÓÚÑa-záéíóúñ])", "… ", s_nuevo2)
    if n_pt or n_el or n_esp_el:
        conteos["puntuacion"] += n_pt + n_el + n_esp_el
        s = s_nuevo2

    # 6) Abreviatura legal N.° con espacio de no separación antes del dígito
    s_nuevo, n_num = _RE_NUMERO_LEGAL.subn("N.°\u00a0", s)
    if n_num and s_nuevo != s:
        conteos["numero_legal"] += n_num
        s = s_nuevo

    # 7) Espacios múltiples (conservando sangría inicial si la hubiera)
    m_ini = re.match(r"^[ \t]*", s)
    pref = m_ini.group(0) if m_ini else ""
    resto = s[len(pref):]
    resto_limpio, n_sp = re.subn(r" {2,}", " ", resto)
    resto_limpio = resto_limpio.rstrip(" ")
    if resto_limpio != resto:
        conteos["espacios"] += max(1, n_sp)
        s = pref + resto_limpio

    for idx_p, tok in enumerate(protegidos):
        s = s.replace("\uE000%d\uE001" % idx_p, tok)
    return s, conteos


def _espaciar_rayas_inciso(s):
    """Aplica el espaciado canónico RAE a las rayas (—) dentro de un párrafo."""
    if "—" not in s:
        return s
    m_ini = re.match(r"^([ \t]*—)[ \t]*", s)
    if m_ini:
        pref = m_ini.group(1)  # sin espacio tras la raya inicial de parlamento
        cuerpo = s[m_ini.end():]
    else:
        pref = ""
        cuerpo = s

    if "—" not in cuerpo:
        return pref + cuerpo

    partes = cuerpo.split("—")
    # Entre partes[k-1] y partes[k] está la raya interna k:
    # - Si partes[k] empieza con puntuación de cierre (, . ; : ? ! … )) esa raya SIEMPRE cierra inciso.
    # - Si partes[k+1] (la siguiente raya) empieza con puntuación de cierre, entonces la raya k SIEMPRE abre ese inciso.
    # - En otro caso, alterna con el estado `en_inciso` (abre -> cierra -> abre...).
    out = [partes[0]]
    en_inciso = False
    for k in range(1, len(partes)):
        izq = out[-1]
        der = partes[k]
        der_sin = der.lstrip(" ")
        cierra_por_punt = bool(der_sin and der_sin[0] in ",.;:?!…)»\"”)")
        sig_cierra_por_punt = bool(
            k + 1 < len(partes) and partes[k + 1].lstrip(" ") and partes[k + 1].lstrip(" ")[0] in ",.;:)"
        )
        if cierra_por_punt:
            es_apertura_inciso = False
        elif sig_cierra_por_punt:
            es_apertura_inciso = True
        else:
            es_apertura_inciso = not en_inciso

        if es_apertura_inciso:
            izq = izq.rstrip(" ")
            if izq and izq[-1] not in " \t(«\"“":
                izq += " "
            out[-1] = izq
            out.append("—" + der_sin)
            en_inciso = True
        else:
            out[-1] = izq.rstrip(" ")
            if der_sin and der_sin[0] not in ",.;:?!…)»\"” ":
                der_final = " " + der_sin
            else:
                der_final = der_sin
            out.append("—" + der_final)
            en_inciso = False
    return pref + "".join(out)


# Todo lo que setString() del párrafo aplanaría si difiere entre tramos: un subíndice (H₂O), un tachado, un
# tamaño distinto, un resaltado, un enlace, otro idioma o un estilo de carácter propio.
_PROPS_FIRMA_UNIFORME = (
    "CharPosture", "CharWeight", "CharColor", "CharFontName", "CharUnderline", "CharHidden",
    "CharHeight", "CharStrikeout", "CharEscapement", "CharEscapementHeight", "CharBackColor",
    "CharHighlight", "CharCaseMap", "CharStyleName", "CharLocale", "CharRelief", "CharShadowed",
    "CharContoured", "CharKerning", "CharScaleWidth", "HyperLinkURL", "RubyText",
    "CharUnderlineColor", "CharUnderlineHasColor", "CharBackTransparent", "CharOverline",
)


def _parrafo_texto_uniforme(parrafo):
    """True si todas las porciones del párrafo son texto plano con el mismo formato de carácter
    (sin campos, notas al pie, marcos ni enlaces con formato propio): en ese caso reemplazar el
    texto completo con setString conserva el formato igual que la edición quirúrgica."""
    try:
        firmas = set()
        enum_p = parrafo.createEnumeration()
        while enum_p.hasMoreElements():
            porc = enum_p.nextElement()
            if porc.getPropertyValue("TextPortionType") != "Text":
                return False
            firma = []
            for prop in _PROPS_FIRMA_UNIFORME:
                try:
                    v = porc.getPropertyValue(prop)
                except Exception:
                    v = None
                if hasattr(v, "Language"):  # Locale: lo comparable es idioma+país
                    v = (v.Language, v.Country)
                firma.append(getattr(v, "value", v) if v is not None and not isinstance(v, (int, float, str, bool, tuple)) else v)
            firmas.add(tuple(str(x) for x in firma))
            if len(firmas) > 1:
                return False
        return True
    except Exception:
        return False


def _tiene_codigo_en_linea(parrafo, fuentes_mono):
    """True si algún tramo del párrafo es código en línea: fuente monoespaciada o estilo de carácter de código.
    Sus «--», «...» y comillas son literales y el normalizador no debe convertirlos."""
    try:
        enum_p = parrafo.createEnumeration()
        while enum_p.hasMoreElements():
            porc = enum_p.nextElement()
            try:
                if porc.CharFontName in fuentes_mono:
                    return True
                if (porc.CharStyleName or "") in ("Source Text", "Texto fuente", "Code", "Código"):
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def _aplicar_diff_quirurgico_parrafo(parrafo, viejo, nuevo):
    """Modifica únicamente los tramos que cambiaron entre `viejo` y `nuevo` usando un cursor sobre el párrafo,
    de derecha a izquierda, para conservar cursivas, negritas, enlaces, notas al pie y campos.
    Optimización medida (2026-12-08): si el párrafo es de formato uniforme, se reemplaza de una vez
    (una llamada frente a ~80 ms por opcode con cursor nuevo desde el inicio); en párrafos mixtos se
    mantiene la edición quirúrgica opcode a opcode. Un cursor único reutilizado se midió más lento
    y dejó el cursor al final del párrafo tras cada setString, rompiendo las posiciones siguientes."""
    # La comprobación uniforme va ANTES del SequenceMatcher: medir en el clon mostró que el difflib
    # sobre un párrafo largo (~90 s en 14.790 caracteres) dominaba todo el coste, no las llamadas UNO.
    if _parrafo_texto_uniforme(parrafo):
        parrafo.setString(nuevo)
        return True
    # autojunk solo en parrafos muy largos: el difflib sin autojunk es O(n²) y domina el coste ahi;
    # el resultado (viejo -> nuevo) es exacto igual, solo cambia la granularidad de los tramos.
    sm = difflib.SequenceMatcher(None, viejo, nuevo, autojunk=len(viejo) > 4000)
    opcodes = [op for op in sm.get_opcodes() if op[0] != "equal"]
    if not opcodes:
        return False
    txt_obj = parrafo.getText()
    inicio_p = parrafo.getStart()
    for tag, i1, i2, j1, j2 in reversed(opcodes):
        cur = txt_obj.createTextCursorByRange(inicio_p)
        if i1 > 0:
            cur.goRight(i1, False)
        if i2 > i1:
            cur.goRight(i2 - i1, True)
        cur.setString(nuevo[j1:j2])
    return True


def normalizar_tipografia_doc(doc):
    """Normaliza diálogos y ortotipografía RAE en `doc` en un solo paso de Deshacer (Ctrl+Z).
    Devuelve resumen legible con el detalle de correcciones."""
    totales = collections.Counter()
    parrafos_cambiados = 0
    estilos_codigo = {"Preformatted Text", "Texto preformateado", "Source Text"}

    um = None
    undo_abierto = False

    def _asegurar_undo():
        nonlocal um, undo_abierto
        if undo_abierto:
            return
        try:
            um = doc.getUndoManager()
            um.enterUndoContext("Normalizar diálogos y tipografía RAE")
            undo_abierto = True
        except Exception:
            um = None

    fuentes_mono = {"Consolas", "Courier New", "Courier", "DejaVu Sans Mono",
                    "Liberation Mono", "Lucida Console", "Cascadia Code", "Cascadia Mono"}

    def procesar(enum):
        nonlocal parrafos_cambiados
        while enum.hasMoreElements():
            p = enum.nextElement()
            if not p.supportsService("com.sun.star.text.Paragraph"):
                continue
            try:
                nombre_estilo = p.ParaStyleName
                estilo_l = nombre_estilo.lower()
                if nombre_estilo in estilos_codigo:
                    continue
                if estilo_l.startswith("list") or "numerac" in estilo_l or "viñeta" in estilo_l:
                    continue  # viñeta/numeración: el guion inicial es de lista, no de diálogo
                if p.CharFontName in fuentes_mono or _tiene_codigo_en_linea(p, fuentes_mono):
                    continue  # código aunque el estilo no sea de código (también `--flag` en mitad de una frase)
            except Exception:
                pass
            viejo = p.getString()
            if not viejo:
                continue
            nuevo, c = normalizar_texto_parrafo(viejo)
            if nuevo != viejo:
                _asegurar_undo()
                if _aplicar_diff_quirurgico_parrafo(p, viejo, nuevo):
                    parrafos_cambiados += 1
                    for k, v in c.items():
                        if v:
                            totales[k] += v

    try:
        procesar(doc.Text.createEnumeration())
        # Tablas (la tesis las usa mucho) y notas al pie, dentro del mismo paso de Deshacer
        try:
            tablas = doc.getTextTables()
            for ti in range(tablas.getCount()):
                tabla = tablas.getByIndex(ti)
                # CellNames trae las celdas reales (las fusionadas aparecen una vez con su nombre ancla)
                for nombre_c in tabla.CellNames:
                    try:
                        procesar(tabla.getCellByName(nombre_c).getText().createEnumeration())
                    except Exception:
                        pass
        except Exception:
            pass
        try:
            notas = doc.getFootnotes()
            for ni in range(notas.getCount()):
                procesar(notas.getByIndex(ni).getText().createEnumeration())
        except Exception:
            pass
    finally:
        if undo_abierto and um is not None:
            try:
                um.leaveUndoContext()
            except Exception:
                pass

    if parrafos_cambiados == 0:
        return "No encontré detalles tipográficos por corregir: rayas, signos, espacios y abreviaturas ya están limpios."

    etiquetas = [
        ("guiones_dialogo", "guion(es) inicial(es) → raya «—»"),
        ("incisos_raya", "ajuste(s) de rayas e incisos RAE"),
        ("signos_apertura", "signo(s) «¡» corregido(s)"),
        ("puntuacion", "ajuste(s) de puntuación y «…»"),
        ("numero_legal", "abreviatura(s) «N.°» con espacio duro"),
        ("espacios", "limpieza(s) de espacios dobles o finales"),
        ("comillas_rectas", "comilla(s) recta(s) → «»"),
    ]
    partes = ["• %d %s" % (totales[k], desc) for k, desc in etiquetas if totales[k]]
    return (
        "Tipografía normalizada en %d párrafo(s) (puedes deshacer todo de una vez con Ctrl+Z):\n\n"
        % parrafos_cambiados
        + "\n".join(partes)
    )


# ==============================================================================
# 3. Radiografía y auditoría de prosa (novelWriter + Manuskript, 100 % local)
# ==============================================================================
_STOPWORDS_ES = set((
    "para como pero más mas este esta esto estos estas ese esa eso esos esas aquel aquella aquello "
    "entre sobre hasta desde hacia contra según segun durante mediante tras bajo ante cabe "
    "porque cuando donde mientras aunque como sino pues luego entonces además ademas también tambien "
    "había habia habían habian estaba estaban estuvo era eran fue fueron sería seria serían serian "
    "tiene tienen tenía tenia tenían tenian puede pueden podía podia podían podian hacer hecho "
    "mismo misma mismos mismas todo toda todos todas otro otra otros otras cada algún algun alguna "
    "algunos algunas ningún ningun ninguna nada nadie algo alguien quien quienes cual cuales cuyo cuya "
    "nosotros ustedes ellos ellas suyo suya suyos suyas nuestro nuestra vuestro "
    "dijo decir decía decia preguntó pregunto respondió respondio mientras tanto después despues antes "
    "ahora siempre nunca jamás jamas aquí aqui allí alli solo sólo muy poco mucho mucha muchos muchas "
    "para pero esto esta este ese esa eso esos esas"
).split())

_MULETILLAS = ("realmente", "básicamente", "literalmente", "simplemente", "obviamente", "totalmente", "prácticamente")
_RE_PALABRA = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+")
_RE_ORACION = re.compile(r"[^.!?…\n]+[.!?…]+")


_VOCALES_FUERTES = "aeoáéóAEOÁÉÓ"
_VOCALES_DEBILES = "iuüIUÜ"
_VOCALES_ACENT_DEB = "íúÍÚ"
_VOCALES = _VOCALES_FUERTES + _VOCALES_DEBILES + _VOCALES_ACENT_DEB


def contar_silabas_es(palabra):
    """Aproximación fiable del número de sílabas de una palabra española: grupos vocálicos, con diptongos
    (fuerte+débil o débil+débil sin tilde = 1 sílaba) e hiatos (dos fuertes o débil acentuada = 2)."""
    n = 0
    prev = ""
    for ch in palabra:
        if ch not in _VOCALES:
            prev = ""
            continue
        if not prev:
            n += 1
        else:
            # ¿continúa el mismo núcleo silábico?
            es_hiato = (
                (prev in _VOCALES_FUERTES and ch in _VOCALES_FUERTES)
                or ch in _VOCALES_ACENT_DEB
                or prev in _VOCALES_ACENT_DEB
            )
            if es_hiato:
                n += 1
        prev = ch
    return max(1, n)


_ABREV_ORACION = ("Sr", "Sra", "Srta", "Dr", "Dra", "Sta", "Sto", "págs", "pág", "vol",
                  "núm", "art", "cap", "Fig", "ej", "etc", "p")


def _segmentar_oraciones(texto):
    """Segmenta en oraciones protegiendo decimales, abreviaturas e iniciales («Sr.», «N.°», «3.5»),
    que si no inflan el conteo y sesgan INFLESZ y el ritmo oracional. El fragmento final de cada
    párrafo sin puntuación terminal también cuenta como oración."""
    protegido = re.sub(r"(\d)\.(\d)", r"\1·\2", texto)
    protegido = re.sub(r"\bN\.[°º]", "N·°", protegido)
    protegido = re.sub(r"\b(%s)\." % "|".join(_ABREV_ORACION), r"\1·", protegido)
    protegido = re.sub(r"\b([A-ZÁÉÍÓÚÑ])\.", r"\1·", protegido)
    oraciones = [o.strip() for o in _RE_ORACION.findall(protegido) if len(_RE_PALABRA.findall(o)) >= 2]
    resto = _RE_ORACION.sub("\n", protegido)
    oraciones += [f.strip() for f in resto.split("\n") if len(_RE_PALABRA.findall(f)) >= 3]
    return oraciones


def indice_inflesz(texto):
    """Índice Flesch-Szigriszt (INFLESZ) para español: 206,835 - 62,3·(sílabas/palabras) - (palabras/oraciones).
    Escala INFLESZ: <40 muy difícil · 40-55 algo difícil · 55-65 normal · 65-80 bastante fácil · >80 muy fácil.
    Devuelve (indice, etiqueta, n_oraciones) o (None, '', 0) si hay muy poco texto (< 50 palabras:
    por debajo el índice no es fiable). Las siglas sin vocales («Dr», «pp.») no cuentan como palabras."""
    palabras = [p for p in _RE_PALABRA.findall(texto) if any(v in p for v in _VOCALES)]
    oraciones = _segmentar_oraciones(texto)
    if len(palabras) < 50 or not oraciones:
        return None, "texto demasiado corto para medirlo (mínimo 50 palabras)", len(oraciones)
    silabas = sum(contar_silabas_es(p) for p in palabras)
    ind = 206.835 - 62.3 * (silabas / len(palabras)) - (len(palabras) / len(oraciones))
    if ind < 40:
        et = "muy difícil (académico/técnico)"
    elif ind < 55:
        et = "algo difícil (ensayo/prensa culta)"
    elif ind < 65:
        et = "normal (narrativa general)"
    elif ind < 80:
        et = "bastante fácil (narrativa ágil)"
    else:
        et = "muy fácil (infantil/juvenil)"
    return round(ind, 1), et, len(oraciones)


def frecuencia_palabras(texto, top=10):
    """Analizador de frecuencia estilo Manuskript: palabras de contenido (>=4 letras, sin vacías) más usadas.
    Con 4 letras entran motivos centrales de la narrativa («casa», «rey») que con 5 se perdían."""
    cont = collections.Counter(
        w.lower() for w in _RE_PALABRA.findall(texto) if len(w) >= 4 and w.lower() not in _STOPWORDS_ES
    )
    return cont.most_common(top)


FUENTES_LITERARIAS = [
    # (nombre de fuente instalada, descripción)
    ("EB Garamond", "clásica de libro, muy elegante"),
    ("Sitka Text", "pensada para lectura larga en pantalla"),
    ("Source Serif 4", "serif moderna muy legible"),
    ("Gentium Book Plus", "diseñada para textos largos, excelente con tildes"),
    ("Lora", "serif cálida de lectura cómoda"),
    ("Libre Baskerville", "baskerville para pantalla"),
    ("Palatino Linotype", "clásica humanista"),
    ("Georgia", "serif de pantalla, muy legible"),
    ("Cambria", "serif equilibrada de Office"),
    ("Atkinson Hyperlegible", "máxima legibilidad (baja visión)"),
    ("Inter", "sans moderna y neutra"),
    ("Segoe UI", "predeterminada AQUARIUS"),
    ("Times New Roman", "estándar de manuscrito y APA"),
]


def fuentes_disponibles():
    """Devuelve la lista [(nombre, descripción)] de FUENTES_LITERARIAS realmente instaladas en el sistema."""
    try:
        desk = _servicio("com.sun.star.frame.Desktop")
        tk = _servicio("com.sun.star.awt.Toolkit")
        dev = tk.createScreenCompatibleDevice(1, 1)
        nombres = {d.Name for d in dev.getFontDescriptors()}
    except Exception:
        nombres = set()
    if not nombres:
        return list(FUENTES_LITERARIAS)
    return [f for f in FUENTES_LITERARIAS if f[0] in nombres] or list(FUENTES_LITERARIAS)


def lista_tipografias():
    """Texto para el selector de tipografía: 1.ª línea = nombres instalados separados por '|';
    el resto, líneas numeradas «N. Nombre — descripción» para mostrar tal cual en el InputBox."""
    fuentes = fuentes_disponibles()
    lineas = ["|".join(n for n, _ in fuentes)]
    lineas += ["%d. %s — %s" % (i + 1, n, d) for i, (n, d) in enumerate(fuentes)]
    return "\n".join(lineas)


def cambiar_fuente_cuerpo(doc, fuente, tamano=0):
    """Cambia la fuente del texto tocando SOLO los valores directos de los estilos base
    (Estándar, Cuerpo de texto, Heading, ...): los demás heredan y siguen la cadena sin quedar
    «congelados» con una copia del nombre. No toca el formato directo del autor. Marca el documento
    como modificado si algo cambió. Devuelve el número de estilos ajustados directamente."""
    fam = doc.StyleFamilies.getByName("ParagraphStyles")
    nombres = ["Standard", "Text body", "Heading", "Title", "Subtitle", "Header", "Footer", "Quotations"]
    nombres += ["Heading %d" % n for n in range(1, 11)]
    nombres += ["Diálogo", "Nota de escena", "Separador de escena", "Primer párrafo de escena"]
    props = ("CharFontName", "CharFontNameAsian", "CharFontNameComplex")
    try:
        directo = uno.Enum("com.sun.star.beans.PropertyState", "DIRECT_VALUE")
    except Exception:
        directo = None
    cambiados = 0
    for n in nombres:
        if not fam.hasByName(n):
            continue
        est = fam.getByName(n)
        cambio = False
        for prop in props:
            try:
                if n != "Standard" and directo is not None and est.getPropertyState(prop) != directo:
                    continue  # heredado: seguirá a su padre sin tocarlo
                if est.getPropertyValue(prop) != fuente:
                    est.setPropertyValue(prop, fuente)
                    cambio = True
            except Exception:
                pass
        if tamano and n == "Standard":
            try:
                if est.CharHeight != float(tamano):
                    est.CharHeight = float(tamano)
                    cambio = True
            except Exception:
                pass
        if cambio:
            cambiados += 1
    if cambiados:
        try:
            doc.setModified(True)
        except Exception:
            pass
    return cambiados


def analizar_texto_prosa(texto, num_cap_titulos=0, num_escenas=1, palabras_por_escena=None, carpeta_muletillas=""):
    """Analiza un texto literario o académico y devuelve (resumen_corto, informe_markdown)."""
    palabras_lista = _RE_PALABRA.findall(texto)
    n_pal = len(palabras_lista)
    n_car = len(texto)
    if n_pal == 0:
        return "El documento aún está vacío (0 palabras).", "# Radiografía de prosa\n\nDocumento vacío.\n"

    parrafos = [p.strip() for p in texto.split("\n") if p.strip()]
    # Palabras en diálogo: párrafos que abren con raya "—" o guion "-" o tramos entre « » / “ ” / " "
    pal_dialogo = 0
    guiones_cortos = 0
    comillas_rectas = texto.count('"')
    for p in parrafos:
        if p.startswith("—"):
            # Máquina voz/inciso: tras la raya inicial hay voz; la siguiente abre inciso (narración);
            # al cerrarse el inciso, el tramo siguiente es voz solo si abre con ¿¡«“" o mayúscula sin
            # puntuación terminal previa (". Y se fue" y "y se fue" son narración; "—dijo— ¿cómo?" es voz).
            modo = "voz"
            for tramo in p.split("—")[1:]:
                if modo == "post":
                    s_post = tramo.lstrip()
                    if s_post[:1] in ".,;:":
                        resto_post = s_post[1:].lstrip()
                        modo = "voz" if resto_post[:1] in "¿¡«“\"" else "narr"
                    elif s_post[:1] in "¿¡«“\"" or s_post[:1].isupper():
                        modo = "voz"
                    else:
                        modo = "narr"
                if modo in ("voz", "narr"):
                    if modo == "voz":
                        pal_dialogo += len(_RE_PALABRA.findall(tramo))
                    modo = "inciso"
                else:  # inciso: narración entre rayas; el tramo siguiente se clasifica como "post"
                    modo = "post"
        else:
            if re.match(r"^-[A-ZÁÉÍÓÚÑa-záéíóúñ¿¡]", p):
                guiones_cortos += 1
            for m in re.finditer(r"«([^»\n]+)»|“([^”\n]+)”|\"([^\"\n]+)\"", p):
                frag = m.group(1) or m.group(2) or m.group(3) or ""
                pal_dialogo += len(_RE_PALABRA.findall(frag))

    pct_dialogo = min(100.0, round(pal_dialogo * 100.0 / max(1, n_pal), 1))
    paginas_libro = round(n_pal / 250.0, 1)
    min_lectura = max(1, int(round(n_pal / 220.0)))

    # Ritmo oracional
    oraciones = _segmentar_oraciones(texto)
    largos_or = [(len(_RE_PALABRA.findall(o)), o) for o in oraciones]
    prom_oracion = round(sum(n for n, _ in largos_or) / max(1, len(largos_or)), 1) if largos_or else float(n_pal)
    largas = sorted([x for x in largos_or if x[0] > 45], key=lambda x: -x[0])

    # Arranques repetidos (anáfora involuntaria): mismas 2 primeras palabras en 3+ oraciones seguidas
    firmas_or = []
    for o in oraciones:
        toks_or = [w.lower() for w in _RE_PALABRA.findall(o)]
        firmas_or.append(" ".join(toks_or[:2]) if len(toks_or) >= 2 else "")
    anaforas = []
    _i_an = 0
    while _i_an < len(firmas_or):
        _j_an = _i_an + 1
        while _j_an < len(firmas_or) and firmas_or[_j_an] == firmas_or[_i_an] and firmas_or[_i_an]:
            _j_an += 1
        if _j_an - _i_an >= 3:
            anaforas.append((firmas_or[_i_an], _j_an - _i_an, _i_an + 1))
        _i_an = max(_j_an, _i_an + 1)

    # Nombres propios frecuentes: capitalizadas a media oración (>=3 veces); borrador de personajes/lugares
    _cont_prop = collections.Counter()
    for o in oraciones:
        for _pos_w, _w_o in enumerate(_RE_PALABRA.findall(o)):
            if _pos_w == 0 or len(_w_o) < 3 or not _w_o[:1].isupper():
                continue
            if _w_o.isupper() or _w_o.lower() in _STOPWORDS_ES:
                continue
            _cont_prop[_w_o.lower()] += 1
    nombres_propios = [(w, c) for w, c in _cont_prop.most_common(12) if c >= 3]

    # Ecos léxicos cercanos (misma palabra >= 5 letras, no stopword, repetida a <= 25 palabras)
    ult_pos = {}
    ecos = collections.Counter()
    minusculas = [w.lower() for w in palabras_lista]
    for idx, w in enumerate(minusculas):
        if len(w) >= 5 and w not in _STOPWORDS_ES:
            if w in ult_pos and (idx - ult_pos[w]) <= 25:
                ecos[w] += 1
            ult_pos[w] = idx
    top_ecos = ecos.most_common(6)

    # Adverbios en -mente y muletillas
    mente = collections.Counter(
        w for w in minusculas if len(w) >= 7 and w.endswith("mente") and w not in ("elemente", "comente", "aumente", "alimente", "lamente")
    )
    total_mente = sum(mente.values())
    dens_mente = round(total_mente * 1000.0 / n_pal, 1)  # por cada 1.000 palabras
    muletillas = list(_MULETILLAS)
    if carpeta_muletillas:
        try:
            with open(os.path.join(carpeta_muletillas, "muletillas.txt"), encoding="utf-8") as f_mu:
                for ln_mu in f_mu:
                    w_mu = ln_mu.strip().lower()
                    if w_mu and not w_mu.startswith("#") and w_mu not in muletillas:
                        muletillas.append(w_mu)
        except Exception:
            pass
    mul_conteo = [(m, minusculas.count(m)) for m in muletillas if minusculas.count(m) > 0]

    # Signos ¿ / ¡ desbalanceados
    dif_q = abs(texto.count("¿") - texto.count("?"))
    dif_e = abs(texto.count("¡") - texto.count("!"))
    dobles_esp = len(re.findall(r" {2,}", texto))

    escenas = palabras_por_escena or [n_pal]
    esc_min, esc_max = min(escenas), max(escenas)
    inflesz, inflesz_et, _n_or = indice_inflesz(texto)
    top_frec = frecuencia_palabras(texto, 8)

    # Resumen compacto para MsgBox
    lineas_res = [
        "VOLUMEN Y RITMO",
        "• Palabras: %s  (~%.1f págs. de libro · ~%d min de lectura)" % (f"{n_pal:,}".replace(",", "."), paginas_libro, min_lectura),
        "• Balance voz: %.1f %% diálogo  /  %.1f %% narración" % (pct_dialogo, 100.0 - pct_dialogo),
        "• Oraciones: media de %.1f palabras (%d mayores de 45 pal.)" % (prom_oracion, len(largas)),
        "• Legibilidad INFLESZ: %s" % (("%.1f — %s" % (inflesz, inflesz_et)) if inflesz is not None else inflesz_et),
        "• Estructura: %d título(s) · %d escena(s) (de %d a %d pal.)" % (num_cap_titulos, len(escenas), esc_min, esc_max),
        "",
        "ESTILO Y REPETICIONES CERCANAS (≤ 25 palabras)",
        "• Ecos cercanos: " + (", ".join("%s (×%d)" % (w, c) for w, c in top_ecos) if top_ecos else "ninguno notable"),
        "• Palabras más usadas: " + (", ".join("%s (×%d)" % (w, c) for w, c in top_frec[:5]) if top_frec else "—"),
        "• Adverbios en -mente: %d (%.1f por cada 1.000 pal.)%s"
        % (total_mente, dens_mente, (" — top: " + ", ".join("%s ×%d" % x for x in mente.most_common(4))) if mente else ""),
    ]
    if mul_conteo:
        lineas_res.append("• Muletillas: " + ", ".join("%s (×%d)" % x for x in mul_conteo))
    if anaforas:
        lineas_res.append("• Arranques repetidos: " + ", ".join("«%s» ×%d" % (f, c) for f, c, _n in anaforas[:3]))
    if nombres_propios:
        lineas_res.append("• Nombres propios frecuentes: " + ", ".join("%s (×%d)" % (w.capitalize(), c) for w, c in nombres_propios[:3]))

    alertas = []
    if guiones_cortos:
        alertas.append("%d diálogo(s) con guion corto «-»" % guiones_cortos)
    if dif_q:
        alertas.append("¿/? desparejados (dif. %d)" % dif_q)
    if dif_e:
        alertas.append("¡/! desparejados (dif. %d)" % dif_e)
    if dobles_esp:
        alertas.append("%d espacio(s) doble(s)" % dobles_esp)
    if comillas_rectas:
        alertas.append('%d comilla(s) recta(s) "' % comillas_rectas)
    if alertas:
        lineas_res += ["", "LIMPIEZA PENDIENTE (usa Ctrl+Alt+Shift+D)", "• " + " · ".join(alertas)]

    # Informe Markdown completo para guardar en datos\ultimo-analisis-prosa.md
    hoy = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    md = [
        "# Radiografía y auditoría de prosa",
        "",
        "_Generado el %s_" % hoy,
        "",
        "## 1. Métricas generales",
        "| Métrica | Valor |",
        "|---|---|",
        "| Palabras | %d |" % n_pal,
        "| Caracteres | %d |" % n_car,
        "| Páginas estimadas (250 pal/pág) | %.1f |" % paginas_libro,
        "| Tiempo de lectura estimado | %d min |" % min_lectura,
        "| Diálogo vs. narración | %.1f %% diálogo / %.1f %% narración |" % (pct_dialogo, 100.0 - pct_dialogo),
        "| Promedio por oración | %.1f palabras |" % prom_oracion,
        "| Legibilidad INFLESZ (Flesch-Szigriszt) | %s |" % (("%.1f — %s" % (inflesz, inflesz_et)) if inflesz is not None else inflesz_et),
        "| Capítulos / títulos | %d |" % num_cap_titulos,
        "| Escenas detectadas | %d (mín. %d / máx. %d palabras) |" % (len(escenas), esc_min, esc_max),
        "",
        "## 2. Ecos léxicos cercanos (repeticiones a ≤ 25 palabras)",
    ]
    if top_ecos:
        md += ["- **%s**: %d choque(s) cercano(s)" % (w, c) for w, c in ecos.most_common(12)]
    else:
        md.append("- Sin repeticiones cercanas relevantes.")
    md += ["", "## 2b. Palabras de contenido más usadas (analizador de frecuencia)"]
    md += ["- **%s**: %d" % (w, c) for w, c in frecuencia_palabras(texto, 12)] or ["- Sin datos."]
    if anaforas:
        md += ["", "## 2c. Arranques repetidos (revisar si son anáfora involuntaria)"]
        md += ["- **«%s»**: %d oraciones seguidas (desde la oración %d)" % (f, c, n) for f, c, n in anaforas]
    if nombres_propios:
        md += ["", "## 2d. Nombres propios frecuentes (borrador de personajes/lugares)"]
        md += ["- **%s**: %d menciones a media oración" % (w.capitalize(), c) for w, c in nombres_propios]
    md += ["", "## 3. Adverbios en `-mente` (%d en total, %.1f por 1.000 palabras)" % (total_mente, dens_mente)]
    if mente:
        md += ["- `%s`: %d" % (w, c) for w, c in mente.most_common(12)]
    else:
        md.append("- Ninguno.")
    if largas:
        md += ["", "## 4. Oraciones extensas (> 45 palabras: revisar ritmo y respiración)"]
        for n_o, o in largas[:6]:
            frag = re.sub(r"\s+", " ", o).strip()
            md.append("- **(%d pal.)** %s" % (n_o, frag[:160] + ("…" if len(frag) > 160 else "")))
    if alertas:
        md += ["", "## 5. Detalles ortotipográficos detectados", "- " + "\n- ".join(alertas)]
    md.append("")
    return "\n".join(lineas_res), "\n".join(md)


def _metricas_v3(texto):
    """Métricas rápidas v3 para el informe HTML: ecos léxicos en ventana de 50 palabras agrupando
    por raíz simple (5 primeras letras sin tildes), bloques de ritmo (4+ oraciones de longitud
    similar), oraciones >45 palabras con contexto y densidad de adverbios en -mente. Solo lee."""
    import unicodedata
    palabras = _RE_PALABRA.findall(texto)
    minus = [w.lower() for w in palabras]
    oraciones = _segmentar_oraciones(texto)

    def raiz(w):
        return "".join(c for c in unicodedata.normalize("NFD", w) if unicodedata.category(c) != "Mn")[:5]

    def contexto_de(w_busc):
        wl = w_busc.lower()
        for o in oraciones:
            if wl in [x.lower() for x in _RE_PALABRA.findall(o)]:
                return re.sub(r"\s+", " ", o).strip()[:160]
        return ""

    ecos = collections.Counter()
    ctx_ecos = {}
    ventana = collections.Counter()
    cola = collections.deque()
    for w in minus:
        r = raiz(w) if len(w) >= 6 else None
        if r and w not in _STOPWORDS_ES:
            if ventana[r] >= 2:
                ecos[r] += 1
                if r not in ctx_ecos:
                    ctx_ecos[r] = contexto_de(w)
            ventana[r] += 1
            cola.append(r)
        else:
            cola.append(None)
        if len(cola) > 50:
            vieja = cola.popleft()
            if vieja:
                ventana[vieja] -= 1
    ecos50 = [(r, c, ctx_ecos.get(r, "")) for r, c in ecos.most_common(12)]

    largos = [len(_RE_PALABRA.findall(o)) for o in oraciones]
    bloques = []
    i_b = 0
    while i_b < len(largos):
        mn = mx = largos[i_b]
        j_b = i_b + 1
        while j_b < len(largos):
            nmn = min(mn, largos[j_b])
            nmx = max(mx, largos[j_b])
            if nmx - nmn > 3:
                break
            mn, mx = nmn, nmx
            j_b += 1
        if j_b - i_b >= 4:
            bloques.append((i_b + 1, j_b - i_b, largos[i_b:j_b]))
            i_b = j_b
        else:
            i_b += 1
    largas = sorted((n, re.sub(r"\s+", " ", o).strip()[:160]) for n, o in zip(largos, oraciones) if n > 45)
    largas = [(n, t) for n, t in sorted(largas, key=lambda x: -x[0])[:8]]
    mente = collections.Counter(
        w for w in minus if len(w) >= 7 and w.endswith("mente")
        and w not in ("elemente", "comente", "aumente", "alimente", "lamente"))
    return {"ecos50": ecos50, "bloques": bloques, "largas": largas,
            "mente": mente.most_common(12), "dens_mente": round(sum(mente.values()) * 1000.0 / max(1, len(palabras)), 1)}


def construir_informe_html(texto, carpeta_muletillas="", resumen=None, md=None):
    """Informe HTML local (tema oscuro) con las métricas v3 + el informe Markdown completo escapado.
    Si se pasan resumen y md ya calculados (con títulos y escenas del documento) se reutilizan: rehacer
    el análisis sobre el texto plano perdía la estructura y además duplicaba el trabajo."""
    import html as _html
    if resumen is None or md is None:
        resumen, md = analizar_texto_prosa(texto, carpeta_muletillas=carpeta_muletillas)
    v3 = _metricas_v3(texto)
    esc = _html.escape
    hoy = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    p = ["<!DOCTYPE html><html lang=\"es\"><head><meta charset=\"utf-8\">",
         "<title>Radiografía de prosa</title>",
         "<style>body{font-family:'Segoe UI',system-ui,sans-serif;background:#111;color:#D8E6E8;margin:24px;line-height:1.5}"
         "h1{color:#7DD3C7;font-size:22px}h2{color:#8FB8D8;font-size:16px;margin-top:28px}"
         "pre{background:#1a1a1a;padding:12px;border-radius:8px;overflow:auto;white-space:pre-wrap}"
         "table{border-collapse:collapse}td,th{border:1px solid #333;padding:4px 10px;text-align:left}"
         "th{color:#7DD3C7}.ctx{color:#A8BEC4;font-style:italic}</style></head><body>",
         "<h1>Radiografía y auditoría de prosa</h1>",
         "<p>Generado el %s · Informe local (solo lectura: el documento no se modifica).</p>" % hoy,
         "<h2>Resumen</h2><pre>%s</pre>" % esc(resumen),
         "<h2>Ecos léxicos — ventana de 50 palabras (por raíz)</h2>"]
    if v3["ecos50"]:
        p.append("<table><tr><th>Raíz</th><th>Veces en ventana</th><th>Contexto</th></tr>")
        for r, c, ctx in v3["ecos50"]:
            p.append("<tr><td>%s</td><td>%d</td><td class='ctx'>%s</td></tr>" % (esc(r), c, esc(ctx)))
        p.append("</table>")
    else:
        p.append("<p>Sin ecos repetidos en ventana de 50 palabras.</p>")
    p.append("<h2>Ritmo sintáctico</h2>")
    if v3["bloques"]:
        p.append("<table><tr><th>Desde la oración</th><th>Oraciones seguidas</th><th>Longitudes (palabras)</th></tr>")
        for ini, cant, lens in v3["bloques"]:
            p.append("<tr><td>%d</td><td>%d</td><td>%s</td></tr>" % (ini, cant, ", ".join(str(x) for x in lens)))
        p.append("</table>")
    else:
        p.append("<p>Sin bloques de 4+ oraciones de longitud similar.</p>")
    if v3["largas"]:
        p.append("<h3>Oraciones extensas (&gt;45 palabras)</h3><table><tr><th>Palabras</th><th>Contexto</th></tr>")
        for n, t in v3["largas"]:
            p.append("<tr><td>%d</td><td class='ctx'>%s</td></tr>" % (n, esc(t)))
        p.append("</table>")
    p.append("<p>Densidad de adverbios en <code>-mente</code>: <strong>%s por cada 1.000 palabras</strong>%s</p>" % (
        str(v3["dens_mente"]).replace(".", ","),
        (" — top: " + ", ".join("%s ×%d" % (w, c) for w, c in v3["mente"][:6])) if v3["mente"] else ""))
    p.append("<h2>Informe completo (Markdown)</h2><pre>%s</pre>" % esc(md))
    p.append("</body></html>")
    return "\n".join(p)


def _obtener_seleccion(doc):
    """(rango, texto) de la selección actual. getCurrentSelection() puede ser None en documentos
    ocultos/sin vista activa aunque el ViewCursor sí tenga selección: se usa como respaldo."""
    try:
        sel = doc.getCurrentSelection()
        if sel is not None:
            if hasattr(sel, "getCount"):
                if sel.getCount() >= 1:
                    rango = sel.getByIndex(0)
                    return rango, rango.getString()
            elif hasattr(sel, "getString"):
                return sel, sel.getString()
    except Exception:
        pass
    try:
        ctrl = doc.getCurrentController()
        if ctrl is not None:
            vc = ctrl.getViewCursor()
            if vc is not None:
                txt = vc.getString()
                if txt:
                    return vc, txt
    except Exception:
        pass
    return None, ""


def analizar_prosa_doc(doc, ruta_informe=""):
    """Analiza la selección actual (si supera 20 caracteres) o todo el documento Writer."""
    carpeta_mu = os.path.dirname(os.path.abspath(ruta_informe)) if ruta_informe else ""
    _rango_sel, texto_sel = _obtener_seleccion(doc)
    if len(texto_sel.strip()) <= 20:
        texto_sel = ""

    if texto_sel:
        resumen, md = analizar_texto_prosa(texto_sel, carpeta_muletillas=carpeta_mu)
        resumen = "[Analizando fragmento seleccionado]\n\n" + resumen
    else:
        bloques = []
        escenas = []
        actual_esc = 0
        titulos = 0
        enum = doc.Text.createEnumeration()
        while enum.hasMoreElements():
            p = enum.nextElement()
            if not p.supportsService("com.sun.star.text.Paragraph"):
                continue
            s = p.getString()
            est = ""
            try:
                est = p.ParaStyleName
            except Exception:
                pass
            if est.startswith("Heading"):
                titulos += 1
                if actual_esc > 0:
                    escenas.append(actual_esc)
                    actual_esc = 0
            elif est == "Separador de escena" or s.strip() in ("* * *", "#", "---"):
                if actual_esc > 0:
                    escenas.append(actual_esc)
                    actual_esc = 0
                continue
            actual_esc += len(_RE_PALABRA.findall(s))
            bloques.append(s)
        if actual_esc > 0 or not escenas:
            escenas.append(actual_esc)
        resumen, md = analizar_texto_prosa("\n".join(bloques), titulos, len(escenas), escenas, carpeta_muletillas=carpeta_mu)

    if ruta_informe:
        resumen_base = resumen
        try:
            os.makedirs(os.path.dirname(os.path.abspath(ruta_informe)), exist_ok=True)
            with open(ruta_informe, "w", encoding="utf-8", newline="\n") as f:
                f.write(md)
            resumen += "\n\n(Informe completo guardado en datos\\ultimo-analisis-prosa.md)"
            # «x.md» → «x.html» (antes [:-3]+"html" daba «xhtml» sin punto y Basic nunca encontraba el informe)
            ruta_html = os.path.splitext(ruta_informe)[0] + ".html" if ruta_informe.lower().endswith(".md") \
                else ruta_informe + ".html"
            with open(ruta_html, "w", encoding="utf-8", newline="\n") as f:
                f.write(construir_informe_html(texto_sel if texto_sel else "\n".join(bloques),
                                               carpeta_muletillas=carpeta_mu, resumen=resumen_base, md=md))
            resumen += "\n(Informe HTML: " + os.path.basename(ruta_html) + ")"
        except Exception:
            pass
    return resumen


# ==============================================================================
# 4. Insertar separador de escena (* * *) con un atajo (Ctrl+Alt+Shift+E)
# ==============================================================================
def insertar_separador_escena(doc):
    """Inserta un párrafo con el estilo 'Separador de escena' (* * *) y deja el cursor en Cuerpo de texto debajo."""
    para_fam = doc.StyleFamilies.getByName("ParagraphStyles")
    if not para_fam.hasByName("Separador de escena"):
        sep = doc.createInstance("com.sun.star.style.ParagraphStyle")
        para_fam.insertByName("Separador de escena", sep)
        sep.ParentStyle = "Standard"
        sep.ParaAdjust = 3
        sep.ParaFirstLineIndent = 0
        sep.ParaTopMargin = 400
        sep.ParaBottomMargin = 400
        sep.FollowStyle = "Text body"

    um = None
    try:
        um = doc.getUndoManager()
        um.enterUndoContext("Insertar separador de escena")
    except Exception:
        um = None
    try:
        vc = doc.getCurrentController().getViewCursor()
        txt = vc.getText()
        cur = txt.createTextCursorByRange(vc.getEnd())
        # Si el párrafo actual no está vacío, abrir párrafo nuevo antes del separador
        cur_p = txt.createTextCursorByRange(cur)
        cur_p.gotoStartOfParagraph(True)
        if cur_p.getString().strip() != "":
            txt.insertControlCharacter(cur, 0, False)
        cur.ParaStyleName = "Separador de escena"
        txt.insertString(cur, "* * *", False)
        txt.insertControlCharacter(cur, 0, False)
        cur.ParaStyleName = "Text body" if para_fam.hasByName("Text body") else "Standard"
        vc.gotoRange(cur, False)
    finally:
        if um is not None:
            try:
                um.leaveUndoContext()
            except Exception:
                pass
    return "* * *"


# ==============================================================================
# 5. Progreso del sprint en vivo (S2) + meta diaria y estadísticas (FocusWriter / S3)
# ==============================================================================
_SPRINT_ESTADO = _singleton_proceso("sprint_estado", lambda: {"listener": None, "doc": None, "ind": None})

# Sin LibreOffice (pruebas puras con el Python del sistema) no hay bases UNO: una sola base object.
_SPRINT_BASES = (unohelper.Base, XModifyListener) if uno is not None else (object,)


def _sprint_hilo_principal(fn):
    try:
        ac = _servicio("com.sun.star.awt.AsyncCallback")
        ac.addCallback(_CallbackUNO(fn), None)
    except Exception:
        pass


def _registrar_sprint_csv(carpeta_datos, dt_inicio, minutos, palabras_netas, doc_titulo):
    if not carpeta_datos:
        return
    os.makedirs(carpeta_datos, exist_ok=True)
    ruta_csv = os.path.join(carpeta_datos, "registro-sprints.csv")
    nuevo = not os.path.exists(ruta_csv)
    ritmo = int(round(palabras_netas / minutos)) if minutos > 0.05 else 0
    fila = "%s;%s;%.1f;%d;%d;%s\r\n" % (
        dt_inicio.strftime("%Y-%m-%d"),
        dt_inicio.strftime("%H:%M"),
        max(0.0, float(minutos)),
        int(palabras_netas),
        ritmo,
        str(doc_titulo or "Sin título").replace(";", ","),
    )
    with open(ruta_csv, "a", encoding="utf-8", newline="") as f:
        if nuevo:
            f.write("fecha;hora_inicio;minutos;palabras;palabras_por_minuto;documento\r\n")
        f.write(fila)


class _EscuchaSprint(*_SPRINT_BASES):
    def __init__(self, doc, pal_inicio, t_inicio, meta_min, meta_palabras=0,
                 auto_registrar=False, carpeta_datos=""):
        self.doc = doc
        self.pal_inicio = int(pal_inicio)
        self.t_inicio = float(t_inicio)
        self.dt_inicio = datetime.datetime.now()
        self.meta_min = max(0, int(meta_min))
        self.meta_palabras = max(0, int(meta_palabras))
        if self.meta_palabras == 0 and self.meta_min == 0:
            self.meta_min = 25
        self.auto_registrar = bool(auto_registrar)
        self.carpeta_datos = carpeta_datos or ""
        self.pausado = False
        self.pausado_acum = 0.0
        self.pausa_desde = 0.0
        self.ultimo_refresco = 0.0
        self._cerrado = False
        self._stop_ev = threading.Event()
        self._ticker = None
        self.ind = None
        try:
            self.ind = doc.getCurrentController().getFrame().createStatusIndicator()
            if self.meta_palabras > 0:
                self.ind.start("Sprint: +0/%d palabras" % self.meta_palabras, 100)
            else:
                self.ind.start("Sprint (%d min): +0 palabras" % self.meta_min, 100)
            self.ind.setValue(0)
        except Exception:
            self.ind = None
        if uno is not None and (self.meta_min > 0 or self.auto_registrar):
            self._ticker = threading.Thread(target=self._bucle_tick, daemon=True)
            self._ticker.start()

    def tiempo_efectivo_seg(self, ahora=None):
        ts = time.time() if ahora is None else float(ahora)
        if self.pausado and self.pausa_desde:
            return max(0.0, self.pausa_desde - self.t_inicio - self.pausado_acum)
        return max(0.0, ts - self.t_inicio - self.pausado_acum)

    def _bucle_tick(self):
        while not self._stop_ev.wait(1.0):
            if self._cerrado:
                break
            if not self.pausado:
                _sprint_hilo_principal(self._tick_principal)

    def _tick_principal(self):
        if self._cerrado or self.pausado or _SPRINT_ESTADO.get("listener") is not self:
            return
        self._evaluar(desde_tick=True)

    def modified(self, ev):
        # DEUDA C-sprint: tras cerrar/disposing, un modified tardio no debe tocar UNO.
        if self._cerrado or self.pausado:
            return
        ahora = time.time()
        if ahora - self.ultimo_refresco < 0.8:
            return
        self._evaluar(desde_tick=False)

    def _evaluar(self, desde_tick=False):
        if self._cerrado or self.pausado or self.doc is None:
            return
        ahora = time.time()
        self.ultimo_refresco = ahora
        try:
            eff_seg = max(0.6, self.tiempo_efectivo_seg(ahora))
            trans_min = eff_seg / 60.0
            ganadas = int(self.doc.WordCount) - self.pal_inicio
            if self.meta_palabras > 0:
                pct_w = min(100, max(0, int(round(ganadas * 100.0 / self.meta_palabras))))
                if self.ind is not None:
                    self.ind.setText("Sprint: %+d/%d pal." % (ganadas, self.meta_palabras))
                    self.ind.setValue(pct_w)
                if ganadas >= self.meta_palabras:
                    self._completar_auto()
                return
            ritmo = int(round(ganadas / trans_min)) if trans_min >= 0.05 else 0
            pct = min(100, max(0, int(round(trans_min * 100.0 / max(1, self.meta_min)))))
            rest = max(0.0, self.meta_min - trans_min)
            msg = "Sprint: %+d pal. · %.1f min rest. · %d pal/min" % (ganadas, rest, ritmo)
            if self.ind is not None:
                self.ind.setText(msg)
                self.ind.setValue(pct)
            if self.meta_min > 0 and trans_min >= self.meta_min:
                self._completar_auto()
            elif desde_tick:
                esc_c = _CONTADOR_ESTADO.get("listener")
                if esc_c is not None and (ahora - getattr(esc_c, "ultimo", 0.0)) >= 4.0:
                    esc_c._emitir_seguro()
        except Exception:
            pass

    def _completar_auto(self):
        vis = _es_vista_writer_visible(self.doc)
        if self.auto_registrar:
            res = finalizar_sprint_completo(auto=True)
            _emitir_resp_hud({"ok": True, "mensaje": res})
        else:
            detener_monitor_sprint()
        if vis:
            try:
                import winsound
                winsound.Beep(880, 120)
            except Exception:
                pass

    def pausar_alternar(self):
        ahora = time.time()
        if not self.pausado:
            self.pausado = True
            self.pausa_desde = ahora
        else:
            if self.pausa_desde:
                self.pausado_acum += max(0.0, ahora - self.pausa_desde)
            self.pausa_desde = 0.0
            self.pausado = False
        return self.pausado

    def disposing(self, ev):
        # El documento se esta disponiendo: NO llamar de vuelta a su UNO
        # (removeModifyListener/ind.end reentran al puente durante el dispose y pueden
        # competir con el siguiente dispatch Basic->Python: cuelgue verificado en la suite).
        # Solo marcar cerrado y soltar el estado global; LO descarta el listener solo.
        self._cerrado = True
        self._stop_ev.set()
        self.ind = None
        self.doc = None  # DEUDA C-sprint: soltar el documento dispuesto (sin retener zombis)
        if _SPRINT_ESTADO.get("listener") is self:
            _SPRINT_ESTADO["listener"] = None
            _SPRINT_ESTADO["doc"] = None

    def cerrar(self):
        # Idempotente y con la marca puesta ANTES de tocar UNO: un disposing tardio
        # (o un segundo detener) no debe reentrar al puente sobre un doc a medio cerrar.
        if self._cerrado:
            return
        self._cerrado = True
        self._stop_ev.set()
        # Desengancharse del documento y limpiar el estado global: si no, el listener queda
        # reteniendo doc+listener en _SPRINT_ESTADO tras cerrar la ventana (documento zombi).
        try:
            if self.doc is not None:
                self.doc.removeModifyListener(self)
        except Exception:
            pass
        if self.ind is not None:
            try:
                self.ind.end()
            except Exception:
                pass
            self.ind = None
        if _SPRINT_ESTADO.get("listener") is self:
            _SPRINT_ESTADO["listener"] = None
            _SPRINT_ESTADO["doc"] = None


def iniciar_monitor_sprint(doc, pal_inicio, meta_min, meta_palabras=0,
                           auto_registrar=False, carpeta_datos=""):
    detener_monitor_sprint()
    esc = None
    try:
        esc = _EscuchaSprint(
            doc, int(pal_inicio), time.time(), int(meta_min), int(meta_palabras),
            auto_registrar=auto_registrar, carpeta_datos=carpeta_datos,
        )
        doc.addModifyListener(esc)
        _SPRINT_ESTADO["listener"] = esc
        _SPRINT_ESTADO["doc"] = doc
        esc_c = _CONTADOR_ESTADO.get("listener")
        if esc_c is not None:
            esc_c._emitir_seguro()
        return "OK"
    except Exception as e:
        if esc is not None:
            esc.cerrar()
        return str(e)


def detener_monitor_sprint():
    # DEUDA C-sprint: delegar SOLO en cerrar() (desenganche idempotente con la marca
    # _cerrado puesta antes de tocar UNO + limpieza del estado global).
    esc = _SPRINT_ESTADO.get("listener")
    if esc is not None:
        esc.cerrar()
    else:
        _SPRINT_ESTADO["listener"] = None
        _SPRINT_ESTADO["doc"] = None
    esc_c = _CONTADOR_ESTADO.get("listener")
    if esc_c is not None:
        try:
            esc_c._emitir_seguro()
        except Exception:
            pass
    return "OK"


def monitor_sprint_activo():
    """True si hay un monitor de sprint escuchando ahora mismo (tras auto-stop devuelve False)."""
    return _SPRINT_ESTADO.get("listener") is not None


def sprint_estado_dict():
    esc = _SPRINT_ESTADO.get("listener")
    if esc is None or esc._cerrado:
        return {"activo": False}
    try:
        pal_act = int(esc.doc.WordCount) if esc.doc is not None else esc.pal_inicio
    except Exception:
        pal_act = esc.pal_inicio
    ganadas = pal_act - esc.pal_inicio
    return {
        "activo": True,
        "inicio_ts": esc.t_inicio,
        "pal_inicio": esc.pal_inicio,
        "ganadas": ganadas,
        "meta_min": esc.meta_min,
        "meta_palabras": esc.meta_palabras,
        "pausado": esc.pausado,
        "pausado_acum": esc.pausado_acum,
        "pausa_desde_ts": esc.pausa_desde,
        "transcurrido_seg": esc.tiempo_efectivo_seg(),
        "titulo": str(getattr(esc.doc, "Title", "") or "Sin título") if esc.doc is not None else "",
    }


def sprint_estado_json():
    return json.dumps(sprint_estado_dict())


def iniciar_sprint_completo(doc=None, meta_min=25, meta_palabras=0, carpeta_datos=""):
    d = _doc_activo(doc)
    if d is None:
        return "Error: sin documento Writer activo."
    ddir = _datos_dir_actual(carpeta_datos)
    pal0 = int(d.WordCount)
    r = iniciar_monitor_sprint(
        d, pal0, int(meta_min or 0), int(meta_palabras or 0),
        auto_registrar=True, carpeta_datos=ddir,
    )
    if r == "OK":
        if int(meta_palabras or 0) > 0:
            return "Sprint iniciado (%d pal.)" % int(meta_palabras)
        return "Sprint iniciado (%d min)" % max(1, int(meta_min or 25))
    return "Error: " + str(r)


def pausar_reanudar_sprint():
    esc = _SPRINT_ESTADO.get("listener")
    if esc is None or esc._cerrado:
        return "No hay un sprint activo."
    pausado = esc.pausar_alternar()
    esc_c = _CONTADOR_ESTADO.get("listener")
    if esc_c is not None:
        esc_c._emitir_seguro()
    return "Sprint en pausa." if pausado else "Sprint reanudado."


def finalizar_sprint_completo(auto=False, carpeta_datos=""):
    esc = _SPRINT_ESTADO.get("listener")
    if esc is None or esc._cerrado:
        return "No hay un sprint activo."
    doc_sp = esc.doc
    dt_ini = esc.dt_inicio
    n_min = max(0.1, esc.tiempo_efectivo_seg() / 60.0)
    try:
        pal_fin = int(doc_sp.WordCount) if doc_sp is not None else esc.pal_inicio
        titulo = str(getattr(doc_sp, "Title", "") or "Sin título") if doc_sp is not None else "Sin título"
    except Exception:
        pal_fin = esc.pal_inicio
        titulo = "Sin título"
    n_pal = pal_fin - esc.pal_inicio
    ddir = esc.carpeta_datos or _datos_dir_actual(carpeta_datos)
    meta_min = esc.meta_min
    meta_pal = esc.meta_palabras
    detener_monitor_sprint()
    try:
        _registrar_sprint_csv(ddir, dt_ini, n_min, n_pal, titulo)
        if doc_sp is not None:
            registrar_cierre_sprint(doc_sp, ddir, n_min, n_pal)
    except Exception:
        pass
    if auto and os.name == "nt":
        try:
            import winsound
            winsound.MessageBeep(getattr(winsound, "MB_ICONASTERISK", 0))
        except Exception:
            pass
    ritmo = int(round(n_pal / n_min)) if n_min > 0.05 else 0
    pref = "¡Meta cumplida! " if auto else "Sprint: "
    if meta_pal > 0 and n_pal >= meta_pal:
        return "%s+%d/%d pal. (%.1f min · %d ppm)" % (pref, n_pal, meta_pal, n_min, ritmo)
    if meta_min > 0 and n_min >= meta_min:
        return "%s+%d pal. en %.1f min (%d ppm)" % (pref, n_pal, n_min, ritmo)
    return "Sprint: %+d pal. en %.1f min (%d ppm)" % (n_pal, n_min, ritmo)


def cancelar_sprint_completo():
    if not monitor_sprint_activo():
        return "No hay sprint activo."
    detener_monitor_sprint()
    return "Sprint cancelado."


def _leer_meta_diaria(carpeta_datos):
    ruta = os.path.join(carpeta_datos, "meta-diaria.json")
    if os.path.exists(ruta):
        try:
            return max(50, int(json.load(open(ruta, encoding="utf-8")).get("meta_palabras_dia", 1000)))
        except Exception:
            pass
    return 1000


def fijar_meta_diaria(carpeta_datos, meta_palabras):
    os.makedirs(carpeta_datos, exist_ok=True)
    meta = max(50, int(meta_palabras))
    with open(os.path.join(carpeta_datos, "meta-diaria.json"), "w", encoding="utf-8") as f:
        json.dump({"meta_palabras_dia": meta}, f, indent=2)
    return meta


def resumen_estadisticas_sprints(carpeta_datos):
    """Lee registro-sprints.csv y calcula progreso diario vs. meta, racha de días, últimos 7 días y top documentos."""
    ruta_csv = os.path.join(carpeta_datos, "registro-sprints.csv")
    meta = _leer_meta_diaria(carpeta_datos)
    if not os.path.exists(ruta_csv):
        return (
            "Todavía no hay sprints registrados en datos\\registro-sprints.csv.\n"
            "Meta diaria actual: %d palabras.\n"
            "Inicia tu primer sprint con Ctrl+Alt+Shift+S." % meta
        )

    por_dia = collections.Counter()
    min_por_dia = collections.Counter()
    por_doc = collections.Counter()
    total_sprints = 0
    total_pal = 0
    total_min = 0.0

    with open(ruta_csv, encoding="utf-8-sig", newline="") as f:
        for fila in csv.DictReader(f, delimiter=";"):
            try:
                fecha = (fila.get("fecha") or "").strip()
                pal = int(float(fila.get("palabras") or 0))
                mins = float((fila.get("minutos") or "0").replace(",", "."))
                doc_n = (fila.get("documento") or "Sin título").strip()
            except Exception:
                continue
            if not fecha:
                continue
            total_sprints += 1
            pal_pos = max(0, pal)
            total_pal += pal_pos
            total_min += max(0.0, mins)
            por_dia[fecha] += pal_pos
            min_por_dia[fecha] += max(0.0, mins)
            por_doc[doc_n] += pal_pos

    hoy = datetime.date.today()
    hoy_s = hoy.strftime("%Y-%m-%d")
    pal_hoy = por_dia.get(hoy_s, 0)
    pct_hoy = int(round(pal_hoy * 100.0 / max(1, meta)))

    # Racha de días consecutivos con escritura (>0 palabras), contando desde hoy o desde ayer si hoy aún va en 0
    racha = 0
    cursor_d = hoy if por_dia.get(hoy_s, 0) > 0 else (hoy - datetime.timedelta(days=1))
    while por_dia.get(cursor_d.strftime("%Y-%m-%d"), 0) > 0:
        racha += 1
        cursor_d -= datetime.timedelta(days=1)

    pal_7d = sum(por_dia.get((hoy - datetime.timedelta(days=k)).strftime("%Y-%m-%d"), 0) for k in range(7))
    ppm_global = int(round(total_pal / total_min)) if total_min >= 0.5 else 0

    lineas = [
        "PROGRESO DE ESCRITURA",
        "• Hoy (%s): %d / %d palabras (%d %%)" % (hoy_s, pal_hoy, meta, pct_hoy),
        "• Racha activa: %d día(s) seguido(s)" % racha,
        "• Últimos 7 días: %d palabras" % pal_7d,
        "• Acumulado histórico: %d palabras en %d sprint(s) (%.1f h · media %d pal/min)"
        % (total_pal, total_sprints, total_min / 60.0, ppm_global),
    ]
    if por_doc:
        top = ", ".join("%s (%d)" % (d[:28], p) for d, p in por_doc.most_common(3))
        lineas += ["", "• Obras con más palabras en sprints: " + top]
    return "\n".join(lineas)


def generar_panel_calc_sprints(carpeta_datos, abrir_ventana=False):
    """S3: crea o actualiza `datos\\Estadísticas de escritura.ods` con resumen diario, por documento y gráfico."""
    os.makedirs(carpeta_datos, exist_ok=True)
    ruta_csv = os.path.join(carpeta_datos, "registro-sprints.csv")
    ruta_ods = os.path.join(carpeta_datos, "Estadísticas de escritura.ods")
    meta = _leer_meta_diaria(carpeta_datos)

    filas_raw = []
    por_dia = collections.defaultdict(lambda: [0, 0.0, 0])  # fecha -> [sprints, minutos, palabras]
    if os.path.exists(ruta_csv):
        with open(ruta_csv, encoding="utf-8-sig", newline="") as f:
            for fila in csv.DictReader(f, delimiter=";"):
                try:
                    fe = (fila.get("fecha") or "").strip()
                    hi = (fila.get("hora_inicio") or "").strip()
                    mi = float((fila.get("minutos") or "0").replace(",", "."))
                    pa = int(float(fila.get("palabras") or 0))
                    pm = int(float(fila.get("palabras_por_minuto") or 0))
                    dc = (fila.get("documento") or "").strip()
                except Exception:
                    continue
                if fe:
                    filas_raw.append((fe, hi, mi, pa, pm, dc))
                    por_dia[fe][0] += 1
                    por_dia[fe][1] = round(por_dia[fe][1] + max(0.0, mi), 1)
                    por_dia[fe][2] += max(0, pa)

    desk = _servicio("com.sun.star.frame.Desktop")
    calc = desk.loadComponentFromURL("private:factory/scalc", "_blank", 0, (_pv("Hidden", True),))
    try:
        hojas = calc.getSheets()
        h_res = hojas.getByIndex(0)
        h_res.setName("Resumen diario")
        if hojas.getCount() < 2:
            hojas.insertNewByName("Historial de sprints", 1)
        h_hist = hojas.getByIndex(1)

        # Encabezados de Resumen diario
        enc_d = ("Fecha", "Sprints", "Minutos", "Palabras", "Meta diaria", "% Meta")
        for col, tit in enumerate(enc_d):
            cel = h_res.getCellByPosition(col, 0)
            cel.setString(tit)
            cel.CharWeight = 150.0

        fechas_ord = sorted(por_dia.keys()) or [datetime.date.today().strftime("%Y-%m-%d")]
        for idx, fe in enumerate(fechas_ord, start=1):
            sp_n, mi_n, pa_n = por_dia[fe] if fe in por_dia else [0, 0.0, 0]
            h_res.getCellByPosition(0, idx).setString(fe)
            h_res.getCellByPosition(1, idx).setValue(sp_n)
            h_res.getCellByPosition(2, idx).setValue(mi_n)
            h_res.getCellByPosition(3, idx).setValue(pa_n)
            h_res.getCellByPosition(4, idx).setValue(meta)
            h_res.getCellByPosition(5, idx).setFormula("=IF(E%d>0;ROUND(D%d*100/E%d;1);0)" % (idx + 1, idx + 1, idx + 1))

        # Gráfico de barras: Palabras por día (columnas A y D, o rango A1:E<n>)
        try:
            from com.sun.star.awt import Rectangle
            rect = Rectangle()
            rect.X, rect.Y, rect.Width, rect.Height = 12500, 500, 14000, 8500
            rango_graf = h_res.getCellRangeByPosition(0, 0, 3, len(fechas_ord)).getRangeAddress()
            charts = h_res.getCharts()
            if charts.hasByName("PalabrasPorDia"):
                charts.removeByName("PalabrasPorDia")
            charts.addNewByName("PalabrasPorDia", rect, (rango_graf,), True, True)
        except Exception:
            pass

        # Historial completo en hoja 2
        enc_h = ("Fecha", "Hora inicio", "Minutos", "Palabras", "Palabras/min", "Documento")
        for col, tit in enumerate(enc_h):
            cel = h_hist.getCellByPosition(col, 0)
            cel.setString(tit)
            cel.CharWeight = 150.0
        for idx, (fe, hi, mi, pa, pm, dc) in enumerate(filas_raw, start=1):
            h_hist.getCellByPosition(0, idx).setString(fe)
            h_hist.getCellByPosition(1, idx).setString(hi)
            h_hist.getCellByPosition(2, idx).setValue(mi)
            h_hist.getCellByPosition(3, idx).setValue(pa)
            h_hist.getCellByPosition(4, idx).setValue(pm)
            h_hist.getCellByPosition(5, idx).setString(dc)

        calc.storeToURL(
            uno.systemPathToFileUrl(os.path.abspath(ruta_ods)),
            (_pv("FilterName", "calc8"), _pv("Overwrite", True)),
        )
    finally:
        calc.close(True)

    if abrir_ventana:
        desk.loadComponentFromURL(uno.systemPathToFileUrl(os.path.abspath(ruta_ods)), "_blank", 0, ())
    return ruta_ods


# ==============================================================================
# 6. Limpieza completa de colores del tema (estilos + formato directo), EPUB (S4) y Tema Claro/Oscuro
# ==============================================================================
# Paleta Dark Castle legacy (enteros 0xRRGGBB): verde H1, rojo H2-6, celeste énfasis, naranja enlaces, amarillo texto, gris nota
COLORES_DARK_CASTLE = {0xBAE67E, 0xFF000F, 0x4DBCED, 0xFF8040, 0xFFD580, 0x9C9C9C}
COLORES_LEGACY = COLORES_DARK_CASTLE
MAPA_LEGACY_OSCURO_A_CLARO = {
    0xBAE67E: 0x2D6A1E,   # verde lima -> verde bosque oscuro (contraste > 6,5:1 sobre blanco)
    0xFF000F: 0xA8000A,   # rojo vivo  -> carmesí editorial oscuro (contraste > 7,5:1 sobre blanco)
    0x4DBCED: 0x0B5E8A,   # celeste    -> azul petróleo oscuro (contraste > 6,8:1 sobre blanco)
    0xFF8040: 0xAD4800,   # naranja    -> ámbar cobrizo oscuro (contraste > 5,6:1 sobre blanco)
    0xFFD580: 0x7A4D00,   # amarillo pálido (texto Dark Castle) -> ámbar oscuro legible sobre blanco
    0x9C9C9C: 0x595959,   # gris claro -> gris pizarra (contraste > 7,0:1 sobre blanco)
}

# F3.2 AQUARIUS: la fuente es la copia instalada de aquarius_theme.json junto a este motor
# ($(user)/Scripts/python/aquarius_theme.json, la instala instalar_escritura.py desde F3.1).
# Si el JSON no se puede leer, se usan los valores por defecto siguientes, que son exactamente
# la paleta A del JSON (template_styles + FontColor/Links + light_equivalents): ningun otro tema.
_DEFECTO_AQ_TEMPLATE_STYLES = {
    "Heading1": "#7DD3C7", "Title": "#7DD3C7", "Heading2_6": "#8FB8D8",
    "StrongEmphasis": "#79C7E3", "Emphasis": "#79C7E3",
    "InternetLink": "#8FD8B4", "VisitedInternetLink": "#8FD8B4",
    "NotaDeEscena": "#A8BEC4", "body": "Automatic",
}
_DEFECTO_AQ_PALETTE = {"FontColor": "#D8E6E8", "Links": "#8FD8B4"}
_DEFECTO_AQ_LIGHT = {
    "Heading1": "#0F766E", "Heading2_6": "#35618E", "Emphasis": "#0E6E8C",
    "Links": "#137547", "FontColor": "#2E4A54", "NotaDeEscena": "#4A5F68",
}


def _hex_a_int(valor):
    try:
        return int(str(valor).strip().lstrip("#"), 16)
    except Exception:
        return None


def _tema_aquarius(ruta=None):
    """Paleta AQUARIUS del JSON junto al motor. DEUDA C-JSON: el fallback fusiona POR CLAVE
    (como el overlay): cada clave presente en el JSON manda y cada clave ausente toma su
    default documentado de la paleta A — antes el fallback era por seccion entera y una
    sola clave ausente tiraba la seccion completa a defaults."""
    defecto = (_DEFECTO_AQ_TEMPLATE_STYLES, _DEFECTO_AQ_PALETTE, _DEFECTO_AQ_LIGHT)
    try:
        if ruta is None:
            ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "aquarius_theme.json")
        with open(ruta, encoding="utf-8") as f:
            datos = json.load(f)

        def _fusion(seccion, por_defecto):
            valor = datos.get(seccion)
            if not isinstance(valor, dict):
                return dict(por_defecto)
            fusion = dict(por_defecto)
            fusion.update(valor)
            return fusion

        return (_fusion("template_styles", _DEFECTO_AQ_TEMPLATE_STYLES),
                _fusion("palette", _DEFECTO_AQ_PALETTE),
                _fusion("light_equivalents", _DEFECTO_AQ_LIGHT))
    except Exception:
        return tuple(dict(d) for d in defecto)


_AQ_TEMPLATE_STYLES, _AQ_PALETTE, _AQ_LIGHT = _tema_aquarius()
COLORES_AQUARIUS = {n for n in (_hex_a_int(v) for v in _AQ_TEMPLATE_STYLES.values()) if n is not None}
COLORES_AQUARIUS |= {n for n in (_hex_a_int(_AQ_PALETTE.get("FontColor")),
                                 _hex_a_int(_AQ_PALETTE.get("Links"))) if n is not None}
# Mapa oscuro->claro AQUARIUS por clave semantica del JSON (Title duplica Heading1 y
# StrongEmphasis duplica Emphasis, asi que no aportan entradas nuevas al conjunto).
MAPA_AQUARIUS_OSCURO_A_CLARO = {}
for _clave_oscura, _clave_clara in (("Heading1", "Heading1"), ("Heading2_6", "Heading2_6"),
                                    ("Emphasis", "Emphasis"), ("InternetLink", "Links"),
                                    ("FontColor", "FontColor"), ("NotaDeEscena", "NotaDeEscena")):
    _osc = _hex_a_int(_AQ_TEMPLATE_STYLES.get(_clave_oscura) if _clave_oscura != "FontColor"
                      else _AQ_PALETTE.get(_clave_oscura))
    _cla = _hex_a_int(_AQ_LIGHT.get(_clave_clara))
    if _osc is not None and _cla is not None:
        MAPA_AQUARIUS_OSCURO_A_CLARO[_osc] = _cla
del _clave_oscura, _clave_clara, _osc, _cla

# Colisiones (verificado en F3.2 contra el JSON): NO hay solape entre temas —los 6 oscuros
# legacy y los 6 AQUARIUS son distintos, y tambien lo son sus 12 equivalentes claros—, asi que
# el mapa combinado es reversible sin desambiguacion y adaptar_estilos_abiertos_a_tema(oscuro)
# conserva su interfaz de un solo booleano. Si un JSON futuro introdujera un solape, manda
# AQUARIUS (se fusiona despues) en ambos sentidos: determinista, nunca mezcla de temas.
MAPA_OSCURO_A_CLARO = dict(MAPA_LEGACY_OSCURO_A_CLARO)
MAPA_OSCURO_A_CLARO.update(MAPA_AQUARIUS_OSCURO_A_CLARO)
MAPA_CLARO_A_OSCURO = {v: k for k, v in MAPA_OSCURO_A_CLARO.items()}


def limpiar_colores_tema_doc(doc):
    """Pone en Automático (-1) los colores de AQUARIUS y de Dark Castle legacy (y TODOS sus equivalentes
    claros, de ambos temas) tanto en estilos como en formato directo de párrafos y tramos de texto, para
    que PDF/EPUB salgan limpios sobre fondo blanco. Un color directo ajeno a ambos temas no se toca."""
    objetivo = COLORES_LEGACY | COLORES_AQUARIUS | set(MAPA_OSCURO_A_CLARO.values())
    cambios = 0
    for fam_n in ("ParagraphStyles", "CharacterStyles"):
        try:
            fam = doc.StyleFamilies.getByName(fam_n)
            for nom in fam.getElementNames():
                try:
                    est = fam.getByName(nom)
                    if est.CharColor in objetivo:
                        est.CharColor = -1
                        cambios += 1
                except Exception:
                    pass
        except Exception:
            pass

    # Limpiar también cualquier color directo de la paleta aplicado sobre párrafos o porciones: en el cuerpo y
    # también en tablas, encabezados/pies y notas (antes solo el cuerpo: una tabla de la tesis salía en ámbar).
    def _limpiar_texto(texto):
        nonlocal cambios
        try:
            enum = texto.createEnumeration()
        except Exception:
            return
        while enum.hasMoreElements():
            p = enum.nextElement()
            try:
                sub = p.createEnumeration()  # párrafo (las tablas de la enumeración no lo tienen)
            except Exception:
                continue
            try:
                if p.CharColor in objetivo:
                    p.setPropertyToDefault("CharColor")
                    cambios += 1
            except Exception:
                pass
            while sub.hasMoreElements():
                tramo = sub.nextElement()
                try:
                    if tramo.CharColor in objetivo:
                        tramo.setPropertyToDefault("CharColor")
                        cambios += 1
                except Exception:
                    pass

    for texto in _textos_del_documento(doc):
        try:
            _limpiar_texto(texto)
        except Exception:
            pass  # una enumeración invalidada (tabla/marco) no debe dejar sin limpiar el resto
    return cambios


def _textos_del_documento(doc):
    """Cuerpo, celdas de todas las tablas, encabezados/pies de cada estilo de página y notas al pie/finales."""
    textos = [doc.Text]
    try:
        tablas = doc.getTextTables()
        for nombre in tablas.getElementNames():
            tabla = tablas.getByName(nombre)
            for celda in tabla.getCellNames():
                try:
                    textos.append(tabla.getCellByName(celda))
                except Exception:
                    pass
    except Exception:
        pass
    try:
        paginas = doc.StyleFamilies.getByName("PageStyles")
        for nombre in paginas.getElementNames():
            estilo = paginas.getByName(nombre)
            for prop in ("HeaderText", "HeaderTextLeft", "HeaderTextFirst",
                         "FooterText", "FooterTextLeft", "FooterTextFirst"):
                try:
                    t = estilo.getPropertyValue(prop)
                    if t is not None:
                        textos.append(t)
                except Exception:
                    pass
    except Exception:
        pass
    for coleccion in ("getFootnotes", "getEndnotes"):
        try:
            notas = getattr(doc, coleccion)()
            for i in range(notas.getCount()):
                textos.append(notas.getByIndex(i))
        except Exception:
            pass
    return textos


def restablecer_tinta_automatica(doc):
    """Saneo de «tinta invisible»: devuelve CharColor/CharColorTheme/CharColorTintOrShade directos a
    Automático (setPropertyToDefault) en cuerpo, tablas y encabezados/pies, y el CharColor explícito
    de los estilos de párrafo a -1. CharBackColor solo si es directo y opaco (!= -1). Nunca toca
    cursivas, negritas, fuentes ni tamaños. Todo dentro de UN solo contexto de Deshacer.
    Devuelve el informe «Tinta saneada: X porciones, Y estilos»."""
    porcionadas = 0
    estilizados = 0

    def _tiene(obj, prop):
        try:
            return obj.getPropertySetInfo().hasPropertyByName(prop)
        except Exception:
            return False

    try:
        from com.sun.star.beans import PropertyState as _PS
        _DIRECTO = _PS.DIRECT_VALUE
    except Exception:
        _DIRECTO = None

    def _directo(obj, prop):
        try:
            st = obj.getPropertyState(prop)
        except Exception:
            return False
        if _DIRECTO is not None:
            try:
                return st == _DIRECTO
            except Exception:
                pass
        try:
            return int(st) == 1
        except Exception:
            return "DIRECT" in str(st)

    undo = None
    undo_abierto = False

    def _asegurar_undo():
        nonlocal undo, undo_abierto
        if undo_abierto:
            return
        try:
            undo = doc.getUndoManager()
        except Exception:
            try:
                undo = doc.UndoManager
            except Exception:
                undo = None
        if undo is not None:
            try:
                undo.enterUndoContext("Restablecer tinta automática")
                undo_abierto = True
            except Exception:
                undo = None

    def _limpiar(obj, solo_color=False):
        n = 0
        for prop in ("CharColor", "CharColorTheme", "CharColorTintOrShade"):
            if _tiene(obj, prop) and _directo(obj, prop):
                try:
                    _asegurar_undo()
                    obj.setPropertyToDefault(prop)
                    n += 1
                except Exception:
                    pass
        if not solo_color and _tiene(obj, "CharBackColor") and _directo(obj, "CharBackColor"):
            try:
                if obj.CharBackColor != -1:
                    _asegurar_undo()
                    obj.setPropertyToDefault("CharBackColor")
                    n += 1
            except Exception:
                pass
        return n

    def _recorrer(texto):
        nonlocal porcionadas
        try:
            enum = texto.createEnumeration()
        except Exception:
            return
        while enum.hasMoreElements():
            p = enum.nextElement()
            # OJO: in-process supportsService("...Paragraph") da False para estos elementos
            # (verificado): la puerta es tener createEnumeration de porciones. Las tablas
            # salen en la enumeracion pero sus "tramos" no son TextPortion "Text".
            try:
                sub = p.createEnumeration()
            except Exception:
                continue
            if _limpiar(p) > 0:
                porcionadas += 1
            while sub.hasMoreElements():
                tramo = sub.nextElement()
                try:
                    if tramo.TextPortionType != "Text":
                        continue
                except Exception:
                    continue
                if _limpiar(tramo) > 0:
                    porcionadas += 1

    try:
        # Estilos de párrafo SOLO si su CharColor explícito es tinta invisible (negro casi puro,
        # p. ej. 0 traido de fuera): de vuelta a Automático. Los colores del tema (ambar, verdes
        # de titulo) NO se tocan. Ojo: los cambios de estilo no entran en la pila de Deshacer.
        fam = doc.StyleFamilies.getByName("ParagraphStyles")
        for nom in fam.getElementNames():
            try:
                est = fam.getByName(nom)
                if not (_tiene(est, "CharColor") and _directo(est, "CharColor")):
                    continue
                valor = est.CharColor
                oscuro = valor == 0 or (0 <= valor <= 0xFFFFFF and (valor >> 16 & 255) <= 32
                                        and (valor >> 8 & 255) <= 32 and (valor & 255) <= 32)
                if not oscuro:
                    continue
                tocado = 0
                for prop in ("CharColor", "CharColorTheme", "CharColorTintOrShade"):
                    if _tiene(est, prop) and _directo(est, prop):
                        est.setPropertyToDefault(prop)
                        tocado += 1
                if tocado:
                    estilizados += 1
            except Exception:
                pass
        _recorrer(doc.Text)
        try:
            tenum = doc.getTextTables().createEnumeration()
            while tenum.hasMoreElements():
                tabla = tenum.nextElement()
                try:
                    cenum = tabla.createEnumeration()
                    while cenum.hasMoreElements():
                        _recorrer(cenum.nextElement().Text)
                except Exception:
                    pass
        except Exception:
            pass
        try:
            pfam = doc.StyleFamilies.getByName("PageStyles")
            for pnom in pfam.getElementNames():
                try:
                    ep = pfam.getByName(pnom)
                    if ep.IsHeaderOn:
                        _recorrer(ep.HeaderText)
                    if ep.IsFooterOn:
                        _recorrer(ep.FooterText)
                except Exception:
                    pass
        except Exception:
            pass
    finally:
        if undo_abierto and undo is not None:
            try:
                undo.leaveUndoContext()
            except Exception:
                pass
    return "Tinta saneada: %d porciones, %d estilos" % (porcionadas, estilizados)


def verificar_ui_texto(ruta_salida=""):
    """Diagnóstico SOLO LECTURA de la UI AQUARIUS (para el menú Escritura).
    Devuelve el resumen; el detalle completo va a ruta_salida si se pide.
    La reparación jamás se hace desde aquí (Writer abierto): es reparar-ui con LO cerrado."""
    try:
        import ui_guard
        user = _servicio("com.sun.star.util.PathSubstitution").substituteVariables("$(user)", True)
        filas, derivas = ui_guard.verificar(user)
        cuerpo = "\n".join(filas)
        if ruta_salida:
            try:
                with open(ruta_salida, "w", encoding="utf-8", newline="\n") as f:
                    f.write("Perfil: %s\n%s\nDerivas: %d\n" % (user, cuerpo, derivas))
            except Exception:
                pass
        if derivas == 0:
            return "UI AQUARIUS: SIN DERIVAS (0). Todo coincide con el manifiesto."
        resumen = "\n".join(f for f in filas if f.startswith("DRIFT"))[:700]
        return "UI AQUARIUS: %d deriva(s) detectada(s):\n%s" % (derivas, resumen)
    except Exception as e:
        return "Error al verificar la UI: %r" % (e,)


def _adaptar_estilos_de_un_doc(doc, mapa):
    """Adapta colores de estilo de un único TextDocument conservando el estado isModified()."""
    if doc is None:
        return False
    try:
        if not doc.supportsService("com.sun.star.text.TextDocument"):
            return False
        estaba_mod = doc.isModified()
        cambio_doc = False
        for fam_n in ("ParagraphStyles", "CharacterStyles"):
            fam = doc.StyleFamilies.getByName(fam_n)
            for nom in fam.getElementNames():
                try:
                    est = fam.getByName(nom)
                    if est.CharColor in mapa:
                        est.CharColor = mapa[est.CharColor]
                        cambio_doc = True
                except Exception:
                    pass
        if cambio_doc and not estaba_mod:
            doc.setModified(False)
        return cambio_doc
    except Exception:
        return False


def adaptar_estilos_abiertos_a_tema(oscuro):
    """Al alternar entre tema claro y oscuro (AQUARIUS, o Dark Castle legacy en documentos viejos), adapta los
    colores de estilos de los documentos Writer abiertos para que Título 1 y Énfasis se lean siempre con contraste
    alto, conservando el estado 'modificado' si estaba limpio. El mapa combinado es reversible en ambos temas
    (sin colisiones entre ellos, ver MAPA_OSCURO_A_CLARO), por eso basta el booleano `oscuro` de Basic."""
    mapa = MAPA_CLARO_A_OSCURO if oscuro else MAPA_OSCURO_A_CLARO
    adaptados = 0
    try:
        desk = _servicio("com.sun.star.frame.Desktop")
        enum = desk.getComponents().createEnumeration()
        while enum.hasMoreElements():
            if _adaptar_estilos_de_un_doc(enum.nextElement(), mapa):
                adaptados += 1
    except Exception:
        pass
    return adaptados


def _es_tema_hoja_clara(user_dir):
    if not user_dir:
        return False
    try:
        ug = _importar_modulo_local("ui_guard")
        et = _importar_modulo_local("estudio_temas")
        if ug is None or et is None:
            return False
        ws = ug.cargar_estado_workspace(user_dir)
        tema = et.resolver_tema(ws.get("theme", "word_gris_oscuro"))
        hx = ((tema.get("palette") or {}).get("DocColor") or "").strip().lstrip("#")
        if len(hx) != 6:
            return False
        r, g, b = int(hx[0:2], 16) / 255.0, int(hx[2:4], 16) / 255.0, int(hx[4:6], 16) / 255.0
        return (0.2126 * r + 0.7152 * g + 0.0722 * b) > 0.5
    except Exception:
        return False


def exportar_epub_limpio(doc, ruta_epub):
    """S4: exporta una copia limpia de `doc` (sin colores de fondo oscuro) a EPUB 3 para Lunaria / Calibre."""
    fd, tmp_odt = tempfile.mkstemp(prefix="lo-epub-", suffix=".odt")
    os.close(fd)
    copia = None
    try:
        ruta_sis = uno.fileUrlToSystemPath(ruta_epub) if ruta_epub.startswith("file:") else os.path.abspath(ruta_epub)
        os.makedirs(os.path.dirname(ruta_sis), exist_ok=True)
        doc.storeToURL(uno.systemPathToFileUrl(tmp_odt), (_pv("FilterName", "writer8"), _pv("Overwrite", True)))
        desk = _servicio("com.sun.star.frame.Desktop")
        copia = desk.loadComponentFromURL(uno.systemPathToFileUrl(tmp_odt), "_blank", 0, (_pv("Hidden", True),))
        limpiar_colores_tema_doc(copia)
        # A temporal y renombrar: un fallo a mitad no deja un EPUB truncado en el destino
        fd_ep, tmp_epub = tempfile.mkstemp(prefix=".lo-epub-out-", suffix=".epub", dir=os.path.dirname(ruta_sis))
        os.close(fd_ep)
        try:
            copia.storeToURL(
                uno.systemPathToFileUrl(tmp_epub),
                (_pv("FilterName", "EPUB"), _pv("Overwrite", True)),
            )
            os.replace(tmp_epub, ruta_sis)
        finally:
            if os.path.exists(tmp_epub):
                os.remove(tmp_epub)
        return ""
    except Exception as e:
        return "Error al exportar EPUB: %s" % e
    finally:
        if copia is not None:
            try:
                copia.close(True)
            except Exception:
                pass
        try:
            os.remove(tmp_odt)
        except Exception:
            pass


# ==============================================================================
# 7. Revisor de Tesis UNFV sobre copia temporal (S5, respeta R10)
# ==============================================================================
RUTA_VERIFICADOR_TESIS = r"D:\deepseek harness\tesis\tools\verificar_tesis.py"


def revisar_tesis_unfv(doc):
    """S5: guarda una instantánea temporal .docx en TEMP (nunca modifica el archivo del usuario) y ejecuta
    verificar_tesis.py con el Python del sistema (que trae python-docx)."""
    if not os.path.exists(RUTA_VERIFICADOR_TESIS):
        return "No encontré el verificador en:\n" + RUTA_VERIFICADOR_TESIS

    fd, tmp_docx = tempfile.mkstemp(prefix="lo-tesis-gate-", suffix=".docx")
    os.close(fd)
    try:
        # Si el documento abierto ya es un .docx guardado sin cambios sin guardar, copiar el archivo original es aún
        # más fiel a los estilos de Word; si tiene cambios en memoria o es .odt, exportamos la copia a .docx:
        url = ""
        try:
            url = doc.getURL()
        except Exception:
            pass
        if url and url.lower().endswith(".docx") and not doc.isModified():
            import shutil
            shutil.copyfile(uno.fileUrlToSystemPath(url), tmp_docx)
        else:
            copia_odt = tmp_docx + ".odt"
            copia = None
            try:
                doc.storeToURL(uno.systemPathToFileUrl(copia_odt), (_pv("FilterName", "writer8"), _pv("Overwrite", True)))
                desk = _servicio("com.sun.star.frame.Desktop")
                copia = desk.loadComponentFromURL(uno.systemPathToFileUrl(copia_odt), "_blank", 0, (_pv("Hidden", True),))
                limpiar_colores_tema_doc(copia)
                copia.storeToURL(
                    uno.systemPathToFileUrl(tmp_docx),
                    (_pv("FilterName", "MS Word 2007 XML"), _pv("Overwrite", True)),
                )
            finally:
                if copia is not None:
                    try:
                        copia.close(True)
                    except Exception:
                        pass
                if os.path.exists(copia_odt):
                    try:
                        os.remove(copia_odt)
                    except Exception:
                        pass

        # Buscar un Python externo con python-docx instalado (evitando D:\LibreOffice\program\python.exe, que va primero en PATH dentro de soffice.bin)
        lo_prog = os.path.normcase(r"D:\LibreOffice\program")
        candidatos_py = [
            r"C:\Users\Joseph\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe",
        ]
        for carpeta_p in os.environ.get("PATH", "").split(os.pathsep):
            p_cand = os.path.join(carpeta_p.strip('"'), "python.exe")
            if carpeta_p and not os.path.normcase(os.path.abspath(carpeta_p)).startswith(lo_prog) and os.path.exists(p_cand):
                candidatos_py.append(p_cand)
        py_exe = next((p for p in candidatos_py if os.path.exists(p)), "python")
        env = dict(os.environ)
        # Limpiar PYTHONPATH/PYTHONHOME del Python interno de LibreOffice al lanzar el Python del sistema
        for k in ("PYTHONHOME", "PYTHONPATH", "UNO_PATH", "URE_BOOTSTRAP"):
            env.pop(k, None)
        env["PYTHONIOENCODING"] = "utf-8"

        proc = subprocess.run(
            [py_exe, RUTA_VERIFICADOR_TESIS, tmp_docx],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=45,
        )
        salida = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        lineas = [l for l in salida.splitlines() if l.strip()]
        fallos = [l for l in lineas if l.startswith("FALLO")]
        avisos = [l for l in lineas if l.startswith("AVISO")]
        oks = [l for l in lineas if l.startswith("OK")]

        res = [
            "GATE DE TESIS UNFV (%s)" % ("APROBADO: 0 FALLOS" if proc.returncode == 0 and not fallos else "%d FALLO(S)" % len(fallos)),
            "• Comprobaciones OK: %d  |  Fallos: %d  |  Avisos: %d" % (len(oks), len(fallos), len(avisos)),
        ]
        if fallos:
            res += ["", "FALLOS DUROS:"] + ["• " + f[6:].strip() for f in fallos[:8]]
        if avisos:
            res += ["", "AVISOS A REVISAR:"] + ["• " + a[6:].strip() for a in avisos[:6]]
        if not fallos and not avisos and not oks and salida:
            res += ["", salida[:600]]
        if proc.returncode != 0 and not fallos:
            # Fallo cerrado: un verificador que crashea sin emitir FALLO no es un aprobado
            res[0] = "ERROR DEL VERIFICADOR (rc=%d): no es un aprobado" % proc.returncode
            if lineas:
                res += ["", "Salida del verificador:", "\n".join(lineas[-6:])[:600]]
        return "\n".join(res)
    except subprocess.TimeoutExpired as e:
        parcial = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return "ERROR: verificar_tesis.py tardó más de 45 s y fue detenido.%s" % (
            ("\nSalida parcial:\n" + parcial[:600]) if parcial else "")
    except Exception as e:
        return "No pude ejecutar verificar_tesis.py: %s" % e
    finally:
        try:
            os.remove(tmp_docx)
        except Exception:
            pass


def _offset_en_texto(txt, pos_range):
    """Distancia en caracteres desde el inicio del documento hasta pos_range (incluye los
    saltos de párrafo como '\\n', igual que XText.getString()). None si no se puede medir."""
    try:
        cur = txt.createTextCursor()
        cur.gotoStart(False)
        cur.gotoRange(pos_range, True)
        return len(cur.getString())
    except Exception:
        return None


def _parrafo_en_posicion(doc, pos_range):
    """Párrafo (objeto XTextParagraph) que contiene pos_range, o None. Sin compareTextRanges
    (no expuesto en PyUNO en este build): se camina por offsets acumulados."""
    try:
        offset = _offset_en_texto(doc.Text, pos_range)
        if offset is None:
            return None
        acum = 0
        enum_p = doc.Text.createEnumeration()
        while enum_p.hasMoreElements():
            p = enum_p.nextElement()
            if not p.supportsService("com.sun.star.text.Paragraph"):
                continue
            if acum <= offset <= acum + len(p.getString()):
                return p
            acum += len(p.getString()) + 1
    except Exception:
        pass
    return None


def _texto_bajo_cursor(doc):
    """Texto del párrafo que contiene el cursor (para leer en voz alta); "" si no se puede determinar."""
    try:
        ctrl = doc.getCurrentController()
        if ctrl is None:
            return ""
        vc = ctrl.getViewCursor()
        try:
            cur = vc.getText().createTextCursorByRange(vc.getStart())
            cur.gotoStartOfParagraph(False)
            cur.gotoEndOfParagraph(True)
            return cur.getString()
        except Exception:
            p = _parrafo_en_posicion(doc, vc.getStart())
            return p.getString() if p is not None else ""
    except Exception:
        pass
    return ""


def leer_en_voz(doc, simular=False, texto_override=None):
    """Lee en voz alta la selección (o el párrafo del cursor) con la voz en español de Windows (SAPI, local, sin red).
    simular=True no reproduce audio: devuelve la descripción de lo que se lanzaría (para pruebas)."""
    texto = (texto_override or "").strip()
    if not texto:
        _rango_v, texto = _obtener_seleccion(doc)
        texto = texto.strip()
    if not texto:
        texto = _texto_bajo_cursor(doc).strip()
    if not texto:
        return "Error: no hay texto seleccionado ni párrafo bajo el cursor."
    truncado = len(texto) > 2000
    if truncado:
        texto = texto[:2000]
    fd_txt, ruta_txt = tempfile.mkstemp(prefix="lo-voz-", suffix=".txt")
    os.close(fd_txt)
    fd_ps1, ruta_ps1 = tempfile.mkstemp(prefix="lo-voz-", suffix=".ps1")
    os.close(fd_ps1)
    try:
        with open(ruta_txt, "w", encoding="utf-8") as f:
            f.write(texto)
        with open(ruta_ps1, "w", encoding="utf-8") as f:
            f.write("Add-Type -AssemblyName System.Speech\n")
            f.write("$s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n")
            f.write("try { $v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'es*' } | Select-Object -First 1; if ($v) { $s.SelectVoice($v.VoiceInfo.Name) } } catch {}\n")
            f.write("$s.Rate = -1\n")
            f.write("$s.Speak((Get-Content -Raw -Encoding UTF8 '" + ruta_txt.replace("'", "''") + "'))\n")
        if simular:
            return "SIMULADO: lectura de %d caracteres con voz es-*%s" % (
                len(texto), " (truncado a 2000)" if truncado else "")
        proc = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ruta_ps1],
                              capture_output=True, text=True, timeout=600)
        if proc.returncode != 0:
            return "Error al leer en voz alta (rc=%d): %s" % (proc.returncode, (proc.stderr or "")[:200])
        return "OK: leídos %d caracteres en voz alta." % len(texto)
    except Exception as e:
        return "Error al leer en voz alta: %s" % e
    finally:
        for r in (ruta_txt, ruta_ps1):
            try:
                os.remove(r)
            except Exception:
                pass


def _estilo_pagina_actual(doc):
    try:
        enum_p = doc.Text.createEnumeration()
        while enum_p.hasMoreElements():
            p = enum_p.nextElement()
            if p.supportsService("com.sun.star.text.Paragraph"):
                n = p.PageDescName
                if n:
                    return n
    except Exception:
        pass
    return "Standard"


def alternar_columna_centrada(doc):
    """Alterna el estilo de página 'Escritura centrada' (ancho útil 15 cm) con el original del documento.
    Devuelve 'activada', 'desactivada' o 'Error: ...'. No modifica el texto."""
    try:
        fam = doc.StyleFamilies.getByName("PageStyles")
        original_guardado = _prop_usuario_leer(doc, "ColumnaEstiloOriginal", "")
        if original_guardado and fam.hasByName("Escritura centrada") \
                and _estilo_pagina_actual(doc) == "Escritura centrada":
            enum_p = doc.Text.createEnumeration()
            while enum_p.hasMoreElements():
                p = enum_p.nextElement()
                if p.supportsService("com.sun.star.text.Paragraph"):
                    p.PageDescName = original_guardado
                    break
            _prop_usuario_fijar(doc, "ColumnaEstiloOriginal", "")
            return "desactivada"
        original = _estilo_pagina_actual(doc)
        if not fam.hasByName("Escritura centrada"):
            nueva = doc.createInstance("com.sun.star.style.PageStyle")
            fam.insertByName("Escritura centrada", nueva)
            if fam.hasByName(original):
                base = fam.getByName(original)
                for prop in base.getPropertySetInfo().getProperties():
                    try:
                        nueva.setPropertyValue(prop.Name, base.getPropertyValue(prop.Name))
                    except Exception:
                        pass
        est = fam.getByName("Escritura centrada")
        margen = max(0, (est.Width - 15000) // 2)
        est.LeftMargin = margen
        est.RightMargin = margen
        enum_p = doc.Text.createEnumeration()
        while enum_p.hasMoreElements():
            p = enum_p.nextElement()
            if p.supportsService("com.sun.star.text.Paragraph"):
                p.PageDescName = "Escritura centrada"
                break
        _prop_usuario_fijar(doc, "ColumnaEstiloOriginal", original)
        return "activada"
    except Exception as e:
        return "Error: %s" % e


def cortar_a_descartes(doc, carpeta, fecha_txt=None):
    """Corta la selección actual y la añade a <carpeta>/descartes.md con fecha/hora y el título
    de capítulo vigente. La eliminación va en un paso de Deshacer propio. No toca nada si no hay selección."""
    try:
        rango, texto = _obtener_seleccion(doc)
        if rango is None or not texto.strip():
            return "Error: no hay selección activa para guardar."
        cap = "Sin capítulo"
        try:
            offset = _offset_en_texto(doc.Text, rango.getStart())
            if offset is not None:
                acum = 0
                enum_p = doc.Text.createEnumeration()
                while enum_p.hasMoreElements():
                    p = enum_p.nextElement()
                    if not p.supportsService("com.sun.star.text.Paragraph"):
                        continue
                    if acum > offset:
                        break
                    try:
                        if p.ParaStyleName.startswith("Heading"):
                            cap = p.getString().strip() or cap
                    except Exception:
                        pass
                    acum += len(p.getString()) + 1
        except Exception:
            pass
        os.makedirs(carpeta, exist_ok=True)
        ruta = os.path.join(carpeta, "descartes.md")
        fecha = fecha_txt or time.strftime("%Y-%m-%d %H:%M:%S")
        separador = "" if not os.path.exists(ruta) else "\n"
        with open(ruta, "a", encoding="utf-8") as f:
            f.write("%s## %s — %s\n\n%s\n" % (separador, fecha, cap, texto.strip()))
        um = None
        try:
            um = doc.getUndoManager()
            um.enterUndoContext("Cortar a descartes")
        except Exception:
            um = None
        try:
            rango.setString("")
        finally:
            if um is not None:
                try:
                    um.leaveUndoContext()
                except Exception:
                    pass
        return "OK: guardadas %d palabras en descartes.md (capítulo: %s). Ctrl+Z las devuelve." % (
            len(_RE_PALABRA.findall(texto)), cap)
    except Exception as e:
        return "Error al guardar el descarte: %s" % e


def registrar_cierre_sprint(doc, carpeta, minutos, palabras_netas):
    """Registra el cierre de un sprint en <carpeta>/sprints.jsonl y guarda copia fechada del
    documento en <carpeta>/backups/. Devuelve 'OK' o 'Error: ...'."""
    try:
        carpeta_bk = os.path.join(carpeta, "backups")
        os.makedirs(carpeta_bk, exist_ok=True)
        sello = time.strftime("%Y%m%d-%H%M%S")
        respaldo = None
        try:
            url = doc.getURL()
            if url:
                ruta_doc = uno.fileUrlToSystemPath(url)
                nombre, ext = os.path.splitext(os.path.basename(ruta_doc))
                ext = ext.lower()
            else:
                # Documento aún sin guardar: copia en .odt con el título saneado (storeToURL no fija URL)
                nombre = re.sub(r'[\\/:*?"<>|]', "-", doc.Title or "documento")
                ext = ".odt"
            filtro = "MS Word 2007 XML" if ext == ".docx" else "writer8"
            if ext not in (".docx", ".odt"):
                ext = ".odt"
            destino = os.path.join(carpeta_bk, "%s-%s%s" % (nombre, sello, ext))
            doc.storeToURL(uno.systemPathToFileUrl(destino),
                           (_pv("FilterName", filtro), _pv("Overwrite", True)))
            respaldo = os.path.basename(destino)
        except Exception:
            respaldo = None
        reg = {"fecha": time.strftime("%Y-%m-%dT%H:%M:%S"), "minutos": round(float(minutos), 2),
               "palabras_netas": int(palabras_netas), "archivo": doc.Title, "respaldo": respaldo}
        with open(os.path.join(carpeta, "sprints.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(reg, ensure_ascii=False) + "\n")
        return "OK"
    except Exception as e:
        return "Error al registrar el cierre del sprint: %s" % e


_CONTADOR_ESTADO = _singleton_proceso("contador_estado", lambda: {
    "listener": None, "doc": None, "ctrl": None, "pid": None, "proc": None,
    "palette_nonce": 0, "retarget_nonce": 0, "pal_inicio_sesion": None, "ts_inicio_sesion": 0.0,
    "datos_dir": "", "ultimo_doc": "", "puente": None,
    "oculto_manual": False, "gdocs_estado_override": None, "gdocs_poller": None,
    "gdocs_sync_en_curso": False, "gdocs_op_id_actual": None,
})
import threading as _threading_contador
_CONTADOR_LOCK = _singleton_proceso("contador_lock", _threading_contador.Lock)
_PROGRESO_HOY_LOCK = _singleton_proceso("progreso_hoy_lock", _threading_contador.Lock)
_CONTADOR_BASES = (unohelper.Base, XModifyListener, XSelectionChangeListener, XDocumentEventListener) if uno is not None else (object,)
_CALLBACK_BASES = (unohelper.Base, XCallback) if uno is not None else (object,)


def _dir_junto_motor():
    """Carpeta de los archivos que se instalan «junto al motor» ($(user)/Scripts/python).

    En proceso, `__file__` puede venir como URL file:///; y el motor real vive en la
    subcarpeta Scripts/python/pythonpath (con su .pyc), así que se sube un nivel.
    Fuera de LibreOffice (pruebas desde el repo) es la carpeta `mejoras`."""
    ruta = str(__file__ or "")
    if ruta.lower().startswith("file:"):
        try:
            ruta = uno.fileUrlToSystemPath(ruta)
        except Exception:
            ruta = ruta[5:].lstrip("/\\")
    carpeta = os.path.dirname(os.path.abspath(ruta))
    if os.path.basename(carpeta).lower() == "pythonpath":
        carpeta = os.path.dirname(carpeta)
    return carpeta


def _dir_scripts_python():
    def _norm(ruta):
        if ruta.lower().startswith("file:"):
            ruta = ruta[5:].lstrip("/\\")
        ruta = ruta.replace("/", "\\")
        return os.path.abspath(ruta)

    cands = []
    try:
        user = _servicio("com.sun.star.util.PathSubstitution").substituteVariables("$(user)", True)
        cands.append(os.path.join(_norm(user), "Scripts", "python"))
    except Exception:
        pass
    try:
        cands.append(_dir_junto_motor())
    except Exception:
        pass
    for c in cands:
        if c and os.path.isdir(c):
            return c
    return _dir_junto_motor()


def _importar_modulo_local(nombre):
    import importlib.util
    carpeta = _dir_scripts_python()
    for base in (carpeta, _dir_junto_motor()):
        ruta = os.path.join(base, nombre + ".py")
        if os.path.exists(ruta):
            spec = importlib.util.spec_from_file_location("aq_mod_" + nombre, ruta)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    return None


def _user_dir_actual():
    try:
        user = _servicio("com.sun.star.util.PathSubstitution").substituteVariables("$(user)", True)
        if user.lower().startswith("file:"):
            return uno.fileUrlToSystemPath(user)
        return os.path.abspath(user)
    except Exception:
        ug = _importar_modulo_local("ui_guard")
        return ug.resolver_perfil("real") if ug else ""


def _terminar_pildora(proc):
    """Termina el proceso de la pildora si sigue vivo. No toca UNO: es seguro llamarla
    desde disposing (el proceso es externo, un pythonw del sistema)."""
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except Exception:
                proc.kill()
    except Exception:
        pass


class _EscuchaContador(*_CONTADOR_BASES):
    """Escucha ediciones/selección y escribe las métricas del contador flotante en un JSON
    (throttle 400 ms). La píldora externa solo lee ese archivo: sin conexión UNO propia."""

    def __init__(self, doc, ruta_json, ruta_metrica):
        self.doc = doc
        self.ruta_json = ruta_json
        self.ruta_metrica = ruta_metrica
        self.ultimo = 0.0
        self.cache_sin = (None, None)
        self._cache_sin_ts = 0.0
        self._cerrado = False
        self._generacion = 0
        self._pendiente = False
        self._pal_inicio = None
        self._ultimo_pal = 0
        self._primera_emision = True
        self._ts_inicio = time.time()
        self._doc_titulo = "Sin título"
        self.ctrl = None
        try:
            self.ctrl = doc.getCurrentController()
        except Exception:
            pass
        try:
            self._doc_titulo = str(getattr(doc, "Title", "") or "Sin título")
        except Exception:
            pass

    def _evento_pertenece_al_doc_actual(self, ev):
        src = getattr(ev, "Source", None)
        if src is None or self.doc is None:
            return True
        try:
            if src == self.doc:
                return True
        except Exception:
            pass
        try:
            uid_src = str(getattr(src, "RuntimeUID", "") or "")
            uid_doc = str(getattr(self.doc, "RuntimeUID", "") or "")
            return bool(uid_src and uid_doc and uid_src == uid_doc)
        except Exception:
            return False

    def _capturar_total(self, doc=None):
        """Captura sincronamente el total del evento antes de diferir el resto de métricas."""
        doc = doc or self.doc
        if doc is None:
            return None
        try:
            total = max(0, int(doc.WordCount))
        except Exception:
            total = 0
        try:
            caracteres = int(doc.CharacterCount)
        except Exception:
            caracteres = -1
        if total == 0 and caracteres == 0:
            try:
                texto = doc.Text.getString()
                if texto:
                    total = len(_RE_PALABRA.findall(texto))
            except Exception:
                pass
        if self._pal_inicio is None:
            self._pal_inicio = total
        self._ultimo_pal = total
        return total

    def _persistir_progreso_hoy(self, total_pal, rebasar=False, generacion=None):
        """Actualiza el estado diario con el snapshot observado, sin consultar UNO."""
        if not self.ruta_json:
            return None
        datos_dir = os.path.dirname(os.path.abspath(self.ruta_json))
        ruta_estado = os.path.join(datos_dir, "progreso-hoy.json")
        ruta_hist = os.path.join(datos_dir, "sesiones-escritura.jsonl")
        try:
            hp = _importar_modulo_local("herramientas_prosa")
            if hp is None:
                return None
            with _PROGRESO_HOY_LOCK:
                if generacion is not None and generacion != self._generacion:
                    return None
                try:
                    with open(ruta_estado, encoding="utf-8") as fp:
                        estado = json.load(fp)
                    if not isinstance(estado, dict):
                        estado = None
                except Exception:
                    estado = None
                try:
                    palabras_hist = hp.resumen_sesiones_hoy(ruta_hist).get("palabras_hoy", 0)
                except Exception:
                    palabras_hist = 0
                estado, palabras = hp.actualizar_progreso_hoy(
                    estado, total_pal, rebasar=rebasar, palabras_hist=palabras_hist)
                if generacion is not None and generacion != self._generacion:
                    return None
                hp._atomico_escribir_json(ruta_estado, estado)
                return int(palabras)
        except Exception:
            return None

    def modified(self, ev):
        # Captura el dato barato ahora: el trailing-edge puede correr tras un cambio
        # de foco o después de disponer el documento.
        if self._cerrado or not self._evento_pertenece_al_doc_actual(ev):
            return
        self._capturar_total()
        self._quizas_emitir()

    def selectionChanged(self, ev):
        if self._cerrado:
            return
        self._capturar_total()
        self._quizas_emitir()

    def notifyEvent(self, ev):
        """Captura el total en OnPrepareUnload mientras UNO sigue vivo.

        No asumimos que el cierre vaya a confirmarse: si el usuario cancela el
        diálogo de guardado, solo se habrá rebaselined el mismo total y no se suma
        progreso dos veces. disposing permanece puramente local.
        """
        if self._cerrado:
            return
        try:
            nombre = str(getattr(ev, "EventName", "") or "")
        except Exception:
            nombre = ""
        if nombre != "OnPrepareUnload":
            return
        total = self._capturar_total()
        if total is not None:
            self._persistir_progreso_hoy(total, rebasar=False, generacion=self._generacion)

    def _finalizar_recursos(self):
        proc = None
        puente = None
        if _CONTADOR_ESTADO.get("listener") is self:
            proc = _CONTADOR_ESTADO.get("proc")
            puente = _CONTADOR_ESTADO.get("puente")
            _CONTADOR_ESTADO["listener"] = None
            _CONTADOR_ESTADO["doc"] = None
            _CONTADOR_ESTADO["ctrl"] = None
            _CONTADOR_ESTADO["pid"] = None
            _CONTADOR_ESTADO["proc"] = None
            _CONTADOR_ESTADO["puente"] = None
        if puente is not None:
            try:
                puente.detener()
            except Exception:
                pass
        _terminar_hijas_y_tts()
        _terminar_pildora(proc)
        # Telemetría local de sesión (puro Python, cero UNO)
        try:
            if self._pal_inicio is not None and self.ruta_json:
                netas = max(0, int(self._ultimo_pal) - int(self._pal_inicio))
                dur = time.time() - self._ts_inicio
                if netas > 0 or dur >= 60.0:
                    hp = _importar_modulo_local("herramientas_prosa")
                    if hp is not None:
                        datos_dir = os.path.dirname(os.path.abspath(self.ruta_json))
                        hp.registrar_sesion_escritura(
                            os.path.join(datos_dir, "sesiones-escritura.jsonl"),
                            self._doc_titulo,
                            netas,
                            dur,
                            tipo="sesion",
                        )
        except Exception:
            pass

    def disposing(self, ev):
        # El documento se esta disponiendo: NO llamar de vuelta a su UNO
        # (removeModifyListener/removeSelectionChangeListener reentran al puente).
        # Los eventos modified ya capturaron el último WordCount; persistir ese valor
        # puro antes de invalidar el trailing-edge, sin tocar el componente dispuesto.
        era_vigente = (_CONTADOR_ESTADO.get("listener") is self)
        self._generacion += 1
        self._pendiente = False
        self._persistir_progreso_hoy(self._ultimo_pal, rebasar=False, generacion=self._generacion)
        self._cerrado = True
        self.doc = None  # no retener el documento dispuesto
        self.ctrl = None
        self._finalizar_recursos()
        if era_vigente and uno is not None and not _CONTADOR_ESTADO.get("oculto_manual"):
            try:
                _t_rel = _threading_contador.Timer(
                    0.35, lambda: _despachar_en_principal(_reabrir_hud_si_queda_writer)
                )
                _t_rel.daemon = True
                _t_rel.start()
            except Exception:
                pass

    def cerrar(self):
        # Ruta normal (detener_contador): toma una última lectura mientras el documento
        # sigue vivo, persiste el delta pendiente e invalida timers antes de quitar listeners.
        if self._cerrado:
            return
        total = self._capturar_total()
        self._generacion += 1
        self._pendiente = False
        self._persistir_progreso_hoy(
            self._ultimo_pal if total is None else total,
            rebasar=False, generacion=self._generacion)
        self._cerrado = True
        try:
            if self.doc is not None:
                self.doc.removeModifyListener(self)
        except Exception:
            pass
        try:
            if self.ctrl is not None:
                self.ctrl.removeSelectionChangeListener(self)
        except Exception:
            pass
        try:
            if self.doc is not None:
                self.doc.removeDocumentEventListener(self)
        except Exception:
            pass
        self._finalizar_recursos()

    def retarget(self, nuevo_doc):
        """Drena el documento anterior y reengancha el mismo HUD a otro Writer."""
        if self._cerrado or nuevo_doc is None or nuevo_doc is self.doc:
            return False
        # Captura/guarda el final de A antes de cambiar self.doc; los timers de A
        # quedan marcados con una generación vieja y no podrán leer B por accidente.
        total_anterior = self._capturar_total(self.doc)
        self._persistir_progreso_hoy(
            self._ultimo_pal if total_anterior is None else total_anterior,
            rebasar=False, generacion=self._generacion)
        self._generacion += 1
        self._pendiente = False
        try:
            if self.doc is not None:
                self.doc.removeModifyListener(self)
        except Exception:
            pass
        try:
            if self.ctrl is not None:
                self.ctrl.removeSelectionChangeListener(self)
        except Exception:
            pass
        try:
            if self.doc is not None:
                self.doc.removeDocumentEventListener(self)
        except Exception:
            pass
        self.doc = nuevo_doc
        self.ctrl = None
        try:
            self.ctrl = nuevo_doc.getCurrentController()
        except Exception:
            pass
        try:
            self._doc_titulo = str(getattr(nuevo_doc, "Title", "") or "Sin título")
        except Exception:
            self._doc_titulo = "Sin título"
        self.cache_sin = (None, None)
        self._cache_sin_ts = 0.0
        # Nueva base del documento relevado: no arrastrar el conteo del anterior.
        self._pal_inicio = None
        self._ultimo_pal = 0
        self._primera_emision = True
        try:
            nuevo_doc.addModifyListener(self)
            nuevo_doc.addDocumentEventListener(self)
            if self.ctrl is not None:
                self.ctrl.addSelectionChangeListener(self)
        except Exception:
            pass
        _CONTADOR_ESTADO["doc"] = nuevo_doc
        _CONTADOR_ESTADO["ctrl"] = self.ctrl
        _CONTADOR_ESTADO["retarget_nonce"] = int(_CONTADOR_ESTADO.get("retarget_nonce", 0)) + 1
        self._emitir_seguro()
        return True

    def _quizas_emitir(self):
        if self._cerrado:
            return
        ahora = time.time()
        if ahora - self.ultimo < 0.4:
            # El trailing-edge queda vinculado al documento/generacion que lo origino.
            if not self._pendiente:
                self._pendiente = True
                gen, doc = self._generacion, self.doc
                try:
                    _threading_contador.Timer(
                        0.45, lambda g=gen, d=doc: self._emitir_seguro(g, d)
                    ).start()
                except Exception:
                    self._pendiente = False
            return
        self._emitir_seguro(self._generacion, self.doc)

    def _emitir_seguro(self, generacion=None, doc_esperado=None):
        gen = self._generacion if generacion is None else generacion
        doc = self.doc if doc_esperado is None else doc_esperado
        if (self._cerrado or _CONTADOR_ESTADO.get("listener") is not self
                or gen != self._generacion or doc is not self.doc):
            return
        self._pendiente = False
        self.ultimo = time.time()
        if not _CONTADOR_LOCK.acquire(blocking=False):
            # Reintenta el mismo documento, nunca lee self.doc después de un retarget.
            if not self._pendiente:
                self._pendiente = True
                try:
                    _threading_contador.Timer(
                        0.45, lambda g=gen, d=doc: self._emitir_seguro(g, d)
                    ).start()
                except Exception:
                    self._pendiente = False
            return
        try:
            if (self._cerrado or gen != self._generacion or doc is not self.doc
                    or _CONTADOR_ESTADO.get("listener") is not self):
                return
            self._emitir(generacion=gen)
        except Exception:
            pass
        finally:
            _CONTADOR_LOCK.release()

    def _emitir(self, generacion=None):
        gen = self._generacion if generacion is None else generacion
        doc = self.doc
        ctrl = self.ctrl
        if self._cerrado or gen != self._generacion or doc is None:
            return
        metrica = "palabras"
        try:
            with open(self.ruta_metrica, encoding="utf-8") as f:
                metrica = f.read().strip() or "palabras"
        except Exception:
            pass
        if metrica == "oculto":
            if _CONTADOR_ESTADO.get("oculto_manual"):
                detener_contador()
                return
            metrica = "palabras"
            try:
                with open(self.ruta_metrica, "w", encoding="utf-8") as f:
                    f.write("palabras")
            except Exception:
                pass
        total_pal = int(doc.WordCount)
        total_car = int(doc.CharacterCount)
        if total_pal == 0 and total_car == 0:
            try:
                _txt_fb = doc.Text.getString()
                if _txt_fb:
                    total_car = len(_txt_fb)
                    total_pal = len(_RE_PALABRA.findall(_txt_fb))
            except Exception:
                pass
        if gen != self._generacion or doc is not self.doc:
            return
        primera_emision = self._primera_emision
        if self._pal_inicio is None:
            self._pal_inicio = total_pal
        self._ultimo_pal = total_pal
        sesion_inicio = int(self._pal_inicio or 0)
        try:
            self._doc_titulo = str(getattr(doc, "Title", "") or self._doc_titulo)
        except Exception:
            pass

        paginas = 0
        doc_rect = None
        page_geometry = None
        try:
            if ctrl is not None:
                paginas = int(ctrl.getPropertyValue("PageCount"))
                ps = ctrl.getFrame().getContainerWindow().getPosSize()
                if ps.Width > 0 and ps.Height > 0:
                    doc_rect = [int(ps.X), int(ps.Y), int(ps.Width), int(ps.Height)]
                    # En ViewData: campo 3 = pan horizontal y campo 5 = ancho visible,
                    # ambos en twips (medición local documentada en el informe de experiencia).
                    vd = ctrl.getViewData()
                    campos_vd = [int(x) for x in str(vd).split(";")]
                    if len(campos_vd) >= 6 and campos_vd[5] > 0:
                        estilo_pagina = ctrl.getViewCursor().PageStyleName
                        ancho_pagina = int(doc.StyleFamilies.getByName("PageStyles")
                                           .getByName(estilo_pagina).Width)
                        if ancho_pagina > 0:
                            page_geometry = {
                                "view_rect": list(doc_rect),
                                "page_width_100mm": ancho_pagina,
                                "visible_width_twips": campos_vd[5],
                                "scroll_x_twips": campos_vd[3],
                            }
        except Exception:
            page_geometry = None
        _rango_c, sel_txt = _obtener_seleccion(doc)
        sin_esp = None
        sel_sin = None
        clave = (total_car, total_pal)
        ahora_sin = time.time()
        # En manuscritos largos (>50 KB) diferir el escaneo completo a >=3 s para no bloquear la edicion en vivo
        en_enfriamiento = (total_car > 50000 and self.cache_sin[1] is not None
                           and (ahora_sin - getattr(self, "_cache_sin_ts", 0.0)) < 3.0)
        if self.cache_sin[0] != clave and not en_enfriamiento:
            try:
                sin_esp = len("".join(doc.Text.getString().split()))
                self.cache_sin = (clave, sin_esp)
                self._cache_sin_ts = ahora_sin
            except Exception:
                sin_esp = self.cache_sin[1]
        else:
            sin_esp = self.cache_sin[1]
        sel_sin = len("".join(sel_txt.split())) if sel_txt else 0
        statusbar_vis = False
        try:
            if ctrl is not None:
                statusbar_vis = bool(ctrl.getFrame().LayoutManager.isElementVisible(
                    "private:resource/statusbar/statusbar"))
        except Exception:
            statusbar_vis = False
        sprint_info = None
        _ls = _SPRINT_ESTADO.get("listener")
        if _ls is not None and not getattr(_ls, "_cerrado", False):
            try:
                sprint_info = {
                    "ganadas": int(doc.WordCount) - int(_ls.pal_inicio),
                    "meta_palabras": int(_ls.meta_palabras),
                    "meta_min": int(_ls.meta_min),
                    "inicio_ts": float(_ls.t_inicio),
                    "pausado": bool(getattr(_ls, "pausado", False)),
                    "pausado_acum": float(getattr(_ls, "pausado_acum", 0.0)),
                    "pausa_desde_ts": float(getattr(_ls, "pausa_desde", 0.0)),
                    "transcurrido_seg": float(_ls.tiempo_efectivo_seg()),
                }
            except Exception:
                sprint_info = None

        gdocs_info = None
        try:
            gd = _importar_modulo_local("gdocs_sync")
            if gd is not None:
                gdocs_info = gd.resumen_estado_para_hud(_clave_doc_gdocs(doc))
                if _CONTADOR_ESTADO.get("gdocs_estado_override"):
                    gdocs_info["estado"] = _CONTADOR_ESTADO["gdocs_estado_override"]
        except Exception:
            gdocs_info = None

        # Estado Powerhouse (workspace, theme, meta, hoy, TTS, palette_nonce)
        ws_estado = {"workspace": "word", "theme": "word_gris_oscuro", "session_goal_words": 500, "dialogue_style": "raya"}
        try:
            ug = _importar_modulo_local("ui_guard")
            if ug is not None:
                udir = _user_dir_actual()
                if udir:
                    ws_estado = ug.cargar_estado_workspace(udir)
        except Exception:
            pass

        if gen != self._generacion or doc is not self.doc or self._cerrado:
            return
        pal_sesion = max(0, total_pal - sesion_inicio)
        pal_hoy = self._persistir_progreso_hoy(
            total_pal, rebasar=primera_emision, generacion=gen)
        if pal_hoy is None:
            pal_hoy = pal_sesion
        else:
            self._primera_emision = False

        datos = {"palabras": total_pal, "caracteres": total_car, "paginas": paginas,
                 "sel_palabras": len(_RE_PALABRA.findall(sel_txt)) if sel_txt else 0,
                 "sel_caracteres": len(sel_txt) if sel_txt else 0,
                 "sin_espacios": sin_esp, "sel_sin_espacios": sel_sin,
                 "statusbar": statusbar_vis, "sprint": sprint_info,
                 "gdocs": gdocs_info,
                 "metrica": metrica, "ts": int(time.time() * 1000),
                 "palabras_sesion": pal_sesion,
                 "palabras_hoy": int(pal_hoy),
                 "meta_sesion": int(ws_estado.get("session_goal_words", 500)),
                 "workspace": ws_estado.get("workspace", "word"),
                 "theme": ws_estado.get("theme", "word_gris_oscuro"),
                 "dialogue_style": ws_estado.get("dialogue_style", "raya"),
                 "page_preset": ws_estado.get("page_preset", "word_a4"),
                 "show_rulers": bool(ws_estado.get("show_rulers", False)),
                 "tts_activo": _TTS.esta_activo() if _TTS is not None else False,
                 "palette_nonce": int(_CONTADOR_ESTADO.get("palette_nonce", 0)),
                 "retarget_nonce": int(_CONTADOR_ESTADO.get("retarget_nonce", 0)),
                 "doc_rect": doc_rect,
                 "page_geometry": page_geometry,
                 "documento": self._doc_titulo}
        if gen != self._generacion or doc is not self.doc or self._cerrado:
            return
        import threading as _th
        tmp = "%s.%d.tmp" % (self.ruta_json, _th.get_ident())
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(datos, f)
        if not _reemplazar_con_reintentos(tmp, self.ruta_json):
            # La pildora tuvo el archivo abierto todo el rato: no perder esta cifra; se reemite
            # en breve por la misma via que el reintento por cerrojo ocupado.
            if not self._pendiente:
                self._pendiente = True
                gen, doc_pendiente = self._generacion, self.doc
                try:
                    _threading_contador.Timer(
                        0.45, lambda g=gen, d=doc_pendiente: self._emitir_seguro(g, d)
                    ).start()
                except Exception:
                    self._pendiente = False


def _reemplazar_con_reintentos(tmp, destino, intentos=6, espera=0.02):
    """os.replace con reintentos breves. En Windows falla con PermissionError si otro proceso (la
    pildora, que lo lee cada 120 ms) tiene abierto el destino justo en ese instante; antes la cifra
    se perdia en silencio y quedaba un .tmp huerfano por cada choque. Devuelve True si sustituyo;
    si no, borra el .tmp, deja el destino como estaba y devuelve False."""
    for i in range(intentos):
        try:
            os.replace(tmp, destino)
            return True
        except PermissionError:
            if i + 1 < intentos:
                time.sleep(espera)
        except OSError:
            break
    try:
        os.remove(tmp)
    except OSError:
        pass
    return False


def _env_sin_python_de_lo():
    """Entorno para subprocesos del sistema: sin PYTHONHOME/PYTHONPATH de LibreOffice (si no,
    el Python del sistema mezcla la stdlib 3.12 de LO con su binario y falla al importar)."""
    e = dict(os.environ)
    for k in ("PYTHONHOME", "PYTHONPATH", "URE_BOOTSTRAP", "UNO_PATH", "VCL_PLUGIN"):
        e.pop(k, None)
    return e


def _python_gui():
    """Ruta de un pythonw del sistema con tkinter disponible, o None.
    Solo rutas versionadas explicitas: el stub pythonw de WindowsApps puede no ejecutar
    nada (o abrir la Store) aunque devuelva 0, asi que no se usa el PATH."""
    import glob as _glob
    cands = []
    base_local = os.environ.get("LOCALAPPDATA", "")
    for v in ("314", "313", "312", "311", "310"):
        cands.append(os.path.join(base_local, "Programs", "Python", "Python" + v, "pythonw.exe"))
    cands += sorted(_glob.glob(os.path.join(base_local, "Python", "pythoncore-*-64", "pythonw.exe")))
    exe = os.path.basename(sys.executable or "")
    if exe.lower() == "python.exe":
        cands.append(os.path.join(os.path.dirname(sys.executable), "pythonw.exe"))
    vistos = set()
    for c in cands:
        if not c or c in vistos or not os.path.exists(c):
            continue
        vistos.add(c)
        # Sin subproceso de comprobacion: dentro de soffice.bin ese chequeo devolvia None
        # incluso con la ruta correcta (medido); las rutas explicitas son CPython completos
        # con tkinter (verificado en esta maquina: pythoncore-3.14-64).
        return c
    return None


def _ruta_overlay():
    """Ruta de contador_overlay.py junto al motor. Ojo: in-process __file__ puede venir
    como URL file: (file:///D:/... o file:\\D:\\...) o relativo al CWD de soffice
    (verificado en ventana visible); se normaliza ANTES de abspath y se prueba tambien
    $(user)/Scripts/python como respaldo."""
    def _norm(ruta):
        if ruta.lower().startswith("file:"):
            ruta = ruta[5:].lstrip("/\\")
        ruta = ruta.replace("/", "\\")
        return os.path.abspath(ruta)

    cands = []
    # 1) Determinista e independiente del CWD: $(user)/Scripts/python (PathSubstitution,
    #    equivalente a ConvertFromURL en Basic). 2) Respaldo junto a este archivo.
    try:
        user = _servicio("com.sun.star.util.PathSubstitution").substituteVariables("$(user)", True)
        cands.append(os.path.join(_norm(user), "Scripts", "python", "contador_overlay.py"))
    except Exception:
        pass
    try:
        cands.append(os.path.join(_dir_junto_motor(), "contador_overlay.py"))
    except Exception:
        pass
    for c in cands:
        if os.path.exists(c):
            return c
    return cands[0] if cands else "contador_overlay.py"


def iniciar_contador(doc, ruta_json, ruta_metrica, lanzar=True, ruta_log=None):
    """Registra el listener de métricas y (si lanzar) abre la píldora flotante externa.
    Devuelve 'OK' o 'Error: ...'."""
    detener_contador()
    esc = None
    try:
        if lanzar:
            _CONTADOR_ESTADO["oculto_manual"] = False
            if ruta_metrica and os.path.exists(ruta_metrica):
                try:
                    with open(ruta_metrica, encoding="utf-8") as fm:
                        if fm.read().strip() == "oculto":
                            with open(ruta_metrica, "w", encoding="utf-8") as fw:
                                fw.write("palabras")
                except Exception:
                    pass
        esc = _EscuchaContador(doc, ruta_json, ruta_metrica)
        doc.addModifyListener(esc)
        try:
            doc.addDocumentEventListener(esc)
        except Exception:
            pass
        ctrl = esc.ctrl
        if ctrl is not None:
            try:
                ctrl.addSelectionChangeListener(esc)
            except Exception:
                pass
        _CONTADOR_ESTADO["listener"] = esc
        _CONTADOR_ESTADO["doc"] = doc
        _CONTADOR_ESTADO["ctrl"] = ctrl
        if ruta_json:
            _CONTADOR_ESTADO["datos_dir"] = os.path.dirname(os.path.abspath(ruta_json))
        esc._emitir()
        if lanzar:
            py = _python_gui()
            script = _ruta_overlay()
            if not py:
                detener_contador()
                return "Error: no se encontró un Python con tkinter para la píldora flotante"
            if not os.path.exists(script):
                detener_contador()
                return "Error: no se encontró contador_overlay.py junto al motor (%s)" % script
            args = [py, script, "--pid", str(os.getpid()), "--json", ruta_json, "--metrica", ruta_metrica]
            if ruta_log:
                args += ["--log", ruta_log]
            user_dir = _user_dir_actual()
            if user_dir:
                args += ["--perfil", user_dir]
            if _CONTADOR_ESTADO.get("datos_dir"):
                args += ["--cmd", os.path.join(_CONTADOR_ESTADO["datos_dir"], "aquarius-cmd.json")]
                args += ["--resp", os.path.join(_CONTADOR_ESTADO["datos_dir"], "aquarius-resp.json")]
            try:
                if ctrl is not None:
                    ps = ctrl.getFrame().getContainerWindow().getPosSize()
                    args += ["--rect", "%d,%d,%d,%d" % (ps.X, ps.Y, ps.Width, ps.Height)]
            except Exception:
                pass
            try:
                proc = subprocess.Popen(args, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env=_env_sin_python_de_lo())
                _CONTADOR_ESTADO["pid"] = proc.pid
                _CONTADOR_ESTADO["proc"] = proc
            except Exception as e:
                detener_contador()
                return "Error al abrir la píldora flotante: %s" % e
            # Iniciar puente bidireccional HUD -> Writer
            if _CONTADOR_ESTADO.get("datos_dir"):
                try:
                    puente = _PuenteComandos(
                        os.path.join(_CONTADOR_ESTADO["datos_dir"], "aquarius-cmd.json"),
                        os.path.join(_CONTADOR_ESTADO["datos_dir"], "aquarius-resp.json"),
                    )
                    puente.iniciar()
                    _CONTADOR_ESTADO["puente"] = puente
                except Exception:
                    pass
            _iniciar_poller_gdocs()
            # ConcentracionEn oculta la barra de estado justo despues de iniciar_contador:
            # reemitir brevemente para actualizar statusbar=False y asentar el margen inferior.
            try:
                _t_post = _threading_contador.Timer(0.6, esc._emitir_seguro)
                _t_post.daemon = True
                _t_post.start()
            except Exception:
                pass
        return "OK"
    except Exception as e:
        if esc is not None:
            esc.cerrar()  # desenganche unico e idempotente (limpia el estado solo si sigue vigente)
        return "Error: %s" % e


def detener_contador(ocultar_manual=False):
    # Ruta NORMAL (no disposing): delega en cerrar(), que pone _cerrado antes de
    # tocar UNO, quita los listeners exactamente una vez, limpia el estado global
    # solo si ese listener sigue vigente y termina el proceso de la pildora.
    if ocultar_manual:
        _CONTADOR_ESTADO["oculto_manual"] = True
    _detener_poller_gdocs()
    esc = _CONTADOR_ESTADO.get("listener")
    if esc is not None:
        esc.cerrar()
    else:
        # Sin listener vigente: barrer un proceso huerfano si quedo registrado (sin tocar UNO).
        proc = _CONTADOR_ESTADO.get("proc")
        puente = _CONTADOR_ESTADO.get("puente")
        _CONTADOR_ESTADO["doc"] = None
        _CONTADOR_ESTADO["ctrl"] = None
        _CONTADOR_ESTADO["pid"] = None
        _CONTADOR_ESTADO["proc"] = None
        _CONTADOR_ESTADO["puente"] = None
        if puente is not None:
            try:
                puente.detener()
            except Exception:
                pass
        _terminar_hijas_y_tts()
        _terminar_pildora(proc)
    return "OK"


def contador_activo():
    """True si el listener de métricas del contador flotante está registrado."""
    return _CONTADOR_ESTADO.get("listener") is not None


# ==============================================================================
# 10. Powerhouse Aquarius v2 (Puente AsyncCallback, Auditor, Diálogos, TTS, Export, Estudio)
# ==============================================================================
MAPA_CAMBIOS_UNO = {
    "modo_concentracion": "vivo",
    "reglas": "vivo",
    "barra_estado": "vivo",
    "hud_flotante": "vivo",
    "geometria_pagina": "vivo",
    "auditor_prosa": "vivo",
    "ir_a_hallazgo": "vivo",
    "pulir_dialogos": "vivo",
    "restablecer_tinta": "vivo",
    "leer_en_voz_toggle": "vivo",
    "guardar_snapshot": "vivo",
    "exportar_limpio": "vivo",
    "tema_mismo_cromo": "vivo",
    "tema_cambio_cromo": "recarga_segura",
    "espacio_trabajo": "recarga_segura",
}

_TTS = None
_VENTANAS_HIJAS = _singleton_proceso("ventanas_hijas", list)
_HIJAS_LOCK = _singleton_proceso("hijas_lock", _threading_contador.Lock)


def _obtener_tts():
    global _TTS
    if _TTS is None:
        hp = _importar_modulo_local("herramientas_prosa")
        if hp is not None:
            _TTS = hp.ControladorTTS()
    return _TTS


def _registrar_ventana_hija(proc):
    if proc is None:
        return
    with _HIJAS_LOCK:
        _VENTANAS_HIJAS[:] = [p for p in _VENTANAS_HIJAS if p.poll() is None]
        _VENTANAS_HIJAS.append(proc)


def _terminar_hijas_y_tts():
    global _TTS
    if _TTS is not None:
        try:
            _TTS.detener()
        except Exception:
            pass
    with _HIJAS_LOCK:
        procs = list(_VENTANAS_HIJAS)
        _VENTANAS_HIJAS.clear()
    for p in procs:
        _terminar_pildora(p)


def _doc_activo(doc=None):
    if doc is not None:
        return doc
    d = _CONTADOR_ESTADO.get("doc")
    if d is not None:
        return d
    try:
        comp = _servicio("com.sun.star.frame.Desktop").getCurrentComponent()
        if comp is not None and comp.supportsService("com.sun.star.text.TextDocument"):
            return comp
    except Exception:
        pass
    return None


def _datos_dir_actual(datos_dir=""):
    if datos_dir:
        return datos_dir
    if _CONTADOR_ESTADO.get("datos_dir"):
        return _CONTADOR_ESTADO["datos_dir"]
    try:
        rutas_cfg = os.path.join(_dir_scripts_python(), "aquarius_paths.json")
        if os.path.isfile(rutas_cfg):
            with open(rutas_cfg, encoding="utf-8") as f:
                dd = json.load(f).get("datos_dir", "")
                if dd:
                    return dd
    except Exception:
        pass
    udir = _user_dir_actual()
    return os.path.join(udir, "datos") if udir else tempfile.gettempdir()


def _marcar_respuesta_cmd(cmd, res):
    """Correlaciona la respuesta inmediata del puente con la operación de la UI."""
    out = dict(res or {})
    if cmd.get("op_id") is not None:
        out["op_id"] = cmd.get("op_id")
    if cmd.get("nonce"):
        out["nonce"] = cmd.get("nonce")
    out.setdefault("accion", cmd.get("accion", ""))
    mensaje = str(out.get("mensaje") or "")
    if cmd.get("accion") in ("gdocs_sincronizar_ahora", "gdocs_vincular_nuevo",
                             "gdocs_vincular_existente", "gdocs_resolver_conflicto") and (
            mensaje.startswith("Sincronizando") or mensaje.startswith("Creando Google Doc")):
        out["pendiente"] = True
    return out


def _emitir_resp_hud(payload):
    try:
        ddir = _datos_dir_actual()
        if not ddir:
            return
        payload = dict(payload or {})
        op_id_actual = _CONTADOR_ESTADO.get("gdocs_op_id_actual")
        if op_id_actual is not None and "op_id" not in payload and str(payload.get("mensaje") or "").startswith("☁"):
            payload["op_id"] = op_id_actual
        hp = _importar_modulo_local("herramientas_prosa")
        if hp:
            hp._atomico_escribir_json(os.path.join(ddir, "aquarius-resp.json"), payload)
    except Exception:
        pass


def _es_vista_writer_visible(doc):
    if uno is None or doc is None:
        return False
    try:
        if not doc.supportsService("com.sun.star.text.TextDocument"):
            return False
        ctrl = doc.getCurrentController()
        if ctrl is None:
            return False
        cw = ctrl.getFrame().getContainerWindow()
        if cw is None or not cw.isVisible():
            return False
        ps = cw.getPosSize()
        return ps.Width > 0 and ps.Height > 0
    except Exception:
        return False


def _asegurar_contador_en(doc, datos_dir=""):
    if doc is None:
        return "Error: sin documento."
    ddir = _datos_dir_actual(datos_dir)
    os.makedirs(ddir, exist_ok=True)
    return iniciar_contador(
        doc,
        os.path.join(ddir, "contador-metricas.json"),
        os.path.join(ddir, "contador-metrica.txt"),
        True,
        os.path.join(ddir, "contador-overlay.log"),
    )


def _reabrir_hud_si_queda_writer():
    """Si se cerró el documento vigilado pero queda otra ventana Writer visible, releva el HUD a ella."""
    if uno is None or contador_activo() or _CONTADOR_ESTADO.get("oculto_manual"):
        return
    try:
        ug = _importar_modulo_local("ui_guard")
        udir = _user_dir_actual()
        ws = ug.cargar_estado_workspace(udir) if (ug and udir) else {}
        try:
            if not doc.hasLocation() and not doc.isModified() and _es_tema_hoja_clara(udir):
                _adaptar_estilos_de_un_doc(doc, MAPA_OSCURO_A_CLARO)
        except Exception:
            pass
        if not bool(ws.get("show_hud", True)):
            return
    except Exception:
        pass
    cand = _doc_activo()
    if not _es_vista_writer_visible(cand):
        cand = None
        try:
            desk = _servicio("com.sun.star.frame.Desktop")
            comps = desk.getComponents().createEnumeration() if desk else None
            while comps is not None and comps.hasMoreElements():
                c = comps.nextElement()
                if _es_vista_writer_visible(c):
                    cand = c
                    break
        except Exception:
            cand = None
    if cand is not None:
        _asegurar_contador_en(cand)


def _extraer_doc_de_evento(args):
    if args:
        ev = args[0]
        try:
            src = getattr(ev, "Source", None)
            if src is not None and src.supportsService("com.sun.star.text.TextDocument"):
                return src
        except Exception:
            pass
    return _doc_activo()


def retarget_contador(doc):
    """Drena el total capturado y releva el listener de contador a otro documento Writer."""
    esc = _CONTADOR_ESTADO.get("listener")
    if esc is None:
        return False
    return bool(esc.retarget(doc))


def evento_vista_creada(*args):
    """Hook OnViewCreated: inicia el contador flotante Google Docs si show_hud está activo en vista visible."""
    doc = _extraer_doc_de_evento(args)
    if not _es_vista_writer_visible(doc):
        return
    if _CONTADOR_ESTADO.get("oculto_manual"):
        return
    try:
        ug = _importar_modulo_local("ui_guard")
        udir = _user_dir_actual()
        ws = ug.cargar_estado_workspace(udir) if (ug and udir) else {}
        try:
            if not doc.hasLocation() and not doc.isModified() and _es_tema_hoja_clara(udir):
                _adaptar_estilos_de_un_doc(doc, MAPA_OSCURO_A_CLARO)
        except Exception:
            pass
        if not bool(ws.get("show_hud", True)):
            return
    except Exception:
        pass
    if not contador_activo():
        _asegurar_contador_en(doc)
    else:
        if _CONTADOR_ESTADO.get("doc") is not doc:
            retarget_contador(doc)


def evento_foco_vista(*args):
    """Hook OnFocus: sigue la ventana Writer activa o reabre el HUD si cerró otro documento."""
    doc = _extraer_doc_de_evento(args)
    if not _es_vista_writer_visible(doc):
        return
    if _CONTADOR_ESTADO.get("oculto_manual"):
        return
    try:
        ug = _importar_modulo_local("ui_guard")
        udir = _user_dir_actual()
        ws = ug.cargar_estado_workspace(udir) if (ug and udir) else {}
        try:
            if not doc.hasLocation() and not doc.isModified() and _es_tema_hoja_clara(udir):
                _adaptar_estilos_de_un_doc(doc, MAPA_OSCURO_A_CLARO)
        except Exception:
            pass
        if not bool(ws.get("show_hud", True)):
            return
    except Exception:
        pass
    if contador_activo():
        if _CONTADOR_ESTADO.get("doc") is not doc:
            retarget_contador(doc)
    else:
        _asegurar_contador_en(doc)


def evento_documento_guardado(*args):
    """Hook OnSaveDone/OnSaveAsDone: dispara sincronización automática con Google Docs si está vinculado."""
    doc = _extraer_doc_de_evento(args)
    if not _es_vista_writer_visible(doc):
        return
    try:
        gd = _importar_modulo_local("gdocs_sync")
        if gd is None or not gd.cargar_token():
            return
        clave = _clave_doc_gdocs(doc)
        vin = gd.obtener_vinculo(clave)
        cfg = gd.cargar_links().get("settings") or {}
        if not vin or not vin.get("doc_id"):
            return
        if not bool(vin.get("auto_sync", True)) or not bool(cfg.get("auto_sync_on_save", True)):
            return
        gdocs_sincronizar_doc(doc, forzar_direccion="", motivo="autosave")
    except Exception:
        pass


def abrir_paleta_comandos(doc=None):
    """Dispara la apertura de la Paleta de Comandos (Ctrl+Alt+A) en el HUD."""
    _CONTADOR_ESTADO["palette_nonce"] = int(_CONTADOR_ESTADO.get("palette_nonce", 0)) + 1
    esc = _CONTADOR_ESTADO.get("listener")
    if esc is not None:
        esc._emitir_seguro()
        return "OK"
    # Si el contador no estaba iniciado, iniciarlo primero
    d = _doc_activo(doc)
    ddir = _datos_dir_actual()
    if d is not None:
        r = iniciar_contador(
            d,
            os.path.join(ddir, "contador-metricas.json"),
            os.path.join(ddir, "contador-metrica.txt"),
            True,
            os.path.join(ddir, "contador-overlay.log"),
        )
        return r
    return "OK"


def _lanzar_script_ui(nombre_script, args):
    py = _python_gui()
    if not py:
        return "Error: no se encontró pythonw con tkinter."
    carpeta = _dir_scripts_python()
    ruta = os.path.join(carpeta, nombre_script)
    if not os.path.exists(ruta):
        ruta = os.path.join(_dir_junto_motor(), nombre_script)
    if not os.path.exists(ruta):
        return f"Error: no encuentro {nombre_script}"
    proc = subprocess.Popen(
        [py, ruta] + list(args),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        env=_env_sin_python_de_lo(),
    )
    _registrar_ventana_hija(proc)
    return "OK"


def abrir_estudio_visual(doc=None, datos_dir=""):
    ddir = _datos_dir_actual(datos_dir)
    udir = _user_dir_actual() or "real"
    cmd_path = os.path.join(ddir, "aquarius-cmd.json")
    return _lanzar_script_ui("estudio_temas.py", ["--perfil", udir, "--cmd", cmd_path])


def _extraer_parrafos_doc(doc):
    parrafos = []
    try:
        enum = doc.Text.createEnumeration()
        while enum.hasMoreElements():
            el = enum.nextElement()
            try:
                el.createEnumeration()
            except Exception:
                continue
            parrafos.append(el.getString())
    except Exception:
        pass
    return parrafos


def _analizar_para_auditor_json(doc, ruta_json_salida):
    hp = _importar_modulo_local("herramientas_prosa")
    if hp is None:
        return "Error: falta herramientas_prosa.py"
    parrafos = _extraer_parrafos_doc(doc)
    res = hp.auditar_prosa_detallada(parrafos)
    res["documento"] = str(getattr(doc, "Title", "") or "Documento")
    hp._atomico_escribir_json(ruta_json_salida, res)
    return res


_ANALIZADOR_INC = None


def _ventana_parrafos_cursor(doc, radio=2):
    """Lee SOLO el párrafo del cursor actual y ±radio vecinos vía XParagraphCursor (O(1), sin leer el documento completo)."""
    try:
        ctrl = doc.getCurrentController()
        vc = ctrl.getViewCursor()
        txt = doc.Text
        pcur = txt.createTextCursorByRange(vc.getStart())
        pcur.gotoStartOfParagraph(False)
        pcur.gotoEndOfParagraph(True)
        actual = pcur.getString()

        anteriores = []
        c_prev = txt.createTextCursorByRange(vc.getStart())
        c_prev.gotoStartOfParagraph(False)
        for _ in range(max(0, int(radio))):
            if not c_prev.gotoPreviousParagraph(False):
                break
            c_prev.gotoStartOfParagraph(False)
            c_prev.gotoEndOfParagraph(True)
            anteriores.append(c_prev.getString())
        anteriores.reverse()

        posteriores = []
        c_next = txt.createTextCursorByRange(vc.getStart())
        c_next.gotoStartOfParagraph(False)
        for _ in range(max(0, int(radio))):
            if not c_next.gotoNextParagraph(False):
                break
            c_next.gotoStartOfParagraph(False)
            c_next.gotoEndOfParagraph(True)
            posteriores.append(c_next.getString())

        return anteriores + [actual] + posteriores, len(anteriores)
    except Exception:
        return [], 0


def analizar_parrafo_incremental_doc(doc=None, radio_ventana=2, forzar=False):
    """Análisis editorial incremental en vivo centrado en el párrafo activo (O(1) respecto al largo del documento)."""
    global _ANALIZADOR_INC
    d = _doc_activo(doc)
    if d is None:
        return {"ok": False, "error": "sin documento"}
    hp = _importar_modulo_local("herramientas_prosa")
    if hp is None:
        return {"ok": False, "error": "falta herramientas_prosa.py"}
    if _ANALIZADOR_INC is None:
        _ANALIZADOR_INC = hp.AnalizadorIncrementalProsa(radio_ventana=radio_ventana)
    ventana, idx_local = _ventana_parrafos_cursor(d, radio=radio_ventana)
    if not ventana:
        return {"ok": True, "hallazgos": [], "palabras_parrafo": 0}
    res = _ANALIZADOR_INC.analizar_parrafo_activo(ventana, idx_local, forzar=forzar)
    res["ok"] = True
    return res


def abrir_auditor_prosa(doc=None, datos_dir=""):
    d = _doc_activo(doc)
    if d is None:
        return "Error: no hay documento Writer activo."
    ddir = _datos_dir_actual(datos_dir)
    os.makedirs(ddir, exist_ok=True)
    ruta_datos = os.path.join(ddir, "auditor-datos.json")
    ruta_cmd = os.path.join(ddir, "aquarius-cmd.json")
    res = _analizar_para_auditor_json(d, ruta_datos)
    if isinstance(res, str):
        return res
    args = ["--modo", "auditor", "--datos", ruta_datos, "--cmd", ruta_cmd]
    try:
        ug = _importar_modulo_local("ui_guard")
        et = _importar_modulo_local("estudio_temas")
        if ug and et:
            ws = ug.cargar_estado_workspace(_user_dir_actual())
            t = et.resolver_tema(ws.get("theme", "word_gris_oscuro"))
            if et.apariencia_efectiva(ws, t) == 1:
                args.append("--claro")
    except Exception:
        pass
    return _lanzar_script_ui("auditor_prosa_ui.py", args)


def ir_a_hallazgo_doc(doc, parrafo_idx, inicio=0, fin=0):
    """Mueve el ViewCursor al párrafo y rango exacto sin modificar el documento."""
    d = _doc_activo(doc)
    if d is None:
        return "Error: sin documento activo."
    try:
        idx_objetivo = max(0, int(parrafo_idx))
        enum = d.Text.createEnumeration()
        actual = 0
        p_obj = None
        while enum.hasMoreElements():
            el = enum.nextElement()
            try:
                el.createEnumeration()
            except Exception:
                continue
            if actual == idx_objetivo:
                p_obj = el
                break
            actual += 1
        if p_obj is None:
            return "Error: párrafo fuera de rango."
        txt = d.Text
        cur = txt.createTextCursorByRange(p_obj.getStart())
        ini = max(0, int(inicio))
        longitud = max(0, int(fin) - ini)
        if ini > 0:
            cur.goRight(ini, False)
        if longitud > 0:
            cur.goRight(longitud, True)
        ctrl = d.getCurrentController()
        vc = ctrl.getViewCursor()
        vc.gotoRange(cur.getStart(), False)
        if longitud > 0:
            vc.gotoRange(cur.getEnd(), True)
        return "OK"
    except Exception as e:
        return "Error: %s" % e


def pulir_dialogos_doc(doc, estilo=""):
    """Pule diálogos en `doc` en estilo configurable ('raya', 'angulares', 'inglesas')
    con UndoContext estrictamente perezoso (0 pasos Undo si no hubo cambios)."""
    d = _doc_activo(doc)
    if d is None:
        return "Error: sin documento Writer activo."
    hp = _importar_modulo_local("herramientas_prosa")
    if hp is None:
        return "Error: falta herramientas_prosa.py"
    if not estilo:
        try:
            ug = _importar_modulo_local("ui_guard")
            if ug:
                estilo = ug.cargar_estado_workspace(_user_dir_actual()).get("dialogue_style", "raya")
        except Exception:
            estilo = "raya"
    estilo = estilo or "raya"

    totales = collections.Counter()
    parrafos_cambiados = 0
    estilos_codigo = {"Preformatted Text", "Texto preformateado", "Source Text"}
    fuentes_mono = {"Consolas", "Courier New", "Courier", "DejaVu Sans Mono",
                    "Liberation Mono", "Lucida Console", "Cascadia Code", "Cascadia Mono"}
    um = None
    undo_abierto = False

    def _asegurar_undo():
        nonlocal um, undo_abierto
        if undo_abierto:
            return
        try:
            um = d.getUndoManager()
            um.enterUndoContext(f"Pulir diálogos ({estilo})")
            undo_abierto = True
        except Exception:
            um = None

    def _procesar(enum):
        nonlocal parrafos_cambiados
        while enum.hasMoreElements():
            p = enum.nextElement()
            try:
                p.createEnumeration()
            except Exception:
                continue
            try:
                nombre_est = p.ParaStyleName
                est_l = nombre_est.lower()
                if nombre_est in estilos_codigo or est_l.startswith("list") or "numerac" in est_l or "viñeta" in est_l:
                    continue
                if p.CharFontName in fuentes_mono or _tiene_codigo_en_linea(p, fuentes_mono):
                    continue
            except Exception:
                pass
            viejo = p.getString()
            if not viejo:
                continue
            nuevo, c = hp.normalizar_dialogos_estilo(viejo, estilo=estilo)
            if nuevo != viejo:
                _asegurar_undo()
                if _aplicar_diff_quirurgico_parrafo(p, viejo, nuevo):
                    parrafos_cambiados += 1
                    for k, v in c.items():
                        if v:
                            totales[k] += v

    try:
        _procesar(d.Text.createEnumeration())
        try:
            tablas = d.getTextTables()
            for ti in range(tablas.getCount()):
                tabla = tablas.getByIndex(ti)
                for nombre_c in tabla.CellNames:
                    try:
                        _procesar(tabla.getCellByName(nombre_c).getText().createEnumeration())
                    except Exception:
                        pass
        except Exception:
            pass
        try:
            notas = d.getFootnotes()
            for ni in range(notas.getCount()):
                _procesar(notas.getByIndex(ni).getText().createEnumeration())
        except Exception:
            pass
    finally:
        if undo_abierto and um is not None:
            try:
                um.leaveUndoContext()
            except Exception:
                pass

    if parrafos_cambiados == 0:
        return f"Diálogos ya limpios (estilo {estilo})."
    return f"Diálogos pulidos ({estilo}) en {parrafos_cambiados} párrafo(s) (1 Ctrl+Z)."


def leer_en_voz_toggle(doc=None, simular=False, texto_override=None):
    """Alterna lectura en voz alta local asíncrona (Play/Stop) sin bloquear Writer."""
    tts = _obtener_tts()
    if tts is None:
        return "Error: falta herramientas_prosa.py"
    if tts.esta_activo():
        res = tts.detener()
        esc = _CONTADOR_ESTADO.get("listener")
        if esc is not None:
            esc._emitir_seguro()
        return res["mensaje"]
    d = _doc_activo(doc)
    texto = (texto_override or "").strip()
    if not texto and d is not None:
        _rv, texto = _obtener_seleccion(d)
        texto = texto.strip()
        if not texto:
            texto = _texto_bajo_cursor(d).strip()
    res = tts.iniciar(texto, simular=simular)
    esc = _CONTADOR_ESTADO.get("listener")
    if esc is not None:
        esc._emitir_seguro()
    return res["mensaje"]


def guardar_snapshot_doc(doc=None, carpeta_datos="", nota="", abrir_diff=False):
    d = _doc_activo(doc)
    if d is None:
        return "Error: sin documento Writer activo."
    hp = _importar_modulo_local("herramientas_prosa")
    if hp is None:
        return "Error: falta herramientas_prosa.py"
    ddir = _datos_dir_actual(carpeta_datos)
    titulo = str(getattr(d, "Title", "") or "Sin título")
    texto = "\n".join(_extraer_parrafos_doc(d))
    previos = hp.listar_snapshots(ddir, titulo)
    guardado = hp.guardar_snapshot(ddir, titulo, texto, nota=nota)
    diff_info = {"agregadas": 0, "eliminadas": 0, "delta_palabras": 0, "unificado": "", "sin_cambios": True}
    if previos:
        try:
            anterior = hp.leer_snapshot(previos[0]["ruta"])
            diff_info = hp.diff_snapshot(
                anterior.get("texto", ""), texto,
                etiqueta_a=anterior.get("timestamp", "Anterior"),
                etiqueta_b=guardado["timestamp"],
            )
        except Exception:
            pass
    if abrir_diff:
        diff_json = os.path.join(ddir, "snapshot-diff.json")
        payload = dict(diff_info)
        payload["documento"] = titulo
        payload["etiqueta_a"] = previos[0].get("timestamp", "Anterior") if previos else "Nuevo"
        payload["etiqueta_b"] = guardado["timestamp"]
        hp._atomico_escribir_json(diff_json, payload)
        _lanzar_script_ui("auditor_prosa_ui.py", ["--modo", "diff", "--datos", diff_json])
    return (
        f"Snapshot guardado ({guardado['palabras']} pal.)"
        + (f" · Δ {diff_info['delta_palabras']:+d} pal." if previos else " (primer snapshot)")
    )


def _extraer_bloques_doc(doc):
    bloques = []
    enum = doc.Text.createEnumeration()
    while enum.hasMoreElements():
        p = enum.nextElement()
        try:
            sub = p.createEnumeration()
        except Exception:
            continue
        txt_p = p.getString()
        if txt_p.strip() in ("* * *", "---", "***"):
            bloques.append({"tipo": "hr", "runs": []})
            continue
        est = str(getattr(p, "ParaStyleName", "") or "")
        est_l = est.lower()
        if "heading 1" in est_l or "título 1" in est_l or est == "Title":
            tipo = "h1"
        elif "heading 2" in est_l or "título 2" in est_l:
            tipo = "h2"
        elif "heading" in est_l or "título" in est_l:
            tipo = "h3"
        elif "quote" in est_l or "cita" in est_l:
            tipo = "quote"
        else:
            tipo = "p"
        runs = []
        while sub.hasMoreElements():
            tr = sub.nextElement()
            try:
                if tr.TextPortionType != "Text":
                    continue
            except Exception:
                continue
            s_tr = tr.getString()
            if not s_tr:
                continue
            bold = float(getattr(tr, "CharWeight", 100.0) or 100.0) >= 150.0
            post = getattr(tr, "CharPosture", None)
            post_val = str(getattr(post, "value", post) or "")
            ital = post_val in ("ITALIC", "OBLIQUE")
            link = str(getattr(tr, "HyperLinkURL", "") or "") or None
            runs.append({"texto": s_tr, "bold": bold, "italic": ital, "link": link})
        if runs:
            bloques.append({"tipo": tipo, "runs": runs})
    return bloques


def _copiar_portapapeles_win(texto):
    try:
        import tkinter as _tk
        r = _tk.Tk()
        r.withdraw()
        r.clipboard_clear()
        r.clipboard_append(texto)
        r.update()
        r.destroy()
        return True
    except Exception:
        try:
            subprocess.run(["clip"], input=texto.encode("utf-16-le"), check=True)
            return True
        except Exception:
            return False


def exportar_editorial_doc(doc=None, formato="ao3_html", ruta_destino=""):
    d = _doc_activo(doc)
    if d is None:
        return "Error: sin documento Writer activo."
    hp = _importar_modulo_local("herramientas_prosa")
    if hp is None:
        return "Error: falta herramientas_prosa.py"
    fmt = (formato or "ao3_html").strip().lower()
    titulo = re.sub(r'[\\/:*?"<>|]+', "_", str(getattr(d, "Title", "") or "documento")).strip() or "documento"
    carpeta_base = os.path.join(os.path.expanduser("~"), "Documents")
    try:
        url = d.getURL()
        if url and url.startswith("file:"):
            carpeta_base = os.path.dirname(uno.fileUrlToSystemPath(url))
    except Exception:
        pass

    if fmt in ("ao3_html", "ao3_portapapeles"):
        bloques = _extraer_bloques_doc(d)
        html_out = hp.bloques_a_html_ao3(bloques)
        if fmt == "ao3_portapapeles":
            ok_clip = _copiar_portapapeles_win(html_out)
            if ok_clip:
                return f"HTML limpio (AO3) copiado al portapapeles ({len(html_out)} chars)."
        dest = ruta_destino or os.path.join(carpeta_base, f"{titulo}-ao3.html")
        hp._atomico_escribir_texto(dest, html_out)
        return f"Exportado HTML AO3: {dest}"

    if fmt == "markdown":
        bloques = _extraer_bloques_doc(d)
        md_out = hp.bloques_a_markdown_limpio(bloques)
        dest = ruta_destino or os.path.join(carpeta_base, f"{titulo}.md")
        hp._atomico_escribir_texto(dest, md_out)
        return f"Exportado Markdown limpio: {dest}"

    if fmt == "docx":
        dest = ruta_destino or os.path.join(carpeta_base, f"{titulo}.docx")
        d.storeToURL(uno.systemPathToFileUrl(dest), (_pv("FilterName", "MS Word 2007 XML"), _pv("Overwrite", True)))
        return f"Exportado DOCX: {dest}"

    if fmt == "pdf":
        dest = ruta_destino or os.path.join(carpeta_base, f"{titulo}.pdf")
        d.storeToURL(uno.systemPathToFileUrl(dest), (_pv("FilterName", "writer_pdf_Export"), _pv("Overwrite", True)))
        return f"Exportado PDF: {dest}"

    return f"Error: formato desconocido '{formato}'."


def aplicar_geometria_pagina(doc=None, preset_id="manuscrito_editorial"):
    """Aplica preset de geometría de página (márgenes, tamaño, tipografía e interlineado de cuerpo)."""
    d = _doc_activo(doc)
    if d is None:
        return "Error: sin documento Writer activo."
    et = _importar_modulo_local("estudio_temas")
    if et is None:
        return "Error: falta estudio_temas.py"
    data = et.cargar_temas_v2()
    presets = data.get("page_presets") or {}
    pr = presets.get(preset_id)
    if not pr:
        return f"Error: preset de página desconocido '{preset_id}'."
    um = None
    undo_abierto = False
    try:
        try:
            um = d.getUndoManager()
            um.enterUndoContext("Aplicar geometría de página")
            undo_abierto = True
        except Exception:
            um = None
        est_pg = _estilo_pagina_actual(d)
        pfam = d.StyleFamilies.getByName("PageStyles")
        if pfam.hasByName(est_pg):
            pg = pfam.getByName(est_pg)
            pg.Width = int(float(pr["width_mm"]) * 100)
            pg.Height = int(float(pr["height_mm"]) * 100)
            pg.TopMargin = int(float(pr["margin_top_mm"]) * 100)
            pg.BottomMargin = int(float(pr["margin_bottom_mm"]) * 100)
            pg.LeftMargin = int(float(pr["margin_left_mm"]) * 100)
            pg.RightMargin = int(float(pr["margin_right_mm"]) * 100)
        pstyles = d.StyleFamilies.getByName("ParagraphStyles")
        for nombre in ("Text body", "Cuerpo de texto", "Standard"):
            if pstyles.hasByName(nombre):
                st = pstyles.getByName(nombre)
                st.CharFontName = pr["font_name"]
                st.CharHeight = float(pr["font_size_pt"])
                try:
                    from com.sun.star.style import LineSpacing
                    ls = LineSpacing()
                    ls.Mode = 0
                    ls.Height = int(pr["line_spacing_pct"])
                    st.ParaLineSpacing = ls
                except Exception:
                    pass
                st.ParaFirstLineIndent = int(float(pr["first_line_indent_mm"]) * 100)
        ug = _importar_modulo_local("ui_guard")
        if ug:
            udir = _user_dir_actual()
            if udir:
                ws = ug.cargar_estado_workspace(udir)
                ws["page_preset"] = preset_id
                ug.escribir_estado_workspace(udir, ws)
    finally:
        if undo_abierto and um is not None:
            try:
                um.leaveUndoContext()
            except Exception:
                pass
    esc = _CONTADOR_ESTADO.get("listener")
    if esc is not None:
        esc._emitir_seguro()
    return f"Geometría aplicada: {pr.get('label', preset_id)}"


def recarga_segura_perfil(user_dir):
    """Cierra Writer limpiamente si NO hay documentos modificados sin guardar y relanza
    via ui_guard.py esperar-y-relanzar para aplicar Ribbon/cromo sin pérdida de datos."""
    try:
        desk = _servicio("com.sun.star.frame.Desktop")
        enum = desk.getComponents().createEnumeration()
        modificados = []
        reabrir = []
        while enum.hasMoreElements():
            comp = enum.nextElement()
            try:
                if hasattr(comp, "isModified") and comp.isModified():
                    modificados.append(str(getattr(comp, "Title", "") or "Sin título"))
                url = comp.getURL() if hasattr(comp, "getURL") else ""
                if url and url.startswith("file:"):
                    reabrir.append(uno.fileUrlToSystemPath(url))
            except Exception:
                pass
        if modificados:
            return {
                "ok": False,
                "pendiente_reinicio": True,
                "mensaje": "Guarda los cambios pendientes (%s) y reabre Writer para aplicar el cambio visual." % ", ".join(modificados),
            }
        py = _python_gui() or sys.executable
        ug_path = os.path.join(_dir_scripts_python(), "ui_guard.py")
        if not os.path.exists(ug_path):
            ug_path = os.path.join(_dir_junto_motor(), "ui_guard.py")
        args = [py, ug_path, "esperar-y-relanzar", "--pid", str(os.getpid()), "--perfil", user_dir]
        if reabrir:
            args += ["--reabrir"] + reabrir
        detener_contador()
        subprocess.Popen(args, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env=_env_sin_python_de_lo())
        desk.terminate()
        return {"ok": True, "recargando": True, "mensaje": "Recargando Writer de forma segura…"}
    except Exception as e:
        return {"ok": False, "mensaje": f"Error en recarga segura: {e}"}


def cambiar_espacio_trabajo(doc=None, espacio="word", datos_dir=""):
    d = _doc_activo(doc)
    if espacio == "concentracion":
        try:
            prov = _servicio("com.sun.star.script.provider.MasterScriptProviderFactory").createScriptProvider("")
            prov.getScript("vnd.sun.star.script:Escritura.Escritura.ModoConcentracion?language=Basic&location=application").invoke((), (), ())
            return {"ok": True, "mensaje": "Modo concentración alternado."}
        except Exception as e:
            return {"ok": False, "mensaje": f"No se pudo alternar concentración: {e}"}
    ug = _importar_modulo_local("ui_guard")
    if ug is None:
        return {"ok": False, "mensaje": "Falta ui_guard.py"}
    udir = _user_dir_actual()
    ws = ug.cargar_estado_workspace(udir)
    ws["workspace"] = espacio
    ug.escribir_estado_workspace(udir, ws)
    return recarga_segura_perfil(udir)


def cambiar_tema_powerhouse(doc=None, tema_id="word_gris_oscuro", datos_dir=""):
    ug = _importar_modulo_local("ui_guard")
    et = _importar_modulo_local("estudio_temas")
    if ug is None or et is None:
        return {"ok": False, "mensaje": "Faltan módulos de tema."}
    udir = _user_dir_actual()
    ws = ug.cargar_estado_workspace(udir)
    actual_obj = et.resolver_tema(ws.get("theme", "word_gris_oscuro"))
    nuevo_obj = et.resolver_tema(tema_id)
    apar_actual = et.apariencia_efectiva(ws, actual_obj)
    ws["theme"] = tema_id
    ug.escribir_estado_workspace(udir, ws)
    apar_nueva = et.apariencia_efectiva(ws, nuevo_obj)
    icono_efectivo = et.icono_efectivo(ws, nuevo_obj)

    mismo_cromo = apar_actual == apar_nueva
    # Aplicar esquema en configuración UNO en vivo
    try:
        cs_set = _servicio("com.sun.star.configuration.ConfigurationProvider").createInstanceWithArguments(
            "com.sun.star.configuration.ConfigurationUpdateAccess",
            (_pv("nodepath", "/org.openoffice.Office.UI/ColorScheme/ColorSchemes"),),
        )
        sch_name = nuevo_obj.get("scheme_name", "AQUARIUS")
        if not cs_set.hasByName(sch_name):
            nuevo_nodo = cs_set.createInstance()
            cs_set.insertByName(sch_name, nuevo_nodo)
        nodo = cs_set.getByName(sch_name)
        for k, hx in (nuevo_obj.get("palette") or {}).items():
            try:
                if nodo.hasByName(k):
                    nodo.getByName(k).setPropertyValue("Color", int(str(hx).lstrip("#"), 16))
            except Exception:
                pass
        for k, vb in (nuevo_obj.get("visibles") or {}).items():
            try:
                if nodo.hasByName(k):
                    nodo.getByName(k).setPropertyValue("IsVisible", bool(vb))
            except Exception:
                pass
        cs_set.commitChanges()

        cs_cur = _servicio("com.sun.star.configuration.ConfigurationProvider").createInstanceWithArguments(
            "com.sun.star.configuration.ConfigurationUpdateAccess",
            (_pv("nodepath", "/org.openoffice.Office.UI/ColorScheme"),),
        )
        cs_cur.setPropertyValue("CurrentColorScheme", sch_name)
        cs_cur.commitChanges()

        misc = _servicio("com.sun.star.configuration.ConfigurationProvider").createInstanceWithArguments(
            "com.sun.star.configuration.ConfigurationUpdateAccess",
            (_pv("nodepath", "/org.openoffice.Office.Common/Misc"),),
        )
        misc.setPropertyValue("SymbolStyle", icono_efectivo)
        misc.commitChanges()
    except Exception:
        pass

    esc = _CONTADOR_ESTADO.get("listener")
    if esc is not None:
        esc._emitir_seguro()

    if mismo_cromo:
        try:
            doc_osc = int(et.es_color_oscuro((nuevo_obj.get("palette") or {}).get("DocColor", "#FFFFFF"))) == 1
            adaptar_estilos_abiertos_a_tema(bool(doc_osc))
        except Exception:
            pass
        return {"ok": True, "vivo": True, "mensaje": f"Tema aplicado en vivo: {nuevo_obj.get('label', tema_id)}"}
    return recarga_segura_perfil(udir)


def _aplicar_preferencias_vivo(doc, prefs):
    d = _doc_activo(doc)
    ug = _importar_modulo_local("ui_guard")
    udir = _user_dir_actual()
    if ug and udir:
        ws = ug.cargar_estado_workspace(udir)
        for k in ("show_rulers", "show_statusbar", "show_hud", "session_goal_words", "dialogue_style", "page_preset"):
            if k in prefs:
                ws[k] = prefs[k]
        ug.escribir_estado_workspace(udir, ws)
    if d is not None:
        try:
            ctrl = d.getCurrentController()
            if "show_rulers" in prefs:
                ctrl.getViewSettings().ShowRulers = bool(prefs["show_rulers"])
            if "show_statusbar" in prefs:
                lm = ctrl.getFrame().LayoutManager
                if prefs["show_statusbar"]:
                    lm.createElement("private:resource/statusbar/statusbar")
                    lm.showElement("private:resource/statusbar/statusbar")
                else:
                    lm.hideElement("private:resource/statusbar/statusbar")
        except Exception:
            pass
    if "show_hud" in prefs:
        if prefs["show_hud"]:
            _CONTADOR_ESTADO["oculto_manual"] = False
            if d is not None and not contador_activo() and _es_vista_writer_visible(d):
                _asegurar_contador_en(d)
        else:
            _CONTADOR_ESTADO["oculto_manual"] = True
            detener_contador()
    esc = _CONTADOR_ESTADO.get("listener")
    if esc is not None:
        esc._emitir_seguro()
    return "Preferencias actualizadas."


# ==============================================================================
# 11. Puente Google Docs Sync (OAuth2 + Drive v3)
# ==============================================================================

_GDOCS_ULTIMA_CLAVE_POR_UID = _singleton_proceso("gdocs_uid_map", dict)


def _clave_doc_gdocs(doc):
    if doc is None:
        return ""
    nueva = ""
    try:
        if doc.hasLocation():
            url = doc.getURL() or ""
            if url.lower().startswith("file:"):
                nueva = uno.fileUrlToSystemPath(url)
    except Exception:
        pass
    if not nueva:
        try:
            titulo = str(getattr(doc, "Title", "") or "Sin título").strip() or "Sin título"
        except Exception:
            titulo = "Sin título"
        nueva = "untitled:" + titulo

    try:
        uid = str(getattr(doc, "RuntimeUID", "") or "")
        if uid:
            previa = _GDOCS_ULTIMA_CLAVE_POR_UID.get(uid, "")
            if previa and previa != nueva and previa.startswith("untitled:") and not nueva.startswith("untitled:"):
                gd = _importar_modulo_local("gdocs_sync")
                if gd is not None:
                    gd.migrar_vinculo(previa, nueva)
            if len(_GDOCS_ULTIMA_CLAVE_POR_UID) > 128:
                _GDOCS_ULTIMA_CLAVE_POR_UID.clear()
            _GDOCS_ULTIMA_CLAVE_POR_UID[uid] = nueva
    except Exception:
        pass
    return nueva


def _attrs_run_sync(tr):
    """Atributos de una porción que sí viajan a Google Docs (colores del tema no)."""
    post = getattr(tr, "CharPosture", None)
    post_val = str(getattr(post, "value", post) or "")
    return (
        float(getattr(tr, "CharWeight", 100.0) or 100.0) >= 150.0,
        post_val in ("ITALIC", "OBLIQUE"),
        int(getattr(tr, "CharUnderline", 0) or 0) != 0,
        int(getattr(tr, "CharStrikeout", 0) or 0) != 0,
        str(getattr(tr, "HyperLinkURL", "") or ""),
    )


def _alineacion_sync(p):
    v = getattr(p, "ParaAdjust", 0)
    try:
        return int(v or 0)
    except Exception:
        return str(getattr(v, "value", v) or "")


def _runs_sync_parrafo(p):
    """Runs canónicos: porciones contiguas con los mismos atributos se fusionan,
    así que un formato aplicado y deshecho (porciones partidas) no cambia el hash.
    Las notas al pie/finales entran con su texto y formato completos."""
    runs = []
    sub = p.createEnumeration()
    while sub.hasMoreElements():
        tr = sub.nextElement()
        try:
            tipo = tr.TextPortionType
        except Exception:
            continue
        if tipo == "Text":
            s = tr.getString()
            if not s:
                continue
            attrs = list(_attrs_run_sync(tr))
            if runs and "t" in runs[-1] and runs[-1]["f"] == attrs:
                runs[-1]["t"] += s
            else:
                runs.append({"t": s, "f": attrs})
        elif tipo == "Footnote":
            fn = getattr(tr, "Footnote", None)
            if fn is None:
                continue
            es_final = False
            try:
                es_final = bool(fn.supportsService("com.sun.star.text.Endnote"))
            except Exception:
                pass
            runs.append({"nota": "final" if es_final else "pie", "c": _ir_texto_sync(fn)})
    return runs


def _ir_texto_sync(xtext):
    """Modelo canónico de un XText para el hash de sincronización: cada párrafo
    (también los vacíos) con su estilo real y alineación, y las tablas por celda."""
    bloques = []
    enum = xtext.createEnumeration()
    while enum.hasMoreElements():
        el = enum.nextElement()
        try:
            if el.supportsService("com.sun.star.text.TextTable"):
                celdas = []
                for nombre in el.getCellNames():
                    celdas.append([nombre, _ir_texto_sync(el.getCellByName(nombre))])
                bloques.append({"tabla": celdas})
                continue
            if not el.supportsService("com.sun.star.text.Paragraph"):
                continue
        except Exception:
            continue
        bloques.append({
            "e": str(getattr(el, "ParaStyleName", "") or ""),
            "a": _alineacion_sync(el),
            "r": _runs_sync_parrafo(el),
        })
    return bloques


def _sha256_contenido_doc(doc):
    """Hash de contenido para decidir si hay cambios locales que subir a Google Docs.

    Versión 2 (F0.1): además de texto, negrita, cursiva y enlaces, cubre subrayado,
    tachado, notas al pie/finales, párrafos vacíos, estilo real de párrafo,
    alineación y tablas. `_extraer_bloques_doc` sigue intacto para AO3/Markdown.
    """
    try:
        ir = {"v": 2, "cuerpo": _ir_texto_sync(doc.Text)}
        crudo = json.dumps(ir, ensure_ascii=False, sort_keys=True).encode("utf-8")
        import hashlib as _hs
        return _hs.sha256(crudo).hexdigest()
    except Exception:
        try:
            import hashlib as _hs
            return _hs.sha256((doc.Text.getString() or "").encode("utf-8")).hexdigest()
        except Exception:
            return ""


def _exportar_docx_limpio_bytes(doc):
    """Exporta oDoc a .docx limpio (sin colores oscuros del tema AQUARIUS/Dark Castle)."""
    tmp_dir = tempfile.mkdtemp(prefix="aq-gdocs-")
    tmp_odt = os.path.join(tmp_dir, "doc.odt")
    tmp_docx = os.path.join(tmp_dir, "doc.docx")
    copia = None
    try:
        doc.storeToURL(uno.systemPathToFileUrl(tmp_odt), (_pv("FilterName", "writer8"), _pv("Overwrite", True)))
        desk = _servicio("com.sun.star.frame.Desktop")
        copia = desk.loadComponentFromURL(
            uno.systemPathToFileUrl(tmp_odt), "_blank", 0, (_pv("Hidden", True),)
        )
        limpiar_colores_tema_doc(copia)
        copia.storeToURL(
            uno.systemPathToFileUrl(tmp_docx),
            (_pv("FilterName", "MS Word 2007 XML"), _pv("Overwrite", True)),
        )
        with open(tmp_docx, "rb") as f:
            return f.read()
    finally:
        if copia is not None:
            try:
                copia.close(True)
            except Exception:
                pass
        try:
            import shutil as _sh
            _sh.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass


def _confirmar_bajada_gdocs(doc):
    """Pregunta antes de reemplazar el archivo local con la versión de Google Docs.
    Solo se llama en una sincronización manual (hilo principal); nunca desde el sondeo."""
    try:
        ventana = doc.getCurrentController().getFrame().getContainerWindow()
        tk = _servicio("com.sun.star.awt.Toolkit")
        tipo = uno.Enum("com.sun.star.awt.MessageBoxType", "QUERYBOX")
        botones = uno.getConstantByName("com.sun.star.awt.MessageBoxButtons.BUTTONS_OK_CANCEL")
        caja = tk.createMessageBox(
            ventana, tipo, botones, "Aquarius · Bajar cambios de Google Docs",
            "Hay una versión más nueva en Google Docs.\n\n"
            "Aplicarla reemplaza este archivo. Google Docs no conserva tus estilos propios "
            "(cambian a estilos de Google) y puede alterar otros formatos.\n\n"
            "Antes se guarda un respaldo automático del archivo actual.\n\n"
            "¿Aplicar la versión de Google Docs?")
        return caja.execute() == uno.getConstantByName("com.sun.star.awt.MessageBoxResults.OK")
    except Exception:
        # Sin ventana para preguntar: no se sobrescribe nada; la bajada queda pendiente.
        return False


def _aplicar_pull_en_doc(doc, clave_local, res_pull):
    """Aplica la versión descargada de Google Docs en Writer tras guardar respaldo local."""
    gd = _importar_modulo_local("gdocs_sync")
    if gd is None or doc is None:
        return "Falta gdocs_sync.py"
    remote_bytes = res_pull.get("remote_bytes") or b""
    if not remote_bytes:
        return "Archivo descargado vacío."

    es_ruta_real = bool(clave_local) and not clave_local.lower().startswith("untitled:")
    if es_ruta_real and os.path.isfile(clave_local):
        gd.respaldar_archivo_local(clave_local)

    tmp_dir = tempfile.mkdtemp(prefix="aq-pull-")
    tmp_docx = os.path.join(tmp_dir, "pull.docx")
    copia = None
    try:
        with open(tmp_docx, "wb") as f:
            f.write(remote_bytes)

        if es_ruta_real:
            ext = os.path.splitext(clave_local)[1].lower()
            if ext == ".docx":
                tmp_dst = clave_local + ".pull-tmp"
                with open(tmp_dst, "wb") as f:
                    f.write(remote_bytes)
                os.replace(tmp_dst, clave_local)
            else:
                desk = _servicio("com.sun.star.frame.Desktop")
                copia = desk.loadComponentFromURL(
                    uno.systemPathToFileUrl(tmp_docx), "_blank", 0, (_pv("Hidden", True),)
                )
                tmp_odt = clave_local + ".pull-tmp"
                copia.storeToURL(
                    uno.systemPathToFileUrl(tmp_odt),
                    (_pv("FilterName", "writer8"), _pv("Overwrite", True)),
                )
                copia.close(True)
                copia = None
                os.replace(tmp_odt, clave_local)
            try:
                doc.setModified(False)
                frame = doc.getCurrentController().getFrame()
                recargado = frame.loadComponentFromURL(uno.systemPathToFileUrl(clave_local), "_self", 0, ())
                nuevo_sha = _sha256_contenido_doc(recargado or doc)
            except Exception:
                nuevo_sha = _sha256_contenido_doc(doc)
        else:
            desk = _servicio("com.sun.star.frame.Desktop")
            recargado = desk.loadComponentFromURL(uno.systemPathToFileUrl(tmp_docx), "_blank", 0, ())
            nuevo_sha = _sha256_contenido_doc(recargado or doc)

        vin = dict(res_pull.get("link") or gd.obtener_vinculo(clave_local) or {})
        vin["last_remote_mtime"] = str(res_pull.get("remote_mtime") or "")
        vin["last_local_sha256"] = nuevo_sha
        vin["last_sync_iso"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        vin["last_status"] = "sincronizado"
        vin["last_error"] = ""
        gd.guardar_vinculo(clave_local, vin)
        return res_pull.get("mensaje") or "Actualizado desde Google Docs."
    finally:
        if copia is not None:
            try:
                copia.close(True)
            except Exception:
                pass
        try:
            import shutil as _sh
            _sh.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass


def _despachar_en_principal(fn):
    try:
        ac = _servicio("com.sun.star.awt.AsyncCallback")
        ac.addCallback(_CallbackUNO(fn), None)
    except Exception:
        try:
            fn()
        except Exception:
            pass


def gdocs_abrir_gestor(doc=None, modo="gestor"):
    d = _doc_activo(doc)
    clave = _clave_doc_gdocs(d) if d is not None else ""
    titulo = str(getattr(d, "Title", "") or "Sin título") if d is not None else "Sin título"
    ddir = _datos_dir_actual()
    cmd_path = os.path.join(ddir, "aquarius-cmd.json")
    oscuro = "1"
    try:
        ug = _importar_modulo_local("ui_guard")
        et = _importar_modulo_local("estudio_temas")
        if ug and et:
            ws = ug.cargar_estado_workspace(_user_dir_actual())
            t = et.resolver_tema(ws.get("theme", "word_gris_oscuro"))
            oscuro = "1" if et.apariencia_efectiva(ws, t) == 2 else "0"
    except Exception:
        pass
    return _lanzar_script_ui("gdocs_sync.py", [
        "--modo", modo, "--doc-key", clave, "--doc-titulo", titulo, "--cmd", cmd_path,
        "--resp", os.path.join(ddir, "aquarius-resp.json"), "--oscuro", oscuro
    ])


def gdocs_crear_y_vincular(doc=None):
    d = _doc_activo(doc)
    if d is None:
        return "Error: sin documento Writer activo."
    gd = _importar_modulo_local("gdocs_sync")
    if gd is None:
        return "Error: falta gdocs_sync.py"
    if not gd.cargar_token():
        gdocs_abrir_gestor(d)
        return "Conecta tu cuenta de Google en el gestor."
    if _CONTADOR_ESTADO.get("gdocs_sync_en_curso"):
        return "Sincronización ya en curso."
    _CONTADOR_ESTADO["gdocs_sync_en_curso"] = True
    try:
        clave = _clave_doc_gdocs(d)
        titulo = re.sub(r"\.(odt|docx|md)$", "", str(getattr(d, "Title", "") or "Sin título"), flags=re.I)
        docx_bytes = _exportar_docx_limpio_bytes(d)
        sha_cont = _sha256_contenido_doc(d)
    except Exception:
        _CONTADOR_ESTADO["gdocs_sync_en_curso"] = False
        raise
    _CONTADOR_ESTADO["gdocs_estado_override"] = "sincronizando"
    esc = _CONTADOR_ESTADO.get("listener")
    if esc is not None:
        esc._emitir_seguro()

    def _hilo():
        try:
            creado = gd.crear_google_doc_desde_docx(titulo, docx_bytes)
            vin = {
                "local_path": clave if not clave.startswith("untitled:") else "",
                "doc_id": creado["id"],
                "doc_title": creado.get("name") or titulo,
                "doc_url": creado.get("webViewLink") or f"https://docs.google.com/document/d/{creado['id']}/edit",
                "auto_sync": True,
                "last_remote_mtime": str(creado.get("modifiedTime") or ""),
                "last_local_sha256": sha_cont,
                "last_sync_iso": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                "last_status": "sincronizado",
                "last_error": "",
            }
            gd.guardar_vinculo(clave, vin)
            _emitir_resp_hud({"ok": True, "mensaje": f"☁ Vinculado: {vin['doc_title']}"})
        except Exception as exc:
            _emitir_resp_hud({"ok": False, "mensaje": "☁ Error: " + str(exc)[:40]})
        finally:
            _CONTADOR_ESTADO["gdocs_sync_en_curso"] = False
            _CONTADOR_ESTADO["gdocs_estado_override"] = None
            _despachar_en_principal(lambda: _CONTADOR_ESTADO.get("listener") and _CONTADOR_ESTADO["listener"]._emitir_seguro())

    _threading_contador.Thread(target=_hilo, daemon=True).start()
    return "Creando Google Doc y vinculando…"


def gdocs_sincronizar_doc(doc=None, forzar_direccion="", motivo="manual"):
    d = _doc_activo(doc)
    if d is None:
        return "Error: sin documento Writer activo."
    gd = _importar_modulo_local("gdocs_sync")
    if gd is None:
        return "Error: falta gdocs_sync.py"
    if not gd.cargar_token():
        if motivo == "manual":
            gdocs_abrir_gestor(d)
        return "Conecta tu cuenta de Google en el gestor."
    if gd.requiere_reconexion():
        # F0.2: sin red ni reintentos hasta que el usuario pulse «Reconectar».
        if motivo == "manual":
            gdocs_abrir_gestor(d)
        return gd.MENSAJE_RECONECTAR
    clave = _clave_doc_gdocs(d)
    vin = gd.obtener_vinculo(clave)
    if not vin or not vin.get("doc_id"):
        if motivo == "manual":
            return gdocs_crear_y_vincular(d)
        return "Documento sin vincular."
    if _CONTADOR_ESTADO.get("gdocs_sync_en_curso"):
        return "Sincronización ya en curso."

    titulo = re.sub(r"\.(odt|docx|md)$", "", str(getattr(d, "Title", "") or "Sin título"), flags=re.I)
    docx_bytes = _exportar_docx_limpio_bytes(d)
    sha_cont = _sha256_contenido_doc(d)
    _CONTADOR_ESTADO["gdocs_sync_en_curso"] = True
    _CONTADOR_ESTADO["gdocs_estado_override"] = "sincronizando"
    esc = _CONTADOR_ESTADO.get("listener")
    if esc is not None:
        esc._emitir_seguro()

    # F0.5: el sondeo y el guardado automático nunca reemplazan un archivo en disco;
    # una bajada manual pregunta antes (salvo que ya se eligió «Google» en el conflicto).
    modo_bajada = gd.clasificar_bajada(clave, motivo)
    if modo_bajada == "confirmar" and (forzar_direccion or "").lower() == "pull":
        modo_bajada = "aplicar"

    def _hilo():
        try:
            res = gd.sincronizar_documento_datos(
                clave, titulo, docx_bytes, local_content_sha256=sha_cont, forzar_direccion=forzar_direccion,
                bajada_permitida=(modo_bajada != "pendiente"),
            )
            est = res.get("estado")
            if est == "pull":
                def _aplicar():
                    if modo_bajada == "confirmar" and not _confirmar_bajada_gdocs(d):
                        gd.marcar_bajada_pendiente(clave)
                        _emitir_resp_hud({"ok": True, "mensaje": "☁ Bajada en espera: tu archivo no se tocó."})
                    else:
                        msg = _aplicar_pull_en_doc(d, clave, res)
                        _emitir_resp_hud({"ok": True, "mensaje": "☁ " + msg})
                    if _CONTADOR_ESTADO.get("listener"):
                        _CONTADOR_ESTADO["listener"]._emitir_seguro()
                _despachar_en_principal(_aplicar)
            elif est == "reconectar":
                _emitir_resp_hud({"ok": False, "mensaje": "☁ Reconecta tu cuenta de Google"})
                if motivo == "manual":
                    _despachar_en_principal(lambda: gdocs_abrir_gestor(d))
            elif est == "conflicto":
                _emitir_resp_hud({"ok": False, "mensaje": "☁ Conflicto: elige versión"})
                _despachar_en_principal(lambda: gdocs_abrir_gestor(d, modo="conflicto"))
            else:
                if motivo == "manual" or not res.get("ok"):
                    pref = "☁ " if res.get("ok") else "☁ Error: "
                    _emitir_resp_hud({"ok": bool(res.get("ok")), "mensaje": pref + str(res.get("mensaje") or "")})
        except Exception as exc:
            _emitir_resp_hud({"ok": False, "mensaje": "☁ Error: " + str(exc)[:40]})
        finally:
            _CONTADOR_ESTADO["gdocs_sync_en_curso"] = False
            _CONTADOR_ESTADO["gdocs_estado_override"] = None
            _despachar_en_principal(lambda: _CONTADOR_ESTADO.get("listener") and _CONTADOR_ESTADO["listener"]._emitir_seguro())

    _threading_contador.Thread(target=_hilo, daemon=True).start()
    return "Sincronizando con Google Docs…"


def gdocs_abrir_en_writer(doc_id, doc_title="", doc_url=""):
    gd = _importar_modulo_local("gdocs_sync")
    if gd is None:
        return "Error: falta gdocs_sync.py"
    if not gd.cargar_token():
        return "Error: conecta tu cuenta de Google primero."
    if gd.requiere_reconexion():
        return "Error: " + gd.MENSAJE_RECONECTAR
    try:
        meta = gd.obtener_metadatos_doc(doc_id)
        raw_docx = gd.descargar_google_doc_como(doc_id, formato="docx")
    except Exception as exc:
        return "Error: " + gd.mensaje_error_amigable(exc)
    links_cfg = gd.cargar_links().get("settings") or {}
    carpeta = links_cfg.get("local_docs_dir") or os.path.join(os.path.expanduser("~"), "Documents", "Google Docs")
    os.makedirs(carpeta, exist_ok=True)
    nombre = re.sub(r'[\\/:*?"<>|]+', "-", str(meta.get("name") or doc_title or doc_id)).strip() or doc_id
    destino_odt = os.path.join(carpeta, nombre + ".odt")
    if os.path.isfile(destino_odt):
        # Nunca se pierde texto: si ya hay un archivo con ese nombre, primero se respalda.
        gd.respaldar_archivo_local(destino_odt)
    tmp_dir = tempfile.mkdtemp(prefix="aq-open-gd-")
    tmp_docx = os.path.join(tmp_dir, "in.docx")
    copia = None
    try:
        with open(tmp_docx, "wb") as f:
            f.write(raw_docx)
        desk = _servicio("com.sun.star.frame.Desktop")
        copia = desk.loadComponentFromURL(uno.systemPathToFileUrl(tmp_docx), "_blank", 0, (_pv("Hidden", True),))
        copia.storeToURL(uno.systemPathToFileUrl(destino_odt), (_pv("FilterName", "writer8"), _pv("Overwrite", True)))
        copia.close(True)
        copia = None
    finally:
        if copia is not None:
            try:
                copia.close(True)
            except Exception:
                pass
        try:
            import shutil as _sh
            _sh.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass

    doc_nuevo = _servicio("com.sun.star.frame.Desktop").loadComponentFromURL(
        uno.systemPathToFileUrl(destino_odt), "_blank", 0, ()
    )
    sha_cont = _sha256_contenido_doc(doc_nuevo)
    gd.guardar_vinculo(destino_odt, {
        "local_path": destino_odt,
        "doc_id": doc_id,
        "doc_title": meta.get("name") or doc_title or nombre,
        "doc_url": meta.get("webViewLink") or doc_url or f"https://docs.google.com/document/d/{doc_id}/edit",
        "auto_sync": True,
        "last_remote_mtime": str(meta.get("modifiedTime") or ""),
        "last_local_sha256": sha_cont,
        "last_sync_iso": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "last_status": "sincronizado",
        "last_error": "",
    })
    return f"Abierto desde Google Docs: {nombre}.odt"


class _PollerGoogleDocs:
    def __init__(self):
        self._stop = _threading_contador.Event()
        self._hilo = None

    def iniciar(self):
        if self._hilo is not None:
            return
        self._hilo = _threading_contador.Thread(target=self._bucle, daemon=True)
        self._hilo.start()

    def detener(self):
        self._stop.set()

    def _bucle(self):
        while not self._stop.wait(60.0):
            try:
                if _CONTADOR_ESTADO.get("gdocs_sync_en_curso"):
                    continue
                d = _CONTADOR_ESTADO.get("doc")
                if d is None:
                    continue
                gd = _importar_modulo_local("gdocs_sync")
                if gd is None or not gd.cargar_token():
                    continue
                if gd.requiere_reconexion():
                    # F0.2: token rechazado → el sondeo no llama a Google hasta «Reconectar».
                    continue
                cfg = gd.cargar_links().get("settings") or {}
                if not bool(cfg.get("auto_sync_on_save", True)):
                    continue
                clave = _clave_doc_gdocs(d)
                vin = gd.obtener_vinculo(clave)
                if not vin or not vin.get("doc_id") or not bool(vin.get("auto_sync", True)):
                    continue
                if str(vin.get("last_status") or "") == "pendiente":
                    # F0.5: ya avisado; espera a que el usuario dispare la bajada.
                    continue
                try:
                    meta = gd.obtener_metadatos_doc(vin["doc_id"])
                except gd.ReconexionRequerida:
                    _despachar_en_principal(lambda: _CONTADOR_ESTADO.get("listener") and _CONTADOR_ESTADO["listener"]._emitir_seguro())
                    continue
                rmt = str(meta.get("modifiedTime") or "")
                if rmt and rmt != str(vin.get("last_remote_mtime") or ""):
                    _despachar_en_principal(lambda doc_ref=d: gdocs_sincronizar_doc(doc_ref, motivo="poller"))
            except Exception:
                pass


def _iniciar_poller_gdocs():
    p = _CONTADOR_ESTADO.get("gdocs_poller")
    if p is None:
        p = _PollerGoogleDocs()
        p.iniciar()
        _CONTADOR_ESTADO["gdocs_poller"] = p


def _detener_poller_gdocs():
    p = _CONTADOR_ESTADO.get("gdocs_poller")
    if p is not None:
        try:
            p.detener()
        except Exception:
            pass
        _CONTADOR_ESTADO["gdocs_poller"] = None


class _CallbackUNO(*_CALLBACK_BASES):
    def __init__(self, fn):
        self.fn = fn

    def notify(self, data):
        try:
            self.fn()
        except Exception:
            pass


class _PuenteComandos:
    """Vigila aquarius-cmd.json y despacha comandos al hilo principal de Writer vía AsyncCallback."""

    def __init__(self, ruta_cmd, ruta_resp):
        self.ruta_cmd = ruta_cmd
        self.ruta_resp = ruta_resp
        self._stop = _threading_contador.Event()
        self._hilo = None
        self._ultimo_nonce = None

    def iniciar(self):
        if self._hilo is not None:
            return
        self._hilo = _threading_contador.Thread(target=self._bucle, daemon=True)
        self._hilo.start()

    def detener(self):
        self._stop.set()

    def _bucle(self):
        while not self._stop.is_set():
            try:
                if self.ruta_cmd and os.path.exists(self.ruta_cmd):
                    with open(self.ruta_cmd, encoding="utf-8") as f:
                        cmd = json.load(f)
                    nonce = str(cmd.get("nonce") or "")
                    if nonce and nonce != self._ultimo_nonce:
                        self._ultimo_nonce = nonce
                        try:
                            os.remove(self.ruta_cmd)
                        except Exception:
                            pass
                        self._despachar(cmd)
            except Exception:
                pass
            self._stop.wait(0.15)

    def _despachar(self, cmd):
        def _ejecutar():
            if str(cmd.get("accion") or "").startswith("gdocs_"):
                _CONTADOR_ESTADO["gdocs_op_id_actual"] = cmd.get("op_id")
            res = _marcar_respuesta_cmd(cmd, self._procesar_cmd(cmd))
            try:
                hp = _importar_modulo_local("herramientas_prosa")
                if hp and self.ruta_resp:
                    hp._atomico_escribir_json(self.ruta_resp, res)
            except Exception:
                pass

        try:
            ac = _servicio("com.sun.star.awt.AsyncCallback")
            ac.addCallback(_CallbackUNO(_ejecutar), None)
        except Exception:
            _ejecutar()

    def _procesar_cmd(self, cmd):
        accion = str(cmd.get("accion") or "")
        doc = _doc_activo()
        ddir = os.path.dirname(os.path.abspath(self.ruta_cmd)) if self.ruta_cmd else _datos_dir_actual()
        try:
            if accion == "cambiar_espacio":
                r = cambiar_espacio_trabajo(doc, cmd.get("espacio", "word"), ddir)
                return r if isinstance(r, dict) else {"ok": True, "mensaje": str(r)}
            if accion == "cambiar_tema":
                r = cambiar_tema_powerhouse(doc, cmd.get("tema_id", "word_gris_oscuro"), ddir)
                return r if isinstance(r, dict) else {"ok": True, "mensaje": str(r)}
            if accion == "abrir_estudio_visual":
                msg = abrir_estudio_visual(doc, ddir)
                return {"ok": not msg.startswith("Error"), "mensaje": msg}
            if accion == "abrir_auditor_prosa":
                msg = abrir_auditor_prosa(doc, ddir)
                return {"ok": not msg.startswith("Error"), "mensaje": msg}
            if accion == "reanalizar_prosa":
                ruta_d = cmd.get("ruta_datos") or os.path.join(ddir, "auditor-datos.json")
                r = _analizar_para_auditor_json(doc, ruta_d)
                return {"ok": not isinstance(r, str), "mensaje": r if isinstance(r, str) else "Análisis actualizado."}
            if accion == "ir_a_hallazgo":
                msg = ir_a_hallazgo_doc(doc, cmd.get("parrafo", 0), cmd.get("inicio", 0), cmd.get("fin", 0))
                return {"ok": msg == "OK", "mensaje": msg}
            if accion == "pulir_dialogos":
                msg = pulir_dialogos_doc(doc, cmd.get("estilo", ""))
                return {"ok": not msg.startswith("Error"), "mensaje": msg}
            if accion == "restablecer_tinta":
                msg = restablecer_tinta_automatica(doc)
                return {"ok": True, "mensaje": msg}
            if accion == "leer_en_voz_toggle":
                msg = leer_en_voz_toggle(doc)
                return {"ok": not msg.startswith("Error"), "mensaje": msg}
            if accion == "sprint_toggle":
                prov = _servicio("com.sun.star.script.provider.MasterScriptProviderFactory").createScriptProvider("")
                prov.getScript("vnd.sun.star.script:Escritura.Escritura.SprintDeEscritura?language=Basic&location=application").invoke((), (), ())
                return {"ok": True, "mensaje": "Sprint alternado."}
            if accion == "sprint_iniciar":
                msg = iniciar_sprint_completo(
                    doc, meta_min=int(cmd.get("meta_min", 25) or 0),
                    meta_palabras=int(cmd.get("meta_palabras", 0) or 0), carpeta_datos=ddir,
                )
                return {"ok": not msg.startswith("Error"), "mensaje": msg}
            if accion == "sprint_pausar":
                msg = pausar_reanudar_sprint()
                return {"ok": True, "mensaje": msg}
            if accion == "sprint_terminar":
                msg = finalizar_sprint_completo(auto=False, carpeta_datos=ddir)
                return {"ok": True, "mensaje": msg}
            if accion == "sprint_cancelar":
                msg = cancelar_sprint_completo()
                return {"ok": True, "mensaje": msg}
            if accion == "sprint_estadisticas":
                prov = _servicio("com.sun.star.script.provider.MasterScriptProviderFactory").createScriptProvider("")
                prov.getScript("vnd.sun.star.script:Escritura.Escritura.EstadisticasSprints?language=Basic&location=application").invoke((), (), ())
                return {"ok": True, "mensaje": "Estadísticas mostradas."}
            if accion == "sprint_panel_calc":
                generar_panel_calc_sprints(ddir, True)
                return {"ok": True, "mensaje": "Panel de estadísticas abierto."}
            if accion == "ocultar_hud":
                _CONTADOR_ESTADO["oculto_manual"] = True
                detener_contador()
                return {"ok": True, "mensaje": "HUD oculto."}
            if accion == "gdocs_abrir_gestor":
                msg = gdocs_abrir_gestor(doc, modo=cmd.get("modo", "gestor"))
                return {"ok": not msg.startswith("Error"), "mensaje": "Abriendo Google Docs Sync…"}
            if accion == "gdocs_sincronizar_ahora":
                msg = gdocs_sincronizar_doc(doc, forzar_direccion=cmd.get("direccion", ""), motivo="manual")
                return {"ok": not msg.startswith("Error"), "mensaje": msg}
            if accion == "gdocs_vincular_nuevo":
                msg = gdocs_crear_y_vincular(doc)
                return {"ok": not msg.startswith("Error"), "mensaje": msg}
            if accion == "gdocs_vincular_existente":
                gd = _importar_modulo_local("gdocs_sync")
                if gd is None:
                    return {"ok": False, "mensaje": "Falta gdocs_sync.py"}
                clave = _clave_doc_gdocs(doc)
                gd.guardar_vinculo(clave, {
                    "local_path": clave if not clave.startswith("untitled:") else "",
                    "doc_id": cmd.get("doc_id", ""),
                    "doc_title": cmd.get("doc_title", ""),
                    "doc_url": cmd.get("doc_url", ""),
                    "auto_sync": True,
                    "last_remote_mtime": "",
                    "last_local_sha256": "",
                    "last_status": "vinculado",
                })
                msg = gdocs_sincronizar_doc(doc, forzar_direccion="push", motivo="manual")
                return {"ok": True, "mensaje": msg}
            if accion == "gdocs_abrir_en_writer":
                msg = gdocs_abrir_en_writer(cmd.get("doc_id", ""), cmd.get("doc_title", ""), cmd.get("doc_url", ""))
                return {"ok": not msg.startswith("Error"), "mensaje": msg}
            if accion == "gdocs_toggle_autosync":
                gd = _importar_modulo_local("gdocs_sync")
                if gd is not None:
                    val = bool(cmd.get("valor", True))
                    gd.actualizar_config_sync({"auto_sync_on_save": val})
                    clave = _clave_doc_gdocs(doc)
                    vin = gd.obtener_vinculo(clave)
                    if vin:
                        vin["auto_sync"] = val
                        gd.guardar_vinculo(clave, vin)
                    esc_c = _CONTADOR_ESTADO.get("listener")
                    if esc_c is not None:
                        esc_c._emitir_seguro()
                    return {"ok": True, "mensaje": "Auto-sync " + ("activado" if val else "pausado")}
                return {"ok": False, "mensaje": "Falta gdocs_sync.py"}
            if accion == "gdocs_abrir_web":
                gd = _importar_modulo_local("gdocs_sync")
                vin = gd.obtener_vinculo(_clave_doc_gdocs(doc)) if gd else None
                url = (vin or {}).get("doc_url") or "https://docs.google.com"
                import webbrowser as _wb
                _wb.open(url)
                return {"ok": True, "mensaje": "Abriendo Google Docs…"}
            if accion == "gdocs_resolver_conflicto":
                msg = gdocs_sincronizar_doc(doc, forzar_direccion=cmd.get("direccion", "push"), motivo="manual")
                return {"ok": not msg.startswith("Error"), "mensaje": msg}
            if accion == "gdocs_refrescar_estado":
                esc_c = _CONTADOR_ESTADO.get("listener")
                if esc_c is not None:
                    esc_c._emitir_seguro()
                return {"ok": True, "mensaje": "Estado actualizado."}
            if accion == "guardar_snapshot":
                msg = guardar_snapshot_doc(doc, ddir, nota=cmd.get("nota", ""), abrir_diff=bool(cmd.get("abrir_diff", True)))
                return {"ok": not msg.startswith("Error"), "mensaje": msg}
            if accion == "exportar_limpio":
                msg = exportar_editorial_doc(doc, formato=cmd.get("formato", "ao3_html"))
                return {"ok": not msg.startswith("Error"), "mensaje": msg}
            if accion == "aplicar_geometria_pagina":
                msg = aplicar_geometria_pagina(doc, cmd.get("preset_id", "manuscrito_editorial"))
                return {"ok": not msg.startswith("Error"), "mensaje": msg}
            if accion == "aplicar_preferencias":
                msg = _aplicar_preferencias_vivo(doc, cmd)
                return {"ok": True, "mensaje": msg}
            if accion == "aplicar_estudio":
                est = cmd.get("estado") or {}
                udir = _user_dir_actual()
                ug = _importar_modulo_local("ui_guard")
                et = _importar_modulo_local("estudio_temas")
                if ug and udir:
                    prev = ug.cargar_estado_workspace(udir)
                    ug.escribir_estado_workspace(udir, est)
                    _aplicar_preferencias_vivo(doc, est)
                    if est.get("workspace") != prev.get("workspace"):
                        return recarga_segura_perfil(udir)
                    if est.get("theme") != prev.get("theme"):
                        return cambiar_tema_powerhouse(doc, est.get("theme"), ddir)
                    if et is not None:
                        tema_prev = et.resolver_tema(prev.get("theme", "word_gris_oscuro"))
                        tema_nuevo = et.resolver_tema(est.get("theme") or prev.get("theme", "word_gris_oscuro"))
                        if et.apariencia_efectiva(prev, tema_prev) != et.apariencia_efectiva(est, tema_nuevo):
                            return recarga_segura_perfil(udir)
                        if et.icono_efectivo(prev, tema_prev) != et.icono_efectivo(est, tema_nuevo):
                            return cambiar_tema_powerhouse(doc, est.get("theme") or prev.get("theme", "word_gris_oscuro"), ddir)
                return {"ok": True, "mensaje": "Estudio aplicado."}
            return {"ok": False, "mensaje": f"Acción desconocida: {accion}"}
        except Exception as e:
            return {"ok": False, "mensaje": f"Error en {accion}: {e}"}


g_exportedScripts = (
    abrir_markdown_obsidian,
    exportar_markdown_obsidian,
    origen_obsidian_de,
    normalizar_tipografia_doc,
    analizar_prosa_doc,
    insertar_separador_escena,
    iniciar_monitor_sprint,
    detener_monitor_sprint,
    monitor_sprint_activo,
    fijar_meta_diaria,
    resumen_estadisticas_sprints,
    generar_panel_calc_sprints,
    limpiar_colores_tema_doc,
    adaptar_estilos_abiertos_a_tema,
    exportar_epub_limpio,
    revisar_tesis_unfv,
    cambiar_fuente_cuerpo,
    fuentes_disponibles,
    lista_tipografias,
    indice_inflesz,
    leer_en_voz,
    alternar_columna_centrada,
    cortar_a_descartes,
    registrar_cierre_sprint,
    iniciar_contador,
    detener_contador,
    contador_activo,
    retarget_contador,
    abrir_paleta_comandos,
    abrir_estudio_visual,
    abrir_auditor_prosa,
    ir_a_hallazgo_doc,
    pulir_dialogos_doc,
    leer_en_voz_toggle,
    guardar_snapshot_doc,
    exportar_editorial_doc,
    aplicar_geometria_pagina,
    cambiar_espacio_trabajo,
    cambiar_tema_powerhouse,
    iniciar_sprint_completo,
    pausar_reanudar_sprint,
    finalizar_sprint_completo,
    cancelar_sprint_completo,
    sprint_estado_json,
    evento_vista_creada,
    evento_foco_vista,
    evento_documento_guardado,
    gdocs_abrir_gestor,
    gdocs_crear_y_vincular,
    gdocs_sincronizar_doc,
)
