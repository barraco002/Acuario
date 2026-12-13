# Ideas de mejora visual y de escritura — traspaso para otro modelo ejecutor

**Estado (2026-12-08):** solo ideas e instrucciones. **Nada de lo siguiente está implementado.**
La base sobre la que trabajar: LibreOffice Dark Castle **v3.2 instalada y verificada en el perfil
real** (`verificar.py --perfil real`: 55 PASS, 0 FAIL; `probar_avanzadas.py --perfil real`: A01–A14,
0 FAIL). Antes de tocar nada, lee `AUDITORIA-2026-12-08.md` (qué se corrigió y por qué),
`BITACORA.md` (historial) y las reglas duras R1–R14 del `PLAN-MEJORAS-LIBREOFFICE.md`.

## Cómo ejecutar cualquier tarjeta (resumen operativo)

1. **Primero el clon, siempre:** `instalar_escritura.py --perfil clon`, pruebas con
   `probar_avanzadas.py --perfil clon` y `verificar.py --perfil clon`. Solo tras verde en clon se
   despliega al real (con LibreOffice **cerrado** y respaldo previo en `respaldos\`).
2. **GUI solo con el usuario ausente.** En invisible/headless no se roba el foco; una ventana
   visible sí (incluso `--minimized`). Para clones pasa antes `lo.py preparar clon` (trampa 23:
   si no, el actualizador puede relanzar la prueba sobre el perfil real).
3. **Teclado:** la UI está en español — Ctrl+N negrita, Ctrl+K cursiva, Ctrl+S subrayado,
   Ctrl+G guardar, Ctrl+B buscar. Atajos nuevos solo `Ctrl+Alt+Shift+letra` o `Ctrl+Alt+-`
   (AltGr-safe en teclado latinoamericano). Nada de Ctrl+S como «guardar».
4. **Números de prueba siguientes libres:** A15+ en `probar_avanzadas.py`, V85+ en `verificar.py`.
5. Cada tarjeta debe cerrar con: clon en verde → despliegue real con respaldo → verificación fresca
   en real → fila en `BITACORA.md` → actualizar `LEEME.md` si cambia algo visible para el usuario.

---

## VISUAL / FOCO

### V1. Máquina de escribir (S1 de la Fase 8) — decidir e implementar con ventana visible
- **Idea:** mantener siempre centrada verticalmente la línea del cursor mientras escribes.
- **Estado de la evidencia:** en sesiones invisibles no hay vía verificable (los dispatch de scroll
  no mueven `ViewData`; reescribir sus 9 campos no se sostiene). Sonda preparada en
  `herramientas\sonda_typewriter_visible.py` (no ejecutada).
- **Pasos para el ejecutor:**
  1. Con el usuario ausente, correr la sonda visible del clon. Anotar: ¿acepta el controlador
     `addSelectionChangeListener`? ¿Qué campo de `ViewData` cambia al hacer scroll manual con la
     rueda? ¿`restoreViewData` con scroll modificado deja el cursor visible y centrado?
  2. Si hay mecanismo estable: implementarlo en `mejoras\motor_escritura.py` como listener gemelo
     de `_EscuchaSprint` (`XSelectionChangeListener`, throttle ~150 ms, solo actuar si el cursor
     sale del tercio central de la ventana), con `iniciar_typewriter(doc)`/`detener_typewriter()`
     en `g_exportedScripts`. Toggle Basic en `Escritura.bas` + entrada de menú + sin atajo nuevo
     (o `Ctrl+Alt+Shift+Y` solo si `herramientas\atajos_libres.py` lo confirma libre en Writer y global).
  3. Si no hay mecanismo: cerrar S1 como descartada en `BITACORA.md` con la salida de la sonda.
- **Verificación:** sonda visible en verde + A15 (lógica del listener sin ventana: registrarse,
  recibir un cambio de selección simulado y desregistrarse sin tocar el texto) + prueba manual
  visible anotada en la bitácora (centra al teclear, no pelea con el scroll manual).
- **Riesgo/esfuerzo:** medio/alto. Parpadeo = descartar (criterio del plan).

### V2. Columna de escritura centrada (ancho de línea ~16 cm en pantallas anchas)
- **Idea:** a pantalla completa o en monitores grandes, limitar el ancho de la columna de texto
  centrando la página, estilo «zen» de los editores de prose, sin cambiar la plantilla base.
- **Dónde:** `motor_escritura.py` — estilo de página duplicado «Escritura centrada» creado desde
  el actual (copiar propiedades de página), márgenes izquierdo/derecho agrandados hasta dejar
  ~16 cm útiles; guardar el nombre del estilo original en propiedad de usuario del documento
  (`_prop_usuario_fijar` ya existe) y restaurar al desactivar.
- **Interfaz:** Basic, entrada de menú «Columna centrada (ancho de lectura)» sin atajo; debe
  convivir con el lienzo continuo (`HideWhitespace`), no reemplazarlo.
- **Verificación:** A15 en clon: márgenes antes/después y restauración exacta; el documento
  exportado a PDF con la columna activa debe advertir en el MsgBox de activación de que el PDF
  saldrá con esos márgenes (evitar sorpresa al imprimir la tesis).
- **Riesgo/esfuerzo:** bajo/medio. Ojo: no usar en documentos de tesis (cambiaría paginación);
  el aviso debe ser explícito.

### V3. Modo inmersivo en un solo atajo (pantalla completa + lienzo + sin barras)
- **Idea:** componer lo que ya existe — `.uno:FullScreen` + modo concentración (`ConcentracionEn`)
  + lienzo continuo (`AlternarLienzoEn`) — en una sola entrada «Inmersivo» reversible con el mismo
  atajo, para entrar/salir de foco total sin tres pasos.
- **Dónde:** `Escritura.bas` (nueva `Sub Inmersivo` que llama a las funciones existentes y a
  `DispatchHelper` con `.uno:FullScreen`), menú Escritura; atajo solo si está libre:
  `Ctrl+Alt+Shift+I` (comprobar con `atajos_libres.py` en clon antes de asignar).
- **Verificación:** A16: la lógica (estado anterior guardado y restaurado: barras, reglas,
  `HideWhitespace`, pantalla completa) sin afirmar el efecto visual headless; anotar la prueba
  visible como manual en bitácora.
- **Riesgo/esfuerzo:** bajo. Cuidado: si el usuario sale con Esc de pantalla completa, el estado
  guardado debe permitir salir del modo igualmente en la siguiente pulsación.

### V4. Tercer tema «Papel» (sepia cálido) además de oscuro y claro
- **Idea:** esquema claro cálido (fondo `#F5EFE0`, texto tinta `#2B2118`) para sesiones diurnas
  largas sin el blanco clínico del tema claro actual.
- **Dónde:** `aplicar_tema.py` — parametrizar un segundo diccionario de colores (`colores_papel`)
  y un segundo nodo de esquema «Dark Castle Papel»; `motor_escritura.py` — `MAPA_OSCURO_A_CLARO`
  no sirve para papel: añadir mapa oscuro→papel en `adaptar_estilos_abiertos_a_tema` (ciclar
  oscuro→claro→papel→oscuro en `CambiarTema` de `Escritura.bas`).
- **Verificación:** `contraste.py` con pares nuevos para papel (añadirlos a `PARES` con fondo
  `#F5EFE0`, mínimos 4,5 texto / 3,0 indicadores) en 0 bajos antes de desplegar; A06 extendida
  al ciclo de tres temas.
- **Riesgo/esfuerzo:** medio. No romper el par oscuro↔claro actual (A06 debe seguir pasando).

### V5. Atenuar lo ya escrito en modo concentración (opcional, con red de seguridad)
- **Idea:** en concentración, el texto fuera del párrafo activo se ve en gris atenuado; al salir,
  se restaura carácter a carácter.
- **Dónde:** `motor_escritura.py` — al entrar: guardar por párrafo (índice) la propiedad directa
  `CharColor` y su `getPropertyState`; aplicar gris `#6B6B6B` solo a párrafos completos fuera del
  actual con formato directo; al salir (o al cerrar el documento vía listener `disposing`):
  restaurar con `setPropertyToDefault` donde antes no había directo. Todo dentro de un único
  contexto de deshacer podría ser peligroso: **no** meter la atenuación en el undo del usuario;
  guardarla en el listener, no en el documento.
- **Alternativa más segura (preferir):** no tocar el documento; atenuar solo mediante el resaltado
  temporal de fondo… no hay API de «capa visual» en Writer, así que si la restauración perfecta
  no se puede probar en clon con A16 (propiedades idénticas antes/después en una muestra con
  negritas, cursivas, enlaces y nota al pie), **descartar V5**.
- **Riesgo/esfuerzo:** alto. Solo con prueba de restauración exacta.

### V6. Arranque directo en Writer (sin Centro de inicio)
- **Idea:** que LibreOffice abra directamente un documento nuevo de Writer, saltando la pantalla
  de bienvenida con miniaturas.
- **Pasos:** en el clon, enumerar el nodo `/org.openoffice.Office.Common/` con
  `ConfigurationAccess` (solo lectura) buscando la propiedad del Centro de inicio; si existe una
  clave soportada, fijarla vía `aplicar_ajustes.py` como ajuste nuevo (V28) y verificar persistencia
  tras reinicio. **Si no hay clave soportada, descartar** en vez de inventar nombres de propiedad.
- **Riesgo/esfuerzo:** bajo si la clave existe; nulo si se descarta tras comprobar.

---

## ESCRITURA (corrección, ritmo y revisión)

### E1. Leer en voz alta con síntesis local (corrección de oído)
- **Idea:** leer la selección —o el párrafo del cursor— con la voz en español de Windows
  (SAPI/`System.Speech`, 100 % local, sin red), para cazar erratas que la vista salta.
- **Dónde:** `motor_escritura.py`, función nueva `leer_en_voz(doc, simular=False)`: obtiene el
  texto (selección si hay >20 caracteres, si no el párrafo del cursor), y lanza como el revisor de
  tesis ya hace (subproceso sin shell, lista de argumentos, Python del sistema) un PowerShell
  temporal con `System.Speech.Synthesis.SpeechSynthesizer`, voz `es-*` si existe. Con
  `simular=True` solo construye el comando y devuelve su descripción (para la prueba sin audio).
  Basic: `Sub LeerEnVoz` + menú «Leer en voz alta (corrección de oído)», sin atajo.
- **Verificación:** A15: `simular=True` devuelve OK y la selección simulada llega al comando;
  prueba audible manual anotada en bitácora (una vez, con el usuario presente y de acuerdo).
- **Riesgo/esfuerzo:** medio. `simular` es obligatorio en pruebas: nunca suene en CI/headless.

### E2. Radiografía v2: anáforas involuntarias y nombres propios frecuentes
- **Idea:** dos secciones baratas y útiles en el informe existente (`analizar_texto_prosa`):
  (a) tres o más oraciones consecutivas que empiecen por las mismas dos palabras (anáfora
  involuntaria al teclear deprisa); (b) nombres propios frecuentes (capitalizados a media oración,
  ≥3 veces) como borrador de lista de personajes/lugares.
- **Dónde:** `motor_escritura.py`, dentro de `analizar_texto_prosa` reutilizando
  `_segmentar_oraciones` (ya protege abreviaturas) — sin tocar la firma pública.
- **Verificación:** batería pura con Python del sistema (el motor ya importa sin UNO): casos con
  anáfora detectada/no detectada y nombres contados; A03 sigue en verde.
- **Riesgo/esfuerzo:** bajo. Documentar la heurística de «capitalizada a media oración» en el informe.

### E3. Normalizador: comillas rectas balanceadas a « »
- **Idea:** `normalizar_texto_parrafo` convierte pares `"..."` balanceados en la misma línea a
  `«...»` (las rectas hoy solo se cuentan como aviso en la radiografía).
- **Dónde:** `motor_escritura.py`, regla nueva tras el paso de signos, **antes** de proteger URLs
  (o excluir spans ya protegidos: la protección de URLs corre antes; verificar que una URL con
  comillas no se toca). Solo pares balanceados en el mismo párrafo y con contenido ≥1 carácter;
  conteo propio `comillas_rectas` en el dict de conteos.
- **Verificación:** casos puros (con/sin par, comilla suelta intacta, diálogo con raya y comillas
  a la vez), A02 extendida sin romper sus expectativas, y A13 en verde.
- **Riesgo/esfuerzo:** bajo.

### E4. Muletillas editables por el usuario (`datos\muletillas.txt`)
- **Idea:** la lista de muletillas de la radiografía (hoy 7 fijas) se amplía con un archivo de
  texto que el usuario pueda editar sin tocar código.
- **Dónde:** `motor_escritura.py`: leer `muletillas.txt` junto a `registro-sprints.csv` (la carpeta
  `datos` llega como argumento en las funciones de sprint; en `analizar_prosa_doc` la ruta del
  informe ya parametriza la carpeta destino — reutilizar su directorio). Si el archivo no existe,
  comportamiento actual. Normalizar a minúsculas y deduplicar.
- **Verificación:** batería pura creando el archivo en una carpeta temporal (la detecta) y sin él
  (fallback). Documentar el formato (una por línea, `#` comentarios) en el LEEME al desplegar.
- **Riesgo/esfuerzo:** bajo.

### E5. Macro «manuscrito listo para enviar» (PDF con nombre editorial)
- **Idea:** exportar el PDF del manuscrito junto al documento como `<Título> (manuscrito).pdf`,
  reutilizando la ruta probada de PDF limpio, sin pedir nombre por InputBox.
- **Dónde:** `Escritura.bas` — nueva `Sub` junto a `ExportarPDFParaImprimir` llamando a
  `ExportarPDFImpresion` con la ruta derivada de `oDoc.Title` saneado. Confirmar sobrescritura
  igual que en EPUB.
- **Verificación:** A16: crea el PDF esperado desde la plantilla de manuscrito del clon y el
  original no cambia (mtime y `Modified`).
- **Riesgo/esfuerzo:** bajo.

### E6. Autotextos del grupo «escritura» (transiciones y cierres de escena)
- **Idea:** F3 con abreviaturas narrativas nuevas en su propio grupo (p. ej. `finsep` → separador
  de escena con estilo, `notasesc` → párrafo «Nota de escena»), sin tocar el grupo legal `mytexts`.
- **Dónde:** script nuevo `mejoras\aplicar_autotexto_escritura.py` gemelo de la parte T5.4 de
  `aplicar_idioma.py` (crear grupo si no existe con error claro, no pisar abreviaturas ajenas,
  registro JSON en `datos\` para `--quitar` podando solo lo suyo — patrón ya corregido en T5.2/T5.3).
- **Verificación:** en clon: grupo creado, F3 expande vía `.uno:ExpandGlossary` en documento oculto,
  `--quitar` deja intacto lo ajeno. V86 en `verificar.py` (grupo y entradas presentes).
- **Riesgo/esfuerzo:** bajo/medio.

### E7. Sprint por objetivo de palabras (además del de minutos)
- **Idea:** al iniciar con `Ctrl+Alt+Shift+S`, poder elegir «minutos» o «palabras» (InputBox con
  `1500w` o número pelado = minutos, documentado en el propio prompt): el monitor muestra % contra
  la meta de palabras y se detiene al llegar (la infraestructura de auto-stop ya existe en el motor).
- **Dónde:** `Escritura.bas` (parseo con `SoloDigitos` tras quitar la `w` final) +
  `motor_escritura.py` (`iniciar_monitor_sprint` acepta meta en palabras cuando `meta_min<=0`:
  porcentaje = ganadas/meta; texto del indicador «Sprint: +N/meta pal.»).
- **Verificación:** A07 extendida (modo palabras: inicia, simula escritura, auto-stop) + casos de
  parseo en Basic por macro de lógica si se extrae a función.
- **Riesgo/esfuerzo:** medio. No cambiar el CSV de registro (mismas columnas) para no romper el panel.

### E8. Campanita al cumplir el sprint (sin ventanas emergentes)
- **Idea:** sonido suave de un tono al completarse el tiempo/la meta, sin MsgBox que interrumpa.
- **Dónde:** `motor_escritura.py`, en el auto-stop ya existente de `_EscuchaSprint.modified`:
  intentar `winsound.Beep(880, 120)` con `try/except` (solo Windows; en headless de prueba puede
  sonar una vez — aceptable) y, si falla, silencio. Nada en Basic.
- **Verificación:** A07 no debe sonar en CI: añadir parámetro `sonar=False` por defecto en la ruta
  de prueba o envolver el beep tras una propiedad de doc comprobable en clon; la prueba audible es manual.
- **Riesgo/esfuerzo:** bajo. Si resulta molesto, se quita en una línea.

---

## PERFORMANCE (solo lo que quede tras medir)

### P1. Matcher con autojunk solo en párrafos muy largos y mixtos
- **Contexto medido:** la vía rápida uniforme ya evita el matcher en la mayoría de párrafos; el
  coste residual está en párrafos **mixtos muy largos** (>4.000 caracteres) con `autojunk=False`.
- **Idea:** en `_aplicar_diff_quirurgico_parrafo`, usar `autojunk=True` solo si `len(viejo) > 4000`.
  El resultado sigue siendo exactamente `nuevo` (el diff es válido con cualquier heurística);
  cambia la granularidad de los tramos, no el texto final.
- **Verificación:** cronometraje antes/después en clon con un párrafo mixto de ≥6.000 caracteres
  (con cursivas intercaladas) + igualdad de texto final + A02/A13 en verde.
- **Riesgo/esfuerzo:** bajo. Medir antes de desplegar; si la ganancia es <20 %, no desplegar.

### P2. Cachés de plantilla como comprobación (no como optimización)
- **Idea:** V85 en `verificar.py`: avisar si falta el `.pack` de alguna `.ott` instalada (el primer
  arranque tras copiar plantillas paga esa reconstrucción; que se note en la verificación y no al abrir).
- **Verificación:** borrar un `.pack` en el clon → V85 debe fallar/avisar; arranque en frío no se
  mide aquí (ya cubierto por `rendimiento.py`).
- **Riesgo/esfuerzo:** bajo. Solo lectura/chequeo, sin tocar el perfil.

---

## Top 5 recomendado (orden de ejecución sugerido)

1. **E1 Leer en voz alta** —corrección de oído real, local, encaja con las reglas (sin IA ni red).
2. **V1 Máquina de escribir** —decidir por fin S1 con la sonda visible ya preparada.
3. **E2 Radiografía v2** —barata, pura, reusa el segmentador nuevo.
4. **E3 Comillas a « »** —barata, dentro del normalizador ya probado.
5. **V3 Inmersivo** —compone piezas existentes en un atajo.

## Descartadas de entrada (no reabrir sin evidencia nueva)

- Atenuar texto en concentración tocando `CharColor` sin restauración probada byte a byte (V5 cubre la condición).
- Cambiar la plantilla por defecto a una `.ott` «adelgazada» quitando estilos a mano: la medición
  mostró que la plantilla cuesta ~70 ms en ambos perfiles; no compensa el riesgo.
- Nuevos atajos fuera de `Ctrl+Alt+Shift+letra` / `Ctrl+Alt+-` en teclado latinoamericano.
- Cualquier mejora que requiera red, IA en el bucle o código fuera del perfil de LibreOffice (reglas R8/R10 del plan).
