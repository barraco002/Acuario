# -*- coding: utf-8 -*-
"""Motor editorial puro para LibreOffice-Aquarius Powerhouse.

100% biblioteca estándar (sin dependencias de UNO ni Tkinter) para poder probarse en CI
y usarse tanto desde motor_escritura.py como desde scripts externos:
  1. Auditor de Prosa no destructivo (ecos léxicos, adverbios en -mente, muletillas,
     párrafos largos, ritmo oracional y comillas/diálogos desbalanceados).
  2. Pulidor de diálogos configurable (raya española —, angulares «», inglesas “”).
  3. Controlador TTS local asíncrono (Windows SAPI/OneCore vía PowerShell, Play/Stop).
  4. Snapshots locales por documento con cálculo de diff unificado.
  5. Exportador limpio (HTML semántico estilo AO3 y Markdown limpio).
  6. Telemetría local de sesiones de escritura en JSONL.
"""
import datetime
import difflib
import hashlib
import html
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import unicodedata

STOPWORDS_ES = {
    "a", "acá", "ahí", "al", "algo", "algún", "alguna", "algunas", "alguno", "algunos",
    "allá", "allí", "ante", "antes", "aquel", "aquella", "aquellas", "aquello", "aquellos",
    "aquí", "así", "aun", "aún", "aunque", "bajo", "bastante", "bien", "cabe", "cada",
    "casi", "como", "cómo", "con", "conmigo", "consigo", "contigo", "contra", "cual",
    "cuales", "cuando", "cuándo", "cuanto", "cuánto", "de", "del", "desde", "después",
    "detrás", "donde", "dónde", "durante", "e", "el", "él", "ella", "ellas", "ello",
    "ellos", "en", "encima", "entonces", "entre", "era", "eramos", "eran", "eras", "eres",
    "es", "esa", "esas", "ese", "eso", "esos", "esta", "está", "estaba", "estaban",
    "estado", "estamos", "están", "estar", "estas", "estás", "este", "esto", "estos",
    "estoy", "estuvo", "fue", "fueron", "fui", "fuimos", "ha", "había", "habían",
    "haber", "habrá", "hace", "hacen", "hacer", "hacia", "han", "hasta", "hay", "haya",
    "he", "hemos", "hubo", "la", "las", "le", "les", "lo", "los", "luego", "más", "me",
    "mediante", "menos", "mi", "mí", "mía", "mientras", "mio", "mío", "mis", "misma",
    "mismo", "mismos", "mucho", "muchos", "muy", "nada", "nadie", "ni", "ningún",
    "ninguna", "ninguno", "no", "nos", "nosotras", "nosotros", "nuestra", "nuestras",
    "nuestro", "nuestros", "nunca", "o", "os", "otra", "otras", "otro", "otros", "para",
    "pero", "poca", "pocas", "poco", "pocos", "poder", "por", "porque", "porqué", "pues",
    "que", "qué", "quien", "quién", "quienes", "se", "sea", "según", "ser", "será",
    "si", "sí", "sido", "siempre", "sin", "sino", "sobre", "sois", "solamente", "solo",
    "sólo", "somos", "son", "soy", "su", "sus", "suya", "suyas", "suyo", "suyos", "tal",
    "también", "tampoco", "tan", "tanto", "te", "tendrá", "tengo", "ti", "tiene",
    "tienen", "toda", "todas", "todavía", "todo", "todos", "tras", "tú", "tu", "tus",
    "tuvo", "un", "una", "unas", "uno", "unos", "usted", "ustedes", "va", "vamos", "van",
    "varias", "varios", "veces", "vez", "vos", "vosotras", "vosotros", "voy", "y", "ya", "yo",
}

NO_ADVERBIOS_MENTE = {
    "mente", "demente", "vehemente", "clemente", "inclemente", "simiente", "tormenta",
    "fomento", "momento", "lamento", "elemento", "documento", "argumento", "instrumento",
    "pavimento", "reglamento", "fragmento", "segmento", "monumento", "testamento",
    "experimento", "campamento", "pensamiento", "sentimiento", "movimiento", "conocimiento",
    "nacimiento", "crecimiento", "sufrimiento", "fundamento", "alimento", "suplemento",
    "complemento", "tratamiento", "comportamiento", "departamento", "apartamento",
    "equipamiento", "entrenamiento", "funcionamiento", "acontecimiento", "establecimiento",
    "reconocimiento", "mantenimiento", "procedimiento", "rendimiento", "entendimiento",
    "cumplimiento", "descubrimiento", "consentimiento", "presentimiento", "arrepentimiento",
    "resentimiento", "sarmiento", "cimiento", "unguento", "ungüento", "alojamiento",
    "desplazamiento", "enfrentamiento", "levantamiento", "razonamiento",
}

MULETILLAS_DEFECTO = [
    "realmente",
    "básicamente",
    "literalmente",
    "de repente",
    "en realidad",
    "de hecho",
    "sin embargo",
    "algo así",
    "un poco",
    "por así decirlo",
    "es decir",
    "o sea",
    "de alguna manera",
    "en cierto modo",
]

_RE_PALABRA_POS = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+")
_RE_ORACION = re.compile(r"[^.!?…]+(?:[.!?…]+|$)")
_RE_NRO_LEGAL = re.compile(r"\bN(?:\.\s*[°º]|[°º])[ \t]*(?=\d)")


