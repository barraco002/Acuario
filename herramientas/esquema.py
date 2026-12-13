# Busca propiedades en el esquema de configuracion instalado y muestra su ruta completa, tipo y valor por defecto.
# Uso: python esquema.py NombrePropiedad [OtraPropiedad ...]   (Python del sistema, desde cualquier carpeta)
import re,glob,sys
import xml.etree.ElementTree as ET
OOR='{http://openoffice.org/2001/registry}'
want=set(sys.argv[1:])
for f in glob.glob(r'D:/LibreOffice/share/registry/*.xcd'):
    root=ET.parse(f).getroot()
    for cs in root.iter(OOR+'component-schema'):
        comp=cs.get(OOR+'package')+'.'+cs.get(OOR+'name')
        comp_el=cs.find('component')
        if comp_el is None: continue
        def walk(el,path):
            for ch in el:
                tag=ch.tag.split('}')[-1]; n=ch.get(OOR+'name')
                if tag=='prop':
                    if n in want:
                        v=ch.find('value'); info=ch.find('info')
                        desc=(info.find('desc').text if info is not None and info.find('desc') is not None else (info.text if info is not None else ''))
                        print('/'+comp+path, n, ch.get(OOR+'type'), '=', v.text if v is not None else None, '|', (desc or '').strip().replace('\n',' ')[:90])
                elif tag in('group','set'):
                    if tag=='group': walk(ch,path+'/'+n)
        walk(comp_el,'')
