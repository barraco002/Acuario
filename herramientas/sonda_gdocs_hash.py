# Sonda F0.1 (HANDOFF-ASTRA-gdocs-sync.md): demuestra que el hash local de la sync
# (_sha256_contenido_doc) NO cambia al editar una nota al pie, la alineacion o un parrafo vacio.
# Uso: D:\LibreOffice\program\python.exe herramientas\sonda_gdocs_hash.py   (perfil CLON, documento oculto)
# Resultado 2026-12-16: nota/alineacion/vacio -> hash igual: True; control texto -> False.
# F0.1: ¿cambia _sha256_contenido_doc al editar solo una nota al pie / alineación / párrafo vacío?
import sys
sys.path.insert(0, r"D:\Claude\libreoffice-dark-castle\herramientas")
sys.path.insert(0, r"D:\Claude\libreoffice-dark-castle\mejoras")
import lo  # noqa
import motor_escritura as me  # noqa

with lo.Sesion("clon", "lof01") as ctx:
    doc = lo.abrir_oculto(ctx, "private:factory/swriter")
    try:
        txt = doc.Text
        txt.setString("Párrafo con nota al pie.")
        fn = doc.createInstance("com.sun.star.text.Footnote")
        txt.insertTextContent(txt.getEnd(), fn, False)
        fn.setString("Nota original.")
        h0 = me._sha256_contenido_doc(doc)
        fn.setString("Nota CAMBIADA por completo.")
        h1 = me._sha256_contenido_doc(doc)
        p = txt.createEnumeration().nextElement()
        p.ParaAdjust = 3  # CENTER
        h2 = me._sha256_contenido_doc(doc)
        txt.insertControlCharacter(txt.getEnd(), 0, False)
        h3 = me._sha256_contenido_doc(doc)
        txt.insertString(txt.getEnd(), "texto nuevo", False)
        h4 = me._sha256_contenido_doc(doc)
        print("hash vacio?", h0 == "")
        print("nota cambiada  -> hash igual:", h0 == h1)
        print("alineacion     -> hash igual:", h1 == h2)
        print("parrafo vacio  -> hash igual:", h2 == h3)
        print("control: texto -> hash igual:", h3 == h4)
    finally:
        doc.close(True)