def _quitar_tildes(s):
    nf = unicodedata.normalize("NFD", s.lower())
    return "".join(ch for ch in nf if unicodedata.category(ch) != "Mn")


def _atomico_escribir_texto(ruta, contenido):
    os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(contenido)
    os.replace(tmp, ruta)


def _atomico_escribir_json(ruta, obj):
    _atomico_escribir_texto(ruta, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


# ------------------------------------------------------------------ 1. Auditor de Prosa

def _comprobar_balance_parrafo(texto, p_idx):
    hallazgos = []
    # Pares asimétricos
    pares = [
        ("«", "»", "comillas angulares («»)"),
        ("“", "”", "comillas inglesas (“”)"),
        ("¿", "?", "signos de interrogación (¿?)"),
        ("¡", "!", "signos de admiración (¡!)"),
    ]
    for aper, cier, nombre in pares:
        n_a = texto.count(aper)
        n_c = texto.count(cier)
        if n_a != n_c:
            pos = texto.find(aper) if n_a > n_c else texto.find(cier)
            hallazgos.append({
                "categoria": "comillas",
                "severidad": "alta",
                "parrafo": p_idx,
                "inicio": max(0, pos),
                "fin": max(0, pos) + 1,
                "fragmento": texto[:70].strip(),
                "mensaje": f"Posible desbalance en {nombre}: {n_a} apertura(s) vs {n_c} cierre(s).",
            })
    # Comillas rectas (excluyendo pulgadas tipo 12")
    rectas = [m.start() for m in re.finditer(r'(?<!\d)"', texto)]
    if len(rectas) % 2 == 1:
        hallazgos.append({
            "categoria": "comillas",
            "severidad": "alta",
            "parrafo": p_idx,
            "inicio": rectas[-1],
            "fin": rectas[-1] + 1,
            "fragmento": texto[max(0, rectas[-1] - 20):rectas[-1] + 25].strip(),
            "mensaje": "Comilla recta (\") sin cerrar.",
        })
    # Rayas de inciso internas: si un párrafo empieza con raya de parlamento y tiene rayas internas
    # impares que no cierran al final (ej. —Hola —dijo sin cerrar antes de seguir con el diálogo)
    s_strip = texto.lstrip()
    if "—" in s_strip:
        rayas_pos = [m.start() for m in re.finditer("—", texto)]
        if s_strip.startswith("—") and len(rayas_pos) >= 3:
            internas = rayas_pos[1:]
            # Un inciso cerrado antes de continuar tiene cantidad par de rayas internas, o 1 si cierra con punto final
            if len(internas) % 2 == 1:
                cola = texto[internas[-1] + 1:].strip()
                # Si tras la última raya hay coma o punto sin nueva oración narrativa, suele ser cierre normal;
                # si continúa texto con otro verbo/oración tras coma o punto y seguido, avisar como posible inciso sin cerrar.
                if ". " in cola and len(internas) > 1:
                    hallazgos.append({
                        "categoria": "comillas",
                        "severidad": "media",
                        "parrafo": p_idx,
                        "inicio": internas[-1],
                        "fin": internas[-1] + 1,
                        "fragmento": texto[max(0, internas[-1] - 18):internas[-1] + 30].strip(),
                        "mensaje": "Revisar cierre de inciso con raya (—).",
                    })
    return hallazgos


def auditar_prosa_detallada(parrafos, ventana_eco=35, umbral_parrafo=120, muletillas=None):
    """Analiza prosa de forma no destructiva y devuelve resumen + hallazgos navegables."""
    if isinstance(parrafos, str):
        lista_p = parrafos.splitlines()
    else:
        lista_p = [str(p or "") for p in (parrafos or [])]

    lista_mul = [m.strip().lower() for m in (muletillas if muletillas is not None else MULETILLAS_DEFECTO) if m and m.strip()]

    hallazgos = []
    ultimas_palabras = {}  # lema -> (idx_global, p_idx, inicio, fin, original)
    idx_global = 0
    total_palabras = 0
    total_mente = 0
    longs_oracion = []

    for p_idx, p_txt in enumerate(lista_p):
        if not p_txt.strip():
            continue

        # 1) Palabras, ecos, -mente
        p_palabras = list(_RE_PALABRA_POS.finditer(p_txt))
        n_pal_p = len(p_palabras)
        total_palabras += n_pal_p

        for m in p_palabras:
            orig = m.group(0)
            low = orig.lower()
            norm = _quitar_tildes(low)

            # -mente
            if low.endswith("mente") and len(low) > 6 and norm not in NO_ADVERBIOS_MENTE:
                total_mente += 1
                hallazgos.append({
                    "categoria": "adverbio_mente",
                    "severidad": "baja",
                    "parrafo": p_idx,
                    "inicio": m.start(),
                    "fin": m.end(),
                    "fragmento": orig,
                    "mensaje": f"Adverbio en -mente: «{orig}».",
                })

            # Eco léxico (palabras significativas >= 4 letras, no stopwords)
            if len(norm) >= 4 and norm not in STOPWORDS_ES:
                prev = ultimas_palabras.get(norm)
                if prev is not None:
                    dist = idx_global - prev[0]
                    if 0 < dist <= int(ventana_eco):
                        hallazgos.append({
                            "categoria": "eco",
                            "severidad": "media",
                            "parrafo": p_idx,
                            "inicio": m.start(),
                            "fin": m.end(),
                            "fragmento": orig,
                            "mensaje": f"Eco léxico: «{orig}» repetida a {dist} palabra(s) de distancia.",
                        })
                ultimas_palabras[norm] = (idx_global, p_idx, m.start(), m.end(), orig)

            idx_global += 1

        # 2) Muletillas
        for mul in lista_mul:
            pat = re.compile(r"(?<!\w)" + re.escape(mul) + r"(?!\w)", re.IGNORECASE)
            for m in pat.finditer(p_txt):
                hallazgos.append({
                    "categoria": "muletilla",
                    "severidad": "media",
                    "parrafo": p_idx,
                    "inicio": m.start(),
                    "fin": m.end(),
                    "fragmento": m.group(0),
                    "mensaje": f"Muletilla frecuente: «{m.group(0)}».",
                })

        # 3) Párrafo demasiado largo
        if n_pal_p > int(umbral_parrafo):
            hallazgos.append({
                "categoria": "parrafo_largo",
                "severidad": "media",
                "parrafo": p_idx,
                "inicio": 0,
                "fin": min(len(p_txt), 40),
                "fragmento": p_txt[:60].strip() + ("…" if len(p_txt) > 60 else ""),
                "mensaje": f"Párrafo largo: {n_pal_p} palabras (umbral: {umbral_parrafo}).",
            })

        # 4) Comillas y diálogos desbalanceados
        hallazgos.extend(_comprobar_balance_parrafo(p_txt, p_idx))

        # 5) Ritmo de oraciones
        for m_or in _RE_ORACION.finditer(p_txt):
            seg = m_or.group(0).strip()
            if not seg:
                continue
            n_or = len(_RE_PALABRA_POS.findall(seg))
            if n_or > 0:
                longs_oracion.append(n_or)

    cortas = sum(1 for n in longs_oracion if n <= 8)
    medias = sum(1 for n in longs_oracion if 9 <= n <= 20)
    largas = sum(1 for n in longs_oracion if n > 20)
    prom_or = round(sum(longs_oracion) / len(longs_oracion), 1) if longs_oracion else 0.0
    max_or = max(longs_oracion) if longs_oracion else 0
    dens_mente = round((total_mente * 100.0 / total_palabras), 2) if total_palabras else 0.0

    conteos = {
        "eco": sum(1 for h in hallazgos if h["categoria"] == "eco"),
        "adverbio_mente": sum(1 for h in hallazgos if h["categoria"] == "adverbio_mente"),
        "muletilla": sum(1 for h in hallazgos if h["categoria"] == "muletilla"),
        "parrafo_largo": sum(1 for h in hallazgos if h["categoria"] == "parrafo_largo"),
        "comillas": sum(1 for h in hallazgos if h["categoria"] == "comillas"),
    }

    return {
        "resumen": {
            "palabras": total_palabras,
            "parrafos": sum(1 for p in lista_p if p.strip()),
            "oraciones": len(longs_oracion),
            "adverbios_mente": total_mente,
            "densidad_mente_pct": dens_mente,
            "ritmo_oraciones": {
                "cortas": cortas,
                "medias": medias,
                "largas": largas,
                "promedio_palabras": prom_or,
                "max_palabras": max_or,
                "muestra": longs_oracion[:80],
            },
            "conteos": conteos,
            "total_hallazgos": len(hallazgos),
        },
        "hallazgos": hallazgos,
    }


# ------------------------------------------------------------------ 2. Pulidor de diálogos

def _espaciar_rayas_inciso(s):
    if "—" not in s:
        return s
    m_ini = re.match(r"^([ \t]*—)[ \t]*", s)
    if m_ini:
        pref = m_ini.group(1)
        cuerpo = s[m_ini.end():]
    else:
        pref = ""
        cuerpo = s

    partes = cuerpo.split("—")
    if len(partes) == 1:
        return pref + cuerpo

    res = [partes[0].rstrip(" ") if len(partes) > 1 else partes[0]]
    for idx in range(1, len(partes)):
        frag = partes[idx]
        if idx % 2 == 1:
            frag = frag.lstrip(" ")
            if idx < len(partes) - 1:
                frag = frag.rstrip(" ")
            res.append(" —" + frag)
        else:
            if frag.startswith((".", ",", ";", ":", "?", "!", "…")):
                res.append("—" + frag)
            elif frag == "":
                res.append("—")
            else:
                res.append("— " + frag.lstrip(" "))
    return pref + "".join(res)


def _aplicar_fuera_de_codigo(texto, fn):
    partes = re.split(r"(`+[^`]*`+)", texto)
    total = 0
    for k, trozo in enumerate(partes):
        if k % 2 == 0:
            nuevo, n = fn(trozo)
            partes[k] = nuevo
            total += n
    return "".join(partes), total


def normalizar_dialogos_estilo(texto, estilo="raya"):
    """Normaliza diálogos y puntuación en un párrafo según el estilo elegido:
    - 'raya': raya española RAE (—Hola —dijo—) + «» para citas + ¡! + … + N.°
    - 'angulares': comillas angulares («...») con interior “...” + … + espacios
    - 'inglesas': comillas inglesas (“...”) + … + espacios
    Protege URLs, correos, pulgadas (12\") y código inline `...`.
    """
    estilo = (estilo or "raya").strip().lower()
    if estilo not in ("raya", "angulares", "inglesas"):
        estilo = "raya"

    conteos = {
        "dialogos": 0,
        "comillas": 0,
        "puntuacion": 0,
        "espacios": 0,
        "signos_apertura": 0,
        "numero_legal": 0,
    }
    s = texto or ""
    if not s.strip():
        return s, conteos
    limpio = s.strip()
    if limpio in ("* * *", "#", "---", "***") or limpio.startswith("```"):
        return s, conteos

    protegidos = []

    def _prot(m):
        protegidos.append(m.group(0))
        return "\uE000%d\uE001" % (len(protegidos) - 1)

    s = re.sub(r"\b(?:https?://|www\.)[^\s<>\"']+", _prot, s)
    s = re.sub(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b", _prot, s)
    s, n_rang = re.subn(r"(\d)[ \t]*--[ \t]*(\d)", r"\1–\2", s)
    if n_rang:
        conteos["dialogos"] += n_rang

    if estilo == "raya":
        s_n, n1 = re.subn(r"^([ \t]*)(?:--|[-—])[ \t]*(?=\S)", r"\1—", s, count=1)
        if n1 and s_n != s:
            conteos["dialogos"] += 1
            s = s_n
        s_n = re.sub(r"(?<!-)--(?!-)", "—", s)
        if s_n != s:
            conteos["dialogos"] += 1
            s = s_n
        s_r = _espaciar_rayas_inciso(s)
        if s_r != s:
            conteos["dialogos"] += 1
            s = s_r

        def _com_raya(seg):
            if '"' not in seg:
                return seg, 0
            if any(c in seg for c in "«»“”"):
                return re.subn(r'(?<!\d)"([^"\n]{1,300})"', r"“\1”", seg)
            return re.subn(r'(?<!\d)"([^"\n]{1,300})"', r"«\1»", seg)

        s, n_c = _aplicar_fuera_de_codigo(s, _com_raya)
        conteos["comillas"] += n_c

    elif estilo == "angulares":
        def _com_ang(seg):
            tot = 0
            seg2, n_a = re.subn(r'(?<!\d)"([^"\n]{1,300})"', r"«\1»", seg)
            tot += n_a
            seg3, n_b = re.subn(r"“([^”\n]{1,300})”", r"«\1»", seg2)
            tot += n_b
            return seg3, tot

        s, n_c = _aplicar_fuera_de_codigo(s, _com_ang)
        conteos["comillas"] += n_c

    else:  # inglesas
        def _com_ing(seg):
            tot = 0
            seg2, n_a = re.subn(r'(?<!\d)"([^"\n]{1,300})"', r"“\1”", seg)
            tot += n_a
            seg3, n_b = re.subn(r"«([^»\n]{1,300})»", r"“\1”", seg2)
            tot += n_b
            return seg3, tot

        s, n_c = _aplicar_fuera_de_codigo(s, _com_ing)
        conteos["comillas"] += n_c

    # Signos de apertura exclamación
    s_n, n_ex = re.subn(r"(^|[\s—«(“])!([^!\n]{1,120}!)", r"\1¡\2", s)
    if n_ex:
        conteos["signos_apertura"] += n_ex
        s = s_n

    # Puntuación común
    s_n, n_pt = re.subn(r"([?!])\.(?!\.)", r"\1", s)
    s_n2, n_el = re.subn(r"\.{3}", "…", s_n)
    s_n2, n_espel = re.subn(r"…(?=[¿¡A-ZÁÉÍÓÚÑa-záéíóúñ])", "… ", s_n2)
    if n_pt or n_el or n_espel:
        conteos["puntuacion"] += n_pt + n_el + n_espel
        s = s_n2

    # N.° legal
    s_n, n_num = _RE_NRO_LEGAL.subn("N.°\u00a0", s)
    if n_num and s_n != s:
        conteos["numero_legal"] += n_num
        s = s_n

    # Espacios dobles conservando sangría
    m_ini = re.match(r"^[ \t]*", s)
    pref = m_ini.group(0) if m_ini else ""
    resto = s[len(pref):]
    resto_l, n_sp = re.subn(r" {2,}", " ", resto)
    resto_l = resto_l.rstrip(" ")
    if resto_l != resto:
        conteos["espacios"] += max(1, n_sp)
        s = pref + resto_l

    for idx_p, tok in enumerate(protegidos):
        s = s.replace("\uE000%d\uE001" % idx_p, tok)
    return s, conteos


# ------------------------------------------------------------------ 3. Controlador TTS local asíncrono

class ControladorTTS:
    """Reproduce texto de forma asíncrona con Windows SAPI/OneCore sin bloquear Writer."""

    def __init__(self, rate=-1):
        self.rate = int(rate)
        self._lock = threading.Lock()
        self._proc = None
        self._hilo = None
        self._activo = False
        self._temps = []

    def esta_activo(self):
        with self._lock:
            if self._proc is not None and self._proc.poll() is not None:
                self._activo = False
            return self._activo

    def estado(self):
        return "reproduciendo" if self.esta_activo() else "detenido"

    def _limpiar_temps(self):
        for r in list(self._temps):
            try:
                if os.path.exists(r):
                    os.remove(r)
            except Exception:
                pass
        self._temps = []

    def detener(self):
        with self._lock:
            proc = self._proc
            self._proc = None
            self._activo = False
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=2)
                    except Exception:
                        proc.kill()
            except Exception:
                pass
        with self._lock:
            self._limpiar_temps()
        return {"activo": False, "mensaje": "Lectura en voz alta detenida."}

    def iniciar(self, texto, simular=False):
        txt = (texto or "").strip()
        if not txt:
            return {"activo": False, "ok": False, "mensaje": "Error: no hay texto para leer."}
        self.detener()
        truncado = len(txt) > 3000
        if truncado:
            txt = txt[:3000]
        if simular:
            return {
                "activo": False,
                "ok": True,
                "simulado": True,
                "caracteres": len(txt),
                "mensaje": f"SIMULADO: lectura asíncrona de {len(txt)} caracteres con voz es-*",
            }
        fd_t, ruta_txt = tempfile.mkstemp(prefix="lo-voz-", suffix=".txt")
        os.close(fd_t)
        fd_p, ruta_ps1 = tempfile.mkstemp(prefix="lo-voz-", suffix=".ps1")
        os.close(fd_p)
        try:
            with open(ruta_txt, "w", encoding="utf-8") as f:
                f.write(txt)
            with open(ruta_ps1, "w", encoding="utf-8") as f:
                f.write("Add-Type -AssemblyName System.Speech\n")
                f.write("$s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n")
                f.write("try { $v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'es*' } | Select-Object -First 1; if ($v) { $s.SelectVoice($v.VoiceInfo.Name) } } catch {}\n")
                f.write(f"$s.Rate = {self.rate}\n")
                f.write("$s.Speak((Get-Content -Raw -Encoding UTF8 '" + ruta_txt.replace("'", "''") + "'))\n")

            proc = subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ruta_ps1],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception as e:
            for r in (ruta_txt, ruta_ps1):
                try:
                    os.remove(r)
                except Exception:
                    pass
            return {"activo": False, "ok": False, "mensaje": f"Error al iniciar lectura TTS: {e}"}

        def _esperar():
            try:
                proc.wait(timeout=600)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            with self._lock:
                if self._proc is proc:
                    self._proc = None
                    self._activo = False
                    self._limpiar_temps()

        with self._lock:
            self._proc = proc
            self._activo = True
            self._temps = [ruta_txt, ruta_ps1]
            self._hilo = threading.Thread(target=_esperar, daemon=True)
            self._hilo.start()
        return {
            "activo": True,
            "ok": True,
            "caracteres": len(txt),
            "mensaje": f"Leyendo {len(txt)} caracteres en voz alta…",
        }

    def alternar(self, texto="", simular=False):
        if self.esta_activo():
            return self.detener()
        return self.iniciar(texto, simular=simular)


