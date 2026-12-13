# Revisa un PDF exportado por LibreOffice (Python del sistema con pymupdf).
# Uso:
#   python herramientas\verificar_pdf.py archivo.pdf            # informe: paginas, fuentes, numeracion
#   python herramientas\verificar_pdf.py archivo.pdf --apa      # + criterios de aceptacion de T3.1 (APA 7)
#   python herramientas\verificar_pdf.py archivo.pdf --negro    # + todo el texto en negro (T4.4)
# Imprime PASS/FAIL/OMITIDO por comprobacion; codigo de salida = numero de FAIL.
import argparse, sys
import pymupdf

PT_CM = 72 / 2.54
MARGEN = 2.54 * PT_CM          # 72 pt
SANGRIA = 1.27 * PT_CM         # 36 pt
TOL = 3.0
# LibreOffice pone el encabezado en el margen superior (y0 ~ 72 pt) y el cuerpo empieza debajo (~100 pt).
ZONA_ENCABEZADO = MARGEN + 24

fallos = 0


def res(ok, ident, desc, detalle=""):
    global fallos
    estado = "PASS" if ok is True else ("OMITIDO" if ok is None else "FAIL")
    if estado == "FAIL":
        fallos += 1
    print("%-8s %-5s %s%s" % (estado, ident, desc, ("  -> " + detalle) if detalle else ""))


def lineas(pagina):
    """Lineas de texto con x0, y0, y1, texto, fuentes, tamanos y colores de sus spans."""
    salida = []
    for bloque in pagina.get_text("dict")["blocks"]:
        for ln in bloque.get("lines", []):
            spans = [s for s in ln["spans"] if s["text"].strip()]
            if not spans:
                continue
            salida.append({
                "bloque": bloque["number"],
                "x0": min(s["bbox"][0] for s in spans), "x1": max(s["bbox"][2] for s in spans),
                "y0": min(s["bbox"][1] for s in spans), "y1": max(s["bbox"][3] for s in spans),
                "base": spans[0]["origin"][1],
                "texto": "".join(s["text"] for s in spans).strip(),
                "fuentes": {s["font"] for s in spans}, "tamanos": {round(s["size"], 1) for s in spans},
                "colores": {s["color"] for s in spans},
            })
    return salida


