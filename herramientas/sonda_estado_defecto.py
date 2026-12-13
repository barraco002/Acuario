# Sonda v36 (E-07): ¿los nodos de WriterWindowState admiten volver una propiedad a su valor de
# fábrica (XPropertyState.setPropertyToDefault)? Solo lee y prueba en el CLON.
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lo

VENTANAS = "/org.openoffice.Office.UI.WriterWindowState/UIElements/States"
URL = "private:resource/toolbar/textobjectbar"

with lo.Sesion("clon", "sondav36") as ctx:
    est = lo.config(ctx, VENTANAS, escribir=True)
    nodo = est.getByName(URL)
    print("Visible antes:", nodo.getPropertyValue("Visible"), "ContextSensitive:", nodo.getPropertyValue("ContextSensitive"))
    try:
        print("estado Visible:", nodo.getPropertyState("Visible"))
    except Exception as e:
        print("getPropertyState falla:", type(e).__name__, e)
    try:
        print("defecto Visible:", nodo.getPropertyDefault("Visible"))
    except Exception as e:
        print("getPropertyDefault falla:", type(e).__name__, e)
    try:
        nodo.setPropertyToDefault("Visible")
        print("setPropertyToDefault OK; Visible ahora:", nodo.getPropertyValue("Visible"))
    except Exception as e:
        print("setPropertyToDefault falla:", type(e).__name__, e)
    # No se confirma: se descarta el cambio
    print("sin commit (cambio descartado)")