# ------------------------------------------------------------------ 4. Snapshots y Diff

def _sanear_nombre_doc(nombre):
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", str(nombre or "sin_titulo")).strip(" ._")
    return s or "sin_titulo"


def guardar_snapshot(carpeta_datos, nombre_doc, texto, nota=""):
    slug = _sanear_nombre_doc(nombre_doc)
    carpeta = os.path.join(carpeta_datos, "snapshots", slug)
    os.makedirs(carpeta, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    ruta = os.path.join(carpeta, f"{ts}.json")
    n = 1
    while os.path.exists(ruta):
        ruta = os.path.join(carpeta, f"{ts}-{n}.json")
        n += 1
    palabras = len(_RE_PALABRA_POS.findall(texto or ""))
    payload = {
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "documento": nombre_doc,
        "nota": (nota or "").strip(),
        "palabras": palabras,
        "caracteres": len(texto or ""),
        "texto": texto or "",
    }
    _atomico_escribir_json(ruta, payload)
    return {"ruta": ruta, "palabras": palabras, "timestamp": payload["timestamp"]}


def listar_snapshots(carpeta_datos, nombre_doc):
    slug = _sanear_nombre_doc(nombre_doc)
    carpeta = os.path.join(carpeta_datos, "snapshots", slug)
    if not os.path.isdir(carpeta):
        return []
    salida = []
    for fn in sorted(os.listdir(carpeta), reverse=True):
        if not fn.endswith(".json"):
            continue
        ruta = os.path.join(carpeta, fn)
        try:
            with open(ruta, encoding="utf-8") as f:
                d = json.load(f)
            salida.append({
                "archivo": fn,
                "ruta": ruta,
                "timestamp": d.get("timestamp", fn),
                "nota": d.get("nota", ""),
                "palabras": d.get("palabras", 0),
                "caracteres": d.get("caracteres", 0),
            })
        except Exception:
            continue
    return salida


def leer_snapshot(ruta):
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def diff_snapshot(texto_a, texto_b, etiqueta_a="Anterior", etiqueta_b="Actual"):
    lineas_a = (texto_a or "").splitlines()
    lineas_b = (texto_b or "").splitlines()
    diff_lines = list(difflib.unified_diff(
        lineas_a, lineas_b, fromfile=etiqueta_a, tofile=etiqueta_b, lineterm=""
    ))
    agregadas = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    eliminadas = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    pal_a = len(_RE_PALABRA_POS.findall(texto_a or ""))
    pal_b = len(_RE_PALABRA_POS.findall(texto_b or ""))
    return {
        "agregadas": agregadas,
        "eliminadas": eliminadas,
        "delta_palabras": pal_b - pal_a,
        "unificado": "\n".join(diff_lines),
        "sin_cambios": len(diff_lines) == 0,
    }


# ------------------------------------------------------------------ 5. Exportador limpio (AO3 HTML / MD)

def _normalizar_bloques(bloques):
    if isinstance(bloques, str):
        out = []
        for ln in bloques.splitlines():
            st = ln.strip()
            if not st:
                continue
            if st in ("---", "***", "* * *"):
                out.append({"tipo": "hr", "runs": []})
            elif st.startswith("### "):
                out.append({"tipo": "h3", "runs": [{"texto": st[4:]}]})
            elif st.startswith("## "):
                out.append({"tipo": "h2", "runs": [{"texto": st[3:]}]})
            elif st.startswith("# "):
                out.append({"tipo": "h1", "runs": [{"texto": st[2:]}]})
            elif st.startswith("> "):
                out.append({"tipo": "quote", "runs": [{"texto": st[2:]}]})
            else:
                out.append({"tipo": "p", "runs": [{"texto": ln}]})
        return out
    return list(bloques or [])


def bloques_a_html_ao3(bloques):
    """Genera HTML limpio y semántico (AO3/Web): solo <p>, <em>, <strong>, <blockquote>, <hr />, <h2>/<h3>."""
    out = []
    for b in _normalizar_bloques(bloques):
        tipo = b.get("tipo", "p")
        if tipo == "hr":
            out.append("<hr />")
            continue
        partes = []
        for r in b.get("runs") or []:
            txt = html.escape(str(r.get("texto", "")))
            if not txt:
                continue
            if r.get("italic"):
                txt = f"<em>{txt}</em>"
            if r.get("bold"):
                txt = f"<strong>{txt}</strong>"
            if r.get("link"):
                url = html.escape(str(r["link"]), quote=True)
                txt = f'<a href="{url}">{txt}</a>'
            partes.append(txt)
        inner = "".join(partes).strip()
        if not inner:
            continue
        if tipo == "h1":
            out.append(f"<h2>{inner}</h2>")
        elif tipo in ("h2", "h3"):
            out.append(f"<{tipo}>{inner}</{tipo}>")
        elif tipo == "quote":
            out.append(f"<blockquote><p>{inner}</p></blockquote>")
        else:
            out.append(f"<p>{inner}</p>")
    return "\n\n".join(out) + ("\n" if out else "")


def bloques_a_markdown_limpio(bloques):
    """Genera Markdown limpio sin estilos de LibreOffice."""
    out = []
    for b in _normalizar_bloques(bloques):
        tipo = b.get("tipo", "p")
        if tipo == "hr":
            out.append("---")
            continue
        partes = []
        for r in b.get("runs") or []:
            txt = str(r.get("texto", ""))
            if not txt:
                continue
            if r.get("bold") and r.get("italic"):
                txt = f"***{txt}***"
            elif r.get("bold"):
                txt = f"**{txt}**"
            elif r.get("italic"):
                txt = f"*{txt}*"
            if r.get("link"):
                txt = f"[{txt}]({r['link']})"
            partes.append(txt)
        inner = "".join(partes).strip()
        if not inner:
            continue
        if tipo == "h1":
            out.append(f"# {inner}")
        elif tipo == "h2":
            out.append(f"## {inner}")
        elif tipo == "h3":
            out.append(f"### {inner}")
        elif tipo == "quote":
            out.append(f"> {inner}")
        else:
            out.append(inner)
    return "\n\n".join(out) + ("\n" if out else "")


# ------------------------------------------------------------------ 6. Telemetría local JSONL

def registrar_sesion_escritura(
    ruta_jsonl,
    documento,
    palabras_netas,
    duracion_seg,
    tipo="sesion",
    meta_palabras=0,
    fecha=None,
):
    os.makedirs(os.path.dirname(os.path.abspath(ruta_jsonl)), exist_ok=True)
    ahora = datetime.datetime.now()
    fecha_str = fecha or ahora.strftime("%Y-%m-%d")
    dur = max(0.0, float(duracion_seg or 0.0))
    pal = int(palabras_netas or 0)
    wpm = round((pal / (dur / 60.0)), 1) if dur >= 5.0 and pal > 0 else 0.0
    reg = {
        "ts": ahora.strftime("%Y-%m-%dT%H:%M:%S"),
        "fecha": fecha_str,
        "documento": str(documento or "Sin título"),
        "tipo": str(tipo or "sesion"),
        "palabras_netas": pal,
        "duracion_seg": round(dur, 1),
        "wpm": wpm,
        "meta_palabras": int(meta_palabras or 0),
    }
    with open(ruta_jsonl, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(reg, ensure_ascii=False) + "\n")
    return reg


def resumen_sesiones_hoy(ruta_jsonl, fecha=None):
    hoy = fecha or datetime.datetime.now().strftime("%Y-%m-%d")
    palabras = 0
    sesiones = 0
    duracion = 0.0
    if not ruta_jsonl or not os.path.exists(ruta_jsonl):
        return {"palabras_hoy": 0, "sesiones_hoy": 0, "minutos_hoy": 0.0}
    try:
        with open(ruta_jsonl, encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if not linea:
                    continue
                try:
                    reg = json.loads(linea)
                except Exception:
                    continue
                if reg.get("fecha") == hoy:
                    sesiones += 1
                    palabras += max(0, int(reg.get("palabras_netas", 0)))
                    duracion += max(0.0, float(reg.get("duracion_seg", 0.0)))
    except Exception:
        pass
    return {
        "palabras_hoy": palabras,
        "sesiones_hoy": sesiones,
        "minutos_hoy": round(duracion / 60.0, 1),
    }


def actualizar_progreso_hoy(estado, total_palabras, fecha=None, rebasar=False, palabras_hist=0):
    """Progreso de palabras de HOY a partir del total actual del documento.

    estado: dict persistido {"fecha", "palabras", "ultimo_total"} o None.
    - Abrir un archivo que ya tenia texto no suma nada: la primera lectura
      (rebasar=True) solo fija la base en el total actual.
    - Cada lectura suma el delta neto; borrar resta pero nunca baja de 0.
    - Al cambiar la fecha se reinicia; palabras_hist rescata lo ya escrito hoy
      cuando todavia no existe el archivo del dia.
    Devuelve (estado_nuevo, palabras_hoy).
    """
    hoy = fecha or datetime.datetime.now().strftime("%Y-%m-%d")
    total = max(0, int(total_palabras or 0))
    prev = dict(estado or {})
    tiene_total_previo = "ultimo_total" in prev
    mismo_dia = prev.get("fecha") == hoy and tiene_total_previo
    palabras_prev = (max(0, int(prev.get("palabras", 0))) if mismo_dia
                     else max(0, int(palabras_hist or 0)))

    # Un listener nuevo (abrir/reabrir o retarget) baselinea el total del archivo.
    # En cambio, si el mismo listener sigue vivo al cruzar medianoche, el primer
    # callback de hoy debe sumar el delta desde su último total de ayer; tomar el
    # total actual como base perdía la primera palabra/paste de la fecha nueva.
    if rebasar:
        delta = 0
    elif tiene_total_previo:
        delta = total - int(prev.get("ultimo_total", total))
    else:
        delta = 0
    palabras = max(0, palabras_prev + delta)
    estado_nuevo = {"version": 2, "fecha": hoy, "palabras": palabras, "ultimo_total": total}
    return (estado_nuevo, palabras)


# ------------------------------------------------------------------ Análisis incremental O(1) para manuscritos largos

class AnalizadorIncrementalProsa:
    """Analizador editorial incremental centrado en el párrafo activo y una ventana local (±radio).

    Usa caché por hash de contenido (blake2b) por párrafo y debounce configurable para mantener
    complejidad O(1) respecto a la longitud total del documento durante la edición en vivo.
    El escaneo de documento completo permanece disponible explícitamente vía auditar_prosa_detallada().
    """

    def __init__(self, ventana_eco=35, radio_ventana=2, debounce_ms=250.0,
                 umbral_parrafo=120, muletillas=None, max_cache=4096):
        self.ventana_eco = int(ventana_eco)
        self.radio_ventana = max(0, int(radio_ventana))
        self.debounce_seg = max(0.0, float(debounce_ms) / 1000.0)
        self.umbral_parrafo = int(umbral_parrafo)
        lista_mul = [m.strip().lower() for m in (muletillas if muletillas is not None else MULETILLAS_DEFECTO) if m and m.strip()]
        self._pats_mul = [
            (mul, re.compile(r"(?<!\w)" + re.escape(mul) + r"(?!\w)", re.IGNORECASE))
            for mul in lista_mul
        ]
        self._max_cache = int(max_cache)
        self._cache_parrafos = {}  # hash_str -> entrada local precalculada
        self._ultimo_ts = 0.0
        self._ultima_clave = None
        self._ultimo_res = None
        self.cache_hits = 0
        self.cache_misses = 0

    @staticmethod
    def _hash_parrafo(texto):
        return hashlib.blake2b(str(texto or "").encode("utf-8"), digest_size=12).hexdigest()

    def _analizar_parrafo_cacheado(self, texto):
        h = self._hash_parrafo(texto)
        hit = self._cache_parrafos.get(h)
        if hit is not None:
            self.cache_hits += 1
            return h, hit
        self.cache_misses += 1
        p_txt = str(texto or "")
        hallazgos_locales = []
        tokens = []  # (norm, orig, start, end, es_sig)
        n_pal = 0
        if p_txt.strip():
            for m in _RE_PALABRA_POS.finditer(p_txt):
                orig = m.group(0)
                low = orig.lower()
                norm = _quitar_tildes(low)
                n_pal += 1
                if low.endswith("mente") and len(low) > 6 and norm not in NO_ADVERBIOS_MENTE:
                    hallazgos_locales.append({
                        "categoria": "adverbio_mente",
                        "severidad": "baja",
                        "inicio": m.start(),
                        "fin": m.end(),
                        "fragmento": orig,
                        "mensaje": f"Adverbio en -mente: «{orig}».",
                    })
                es_sig = len(norm) >= 4 and norm not in STOPWORDS_ES
                tokens.append((norm, orig, m.start(), m.end(), es_sig))
            for _mul, pat in self._pats_mul:
                for m in pat.finditer(p_txt):
                    hallazgos_locales.append({
                        "categoria": "muletilla",
                        "severidad": "media",
                        "inicio": m.start(),
                        "fin": m.end(),
                        "fragmento": m.group(0),
                        "mensaje": f"Muletilla frecuente: «{m.group(0)}».",
                    })
            if n_pal > self.umbral_parrafo:
                hallazgos_locales.append({
                    "categoria": "parrafo_largo",
                    "severidad": "media",
                    "inicio": 0,
                    "fin": min(len(p_txt), 40),
                    "fragmento": p_txt[:60].strip() + ("…" if len(p_txt) > 60 else ""),
                    "mensaje": f"Párrafo largo: {n_pal} palabras (umbral: {self.umbral_parrafo}).",
                })
            for hc in _comprobar_balance_parrafo(p_txt, 0):
                hc_loc = dict(hc)
                hc_loc.pop("parrafo", None)
                hallazgos_locales.append(hc_loc)

        entrada = {
            "palabras": n_pal,
            "tokens": tokens,
            "locales": hallazgos_locales,
        }
        if len(self._cache_parrafos) >= self._max_cache:
            # Evicción simple de la mitad más vieja (orden de inserción Python 3.7+)
            for k_old in list(self._cache_parrafos.keys())[: self._max_cache // 2]:
                self._cache_parrafos.pop(k_old, None)
        self._cache_parrafos[h] = entrada
        return h, entrada

    def analizar_parrafo_activo(self, parrafos, idx_activo, ahora_ts=None, forzar=False):
        """Analiza el párrafo `idx_activo` y ecos contra su ventana vecina (±radio_ventana)."""
        ahora = time.perf_counter() if ahora_ts is None else float(ahora_ts)
        n_total = len(parrafos)
        if n_total == 0:
            return {"parrafo": 0, "palabras_parrafo": 0, "hallazgos": [], "ventana": (0, 0), "debounced": False}
        idx = max(0, min(int(idx_activo), n_total - 1))
        ini = max(0, idx - self.radio_ventana)
        fin = min(n_total - 1, idx + self.radio_ventana)

        h_act = self._hash_parrafo(parrafos[idx])
        clave_deb = (idx, ini, fin, h_act)
        if (not forzar and self._ultimo_res is not None
                and self._ultima_clave == clave_deb
                and (ahora - self._ultimo_ts) < self.debounce_seg):
            copia = dict(self._ultimo_res)
            copia["debounced"] = True
            return copia

        entradas = []
        for p_i in range(ini, fin + 1):
            _h, ent = self._analizar_parrafo_cacheado(parrafos[p_i])
            entradas.append((p_i, ent))

        # Ecos léxicos en la ventana local, reportando hallazgos que caen en el párrafo activo
        hallazgos = []
        ultimas = {}
        idx_global = 0
        pal_act = 0
        for p_i, ent in entradas:
            if p_i == idx:
                pal_act = ent["palabras"]
                for hl in ent["locales"]:
                    item = dict(hl)
                    item["parrafo"] = p_i
                    hallazgos.append(item)
            for norm, orig, st, en, es_sig in ent["tokens"]:
                if es_sig:
                    prev = ultimas.get(norm)
                    if prev is not None:
                        dist = idx_global - prev
                        if 0 < dist <= self.ventana_eco and p_i == idx:
                            hallazgos.append({
                                "categoria": "eco",
                                "severidad": "media",
                                "parrafo": p_i,
                                "inicio": st,
                                "fin": en,
                                "fragmento": orig,
                                "mensaje": f"Eco léxico: «{orig}» repetida a {dist} palabra(s) de distancia.",
                            })
                    ultimas[norm] = idx_global
                idx_global += 1

        res = {
            "parrafo": idx,
            "palabras_parrafo": pal_act,
            "ventana": (ini, fin),
            "hallazgos": hallazgos,
            "debounced": False,
        }
        self._ultimo_ts = ahora
        self._ultima_clave = clave_deb
        self._ultimo_res = res
        return res


def generar_manuscrito_sintetico(palabras_objetivo=42000):
    """Genera un manuscrito sintético determinista de >= palabras_objetivo para benchmarks."""
    semillas = [
        "El viento del sur golpeaba los cristales altos de la biblioteca mientras las páginas amarillas crujían con suavidad sobre la mesa de roble.",
        "Elena sostuvo la lámpara de latón cerca del mapa antiguo y trazó con el índice la ruta marítima que bordeaba el archipiélago desierto.",
        "—No volveremos al muelle antes del alba —advirtió Martín mientras aseguraba los nudos húmedos de la cuerda gruesa.",
        "Entre los pasillos de piedra resonaba el péndulo constante del reloj antiguo, marcando las horas largas de la vigilia nocturna.",
        "Los cuadernos de bitácora conservaban anotaciones meticulosas sobre corrientes frías, faros apagados y puertos que ya no figuraban en las cartas.",
        "Cada capítulo exigía disciplina silenciosa, revisión atenta del ritmo narrativo y cuidado extremo en los diálogos de los personajes principales.",
    ]
    parrafos = []
    total = 0
    i = 0
    while total < int(palabras_objetivo):
        s1 = semillas[i % len(semillas)]
        s2 = semillas[(i + 2) % len(semillas)]
        s3 = semillas[(i + 4) % len(semillas)]
        p = f"Escena {i + 1}. {s1} {s2} {s3}"
        parrafos.append(p)
        total += len(_RE_PALABRA_POS.findall(p))
        i += 1
    return parrafos, total