def numero_arriba_derecha(pagina, n, lns):
    ancho = pagina.rect.width
    for l in lns:
        if l["texto"] == str(n) and l["y0"] < ZONA_ENCABEZADO and l["x1"] >= ancho - MARGEN - 20:
            return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--apa", action="store_true")
    ap.add_argument("--manuscrito", action="store_true")
    ap.add_argument("--judicial", action="store_true")
    ap.add_argument("--negro", action="store_true")
    a = ap.parse_args()
    doc = pymupdf.open(a.pdf)
    paginas = [(p, lineas(p)) for p in doc]

    tamanos = {(round(p.rect.width), round(p.rect.height)) for p, _ in paginas}
    fuentes = sorted({f for _, lns in paginas for l in lns for f in l["fuentes"]})
    print("Archivo: %s | paginas: %d | tamano(s) en pt: %s" % (a.pdf, len(paginas), sorted(tamanos)))
    print("Fuentes: %s" % ", ".join(fuentes))
    for i, (p, lns) in enumerate(paginas, 1):
        print("  pag %d: %d lineas; primera: %r" % (i, len(lns), lns[0]["texto"][:60] if lns else ""))

    if a.apa:
        a4 = all(abs(w - 595) <= 2 and abs(h - 842) <= 2 for w, h in tamanos)
        res(a4, "P01", "Pagina A4 (595 x 842 pt)", "" if a4 else str(sorted(tamanos)))

        cuerpo = [l for _, lns in paginas for l in lns
                  if ZONA_ENCABEZADO <= l["y0"] < 842 - MARGEN]          # sin encabezado ni pie
        no_tnr = sorted({f for l in cuerpo for f in l["fuentes"] if "TimesNewRoman" not in f.replace(" ", "")})
        res(bool(cuerpo) and not no_tnr, "P02", "Fuente Times New Roman en el cuerpo", ", ".join(no_tnr))
        no12 = sorted({t for l in cuerpo for t in l["tamanos"] if abs(t - 12) > 0.2})
        res(bool(cuerpo) and not no12, "P03", "Tamano 12 pt en el cuerpo", ", ".join(map(str, no12)))

        sin_num = [i for i, (p, lns) in enumerate(paginas, 1) if not numero_arriba_derecha(p, i, lns)]
        res(not sin_num, "P04", "Numero de pagina arriba a la derecha en todas las paginas",
            "faltan: %s" % sin_num if sin_num else "")

        # Con doble espacio, MuPDF pone cada linea en un bloque distinto: los parrafos se reconocen por la x.
        # Cuerpo: 1.a linea en 108 pt (sangria) y las siguientes en 72 pt. Referencias (despues de la linea
        # "Referencias"): al reves, sangria francesa. Se excluyen las lineas centradas (portada y Titulo 1).
        x_ind, x_mar = MARGEN + SANGRIA, MARGEN
        cerca = lambda x, ref: abs(x - ref) <= TOL
        centrada = lambda l: abs((l["x0"] + l["x1"]) / 2 - 595 / 2) <= TOL and l["x0"] > MARGEN + TOL
        cuerpo_x, refs_x, pares_cuerpo, pares_refs, saltos = [], [], 0, 0, []
        en_referencias = False
        for _, lns in paginas:
            previa = None
            for l in sorted(lns, key=lambda l: (round(l["base"]), l["x0"])):
                if not (ZONA_ENCABEZADO <= l["y0"] < 842 - MARGEN):
                    continue
                if l["texto"].strip().lower() == "referencias":
                    en_referencias, previa = True, None
                    continue
                if centrada(l):
                    previa = None
                    continue
                (refs_x if en_referencias else cuerpo_x).append(l["x0"])
                if previa is not None:
                    saltos.append(l["base"] - previa["base"])
                    if not en_referencias and cerca(previa["x0"], x_ind) and cerca(l["x0"], x_mar):
                        pares_cuerpo += 1     # parrafo de varias lineas: 1.a con sangria, 2.a en el margen
                    if en_referencias and cerca(previa["x0"], x_mar) and cerca(l["x0"], x_ind):
                        pares_refs += 1       # entrada de varias lineas con sangria francesa
                previa = l
        raras = sorted({round(x) for x in cuerpo_x if not (cerca(x, x_ind) or cerca(x, x_mar))})
        if pares_cuerpo:
            res(not raras and any(cerca(x, x_ind) for x in cuerpo_x), "P05",
                "Primera linea de parrafo en x = %.0f pt (sangria 1,27 cm)" % x_ind,
                "lineas fuera de 72/108: %s" % raras if raras else "")
            res(not raras, "P06", "Lineas siguientes en x = %.0f pt (%d parrafo(s) de varias lineas)"
                % (x_mar, pares_cuerpo), "lineas fuera de 72/108: %s" % raras if raras else "")
            malos = sorted({round(s, 1) for s in saltos if not (26.5 <= s <= 28.5 or 53 <= s <= 57)})
            res(not malos, "P07", "Interlineado de 27 a 28 pt (doble espacio)",
                "saltos: %s" % malos if malos else "")
        else:
            for ident, d in (("P05", "Sangria de primera linea"), ("P06", "Segunda linea en el margen"),
                             ("P07", "Doble espacio")):
                res(None, ident, d, "no hay parrafos de cuerpo de varias lineas en el PDF")
        if pares_refs:
            raras_r = sorted({round(x) for x in refs_x if not (cerca(x, x_ind) or cerca(x, x_mar))})
            res(not raras_r, "P08", "Referencias con sangria francesa (2.a linea en x = %.0f pt; %d entrada(s))"
                % (x_ind, pares_refs), "lineas fuera de 72/108: %s" % raras_r if raras_r else "")
        else:
            res(None, "P08", "Sangria francesa en Referencias", "no hay entradas de varias lineas tras 'Referencias'")

    if a.manuscrito:
        a4 = all(abs(w - 595) <= 2 and abs(h - 842) <= 2 for w, h in tamanos)
        res(a4, "M01", "Manuscrito A4 (595 x 842 pt)", "" if a4 else str(sorted(tamanos)))
        todo_txt = "\n".join(l["texto"] for _, lns in paginas for l in lns)
        no_tnr = sorted({f for _, lns in paginas for l in lns for f in l["fuentes"] if "TimesNewRoman" not in f.replace(" ", "")})
        res(not no_tnr, "M02", "Fuente Times New Roman", ", ".join(no_tnr))
        res("#" in todo_txt and "FIN" in todo_txt, "M03", "Incluye separador editorial '#' y cierre 'FIN'", "")
        enc_pag2 = len(paginas) >= 2 and any("Apellido" in l["texto"] and "/ 2" in l["texto"] for l in paginas[1][1] if l["y0"] < ZONA_ENCABEZADO)
        res(enc_pag2, "M04", "Encabezado 'Apellido / TÍTULO / 2' en la página 2", "")
        no_negras = sorted({(l["texto"][:40], "#%06X" % c) for _, lns in paginas for l in lns for c in l["colores"] if c != 0})
        res(not no_negras, "M05", "Manuscrito en negro limpio para envío/impresión", "; ".join("%r %s" % t for t in no_negras[:5]))

    if a.judicial:
        a4 = all(abs(w - 595) <= 2 and abs(h - 842) <= 2 for w, h in tamanos)
        res(a4, "J01", "Escrito judicial A4 (595 x 842 pt)", "" if a4 else str(sorted(tamanos)))
        todo_txt = "\n".join(l["texto"] for _, lns in paginas for l in lns)
        secciones = ["EXPEDIENTE", "SUMILLA", "SEÑOR JUEZ", "I. PETITORIO", "II. FUNDAMENTOS DE HECHO",
                     "III. FUNDAMENTOS DE DERECHO", "V. ANEXOS", "POR TANTO:", "OTROSÍ DIGO:", "SINOE"]
        faltan = [s for s in secciones if s not in todo_txt]
        res(not faltan, "J02", "Estructura forense peruana completa", ", ".join(faltan))
        no_negras = sorted({(l["texto"][:40], "#%06X" % c) for _, lns in paginas for l in lns for c in l["colores"] if c != 0})
        res(not no_negras, "J03", "Escrito judicial en negro limpio para impresión", "; ".join("%r %s" % t for t in no_negras[:5]))

    if a.negro:
        no_negras = sorted({(l["texto"][:40], "#%06X" % c) for _, lns in paginas for l in lns
                            for c in l["colores"] if c != 0})
        res(not no_negras, "P20", "Todo el texto en negro", "; ".join("%r %s" % t for t in no_negras[:8]))

    print("FAIL: %d" % fallos)
    return fallos


if __name__ == "__main__":
    sys.exit(main())
