# -*- coding: utf-8 -*-
import zipfile, re, sys, os
sys.stdout.reconfigure(encoding="utf-8")
base = r"D:\temp\lo-pruebas\perfil\user\template"
for nombre in ["Dark Castle.ott", "Trabajo académico APA 7.ott", "Manuscrito literario.ott", "Escrito judicial.ott"]:
    with zipfile.ZipFile(os.path.join(base, nombre)) as z:
        estilos = z.read("styles.xml").decode("utf-8", "replace")
        contenido = z.read("content.xml").decode("utf-8", "replace")
    todo = estilos + contenido
    m = re.search(r'<style:page-layout[^>]*style:name="[^"]*"[^>]*>(.*?)</style:page-layout>', todo, re.S)
    bloque = m.group(1) if m else ""
    def attr(nombre_attr):
        mm = re.search(r'%s="([^"]*)"' % nombre_attr, bloque)
        return mm.group(1) if mm else "?"
    ancho = attr("fo:page-width"); alto = attr("fo:page-height")
    mL = re.search(r'fo:margin-left="([^"]*)"', bloque)
    mR = re.search(r'fo:margin-right="([^"]*)"', bloque)
    # fuente y tamano del cuerpo (Standard/Text body en automatic styles de content)
    mf = re.search(r'style:name="(?:Text_20body|Standard)"[^>]*>.*?</style:style>', todo, re.S)
    tb = mf.group(0) if mf else ""
    fuente = re.search(r'style:font-name="([^"]*)"', tb)
    tam = re.search(r'fo:font-size="([^"]*)"', tb)
    print("%-32s pagina=%sx%s margenes L=%s R=%s fuente=%s tam=%s" % (
        nombre, ancho, alto, mL.group(1) if mL else "?", mR.group(1) if mR else "?",
        fuente.group(1) if fuente else "?", tam.group(1) if tam else "?"))
