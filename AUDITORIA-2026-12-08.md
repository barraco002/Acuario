# Auditoría final v3.2 — LibreOffice Dark Castle (Edición Escritor)

**Fecha:** 2026-12-08. **Auditado:** la instalación v3.1 del perfil real, el código fuente completo
(`motor_escritura.py`, `Escritura.bas`, instalador, generadores de plantillas, `aplicar_tema.py`,
`aplicar_idioma.py`), `verificar.py`/`contraste.py` y las afirmaciones del LEEME.
**Método:** tres revisiones por zonas + sondas empíricas ejecutadas (puente Obsidian con 10 variantes
de Markdown en 2 vueltas, normalizador/sílabas/INFLESZ puros, diff del perfil real contra el respaldo
previo a v3.1, XML de las 4 `.ott`, contraste sobre el XCU real, restauración completa).
**Estado al cerrar este informe:** todo lo corregido está **verificado en el clon**
(`55 PASS, 0 FAIL` en verificar.py; A01–A13 en probar_avanzadas.py; R00–R12 en probar_restaurar.py).
El **perfil real sigue en v3.1** porque LibreOffice estaba abierto (desde las 08:37) durante la
auditoría; la v3.2 se instala en cuanto el usuario lo cierre (pasos en «Pendientes»).

---

## 1. Defectos confirmados y corregidos

### Puente Obsidian ⇄ Writer (motor)
| # | Hallazgo | Sev. | Corrección |
|---|---|---|---|
| 1 | `- [ ] tarea` se partía en `- [ ]` + `- tarea` en la 2.ª vuelta | Alta (datos) | Se protege la casilla como enlace codificado (clases `t`/`tx`), igual que wikienlaces. Verificado: tareas intactas y estables en 2 vueltas (A11) |
| 2 | Dos bloques cercados seguidos se fusionaban en uno en el importador de LibreOffice (con cualquier cerca, incluso con blanco entre ellos) | Media | Separador invisible U+200B entre bloques adyacentes al importar; se retira al exportar. Verificado estable (A11) |
| 3 | Subtítulo setext (`texto` + `---`) volvía como párrafo + separador | Media | Se convierte a ATX (`##`) en el preprocesador; el setext `===` a `#`. Verificado |
| 4 | Los separadores `***`/`___` volvían siempre como `---` (el glifo original se guardaba en `ObsidianSeps` pero nunca se usaba) | Media | El exportador pasa los glifos guardados y el postprocesador los restaura si el conteo coincide. Verificado |
| 5 | El normalizador no llegaba a tablas ni notas al pie (solo enumeraba `doc.Text`) | Media | Enumera también celdas (`CellNames`) y notas (`getFootnotes()` por índice), dentro del mismo Ctrl+Z (A13) |
| 6 | El normalizador degradaba URLs (`http://x--y.com/final...ok`), rangos (`pp. 23--25`) y no corregía `¡` multipalabra | Media | URLs/correos protegidos con marcadores; `\d--\d` → en-raya `–`; `¡` por segmento hasta el cierre. Batería pura en verde |
| 7 | El % de diálogo contaba como voz la narración posterior a un inciso cerrado | Media (métricas) | Máquina voz/inciso/post: tras el inciso, solo es voz si el tramo abre con ¿¡«“" o mayúscula sin puntuación terminal previa. Casos: 6,2 % / 81,8 % / 7,1 % correctos |
| 8 | INFLESZ y ritmo oracional se sesgaban con abreviaturas legales (`Sr.`, `N.°`, `3.5`); el fragmento final sin punto no contaba; bastaban 20 palabras y las siglas sin vocal contaban como palabras | Media | Segmentador que protege abreviaturas/decimales/iniciales y cuenta el resto de párrafo; mínimo 50 palabras; tokens sin vocal excluidos |
| 9 | El listener del sprint no se desenganchaba ni limpiaba el estado global al cerrar el documento; sin auto-stop al cumplir la meta; si `addModifyListener` fallaba, el indicador quedaba abierto | Media | `cerrar()` quita el listener y limpia el global; `iniciar` cierra el indicador si falla el registro; auto-stop al completar el tiempo |
| 10 | `cambiar_fuente_cuerpo` escribía el nombre de fuente en ~20 estilos: los que heredaban quedaban «congelados» y no seguirían cambios futuros de «Estándar» | Media | Solo se tocan propiedades con valor **directo** (`getPropertyState`); el resto hereda. Las notas al pie, tablas y estilos propios que heredan sí cambian; el estilo de código con fuente propia, no |
| 11 | El mapa oscuro→claro omitía el amarillo `#FFD580`: en tema claro ese texto quedaba amarillo pálido sobre blanco | Media | Nuevo equivalente `#7A4D00` (7,27:1 sobre blanco, medido) |
| 12 | EPUB se escribía directo al destino: un fallo dejaba un archivo truncado | Media-baja | Temporal + `os.replace` |
| 13 | Revisor de tesis UNFV: si el verificador crasheaba sin emitir «FALLO», el informe decía «0 FALLO(S)» (ambiguo con aprobado); el timeout perdía la salida parcial | Media | Fallo cerrado: «ERROR DEL VERIFICADOR (rc=…)» con la cola de salida; `TimeoutExpired` muestra la salida parcial |
| 14 | El motor no importaba en Python del sistema (la clase del sprint exigía bases UNO), pese a que el propio archivo prometía pruebas puras | Baja | Bases condicionales según haya UNO; batería pura ejecutable con el Python del sistema |

### Interfaz Basic e instalador
| # | Hallazgo | Sev. | Corrección |
|---|---|---|---|
| 15 | «Elegir tipografía» ofrecía una lista fija de 13 fuentes sin comprobar que existieran (si faltaba una, el MsgBox anunciaba éxito igualmente) y validaba con `IsNumeric`+`CLng` (aceptaba `2.5`/`1e1`, desbordaba con valores enormes, salía en silencio fuera de rango) | Media | Lista real desde el motor (`lista_tipografias()`: solo instaladas, con descripción); validación de entero 1..N con aviso (`SoloDigitos`) |
| 16 | Sprint: si el documento de origen se había cerrado, se medía `ThisComponent` contra el conteo inicial del otro documento y se registraban valores negativos | Media | Se cancela sin registrar, con aviso |
| 17 | Metas sin cota: `CLng` podía desbordar; la meta diaria admitía 0/negativos | Media | Enteros acotados: sprint 1–480 min, diaria 50–100000 palabras, con aviso |
| 18 | Modo concentración: la recuperación tras reinicio exigía que faltaran menú **y** barra de estado (con `And`); si solo faltaba una, quedabas atrapado; la restauración abortaba ante un elemento inválido; los marcos de ventanas cerradas nunca se podaban | Media-baja | Recuperación con `Or` (+ restaura el lateral); restauración protegida por elemento; poda de marcos muertos en `IndiceMarco` |
| 19 | Si el motor fallaba, la exportación caía al filtro Markdown plano pero el mensaje decía «fidelidad completa»; igual al abrir | Media-baja | Bandera `gUltimoExportoPlano` + avisos específicos en ambos sentidos; la ruta del respaldo previo se muestra al terminar |
| 20 | Exportar a EPUB sobrescribía sin confirmar | Baja | Confirmación si el archivo existe |
| 21 | La ayuda era un único MsgBox de ~21 líneas (riesgo de corte en pantallas bajas/escala alta) | Baja | Dos mensajes: atajos Escritura / atajos nativos (`TextoAyuda` se conserva para pruebas) |
| 22 | `CambiarTema` ignoraba el fallo del motor y anunciaba la adaptación de estilos igualmente | Baja | Devuelve éxito/fallo; el aviso refleja el fallo |
| 23 | Instalador: `es_nuestro()` solo por prefijo; `--forzar` no tocaba globales pero bloqueaba por ellos; copiaba el motor **antes** de validar los marcadores `{{...}}`; rutas sin normalizar; desinstalación quitaba la biblioteca primero y no avisaba qué conservaba; mnemotécnicos duplicados (~e, ~t, ~p, ~r, ~c) | Media/baja | Detección también por URL generada; globales solo avisan; validación antes de copiar; `normpath`; desinstalar en orden seguro con aviso de datos conservados; letras únicas en el menú |

### Plantillas, verificación y scripts de aplicación
| # | Hallazgo | Sev. | Corrección |
|---|---|---|---|
| 24 | Dark Castle: el cuerpo «Text body» traía interlineado 115 % propio que anulaba el 150 % de «Standard» — el LEEME prometía 1,5 y no se cumplía | Media | Interlineado 150 % explícito en «Text body»; XML verificado (`fo:line-height="150%"`) |
| 25 | APA 7: los niveles 4/6 salían en cursiva (heredada de fábrica, el código solo *ponía* cursiva en 3/5 sin quitarla) y se ofrecía un nivel 6 que APA no define | Media | Postura explícita en todos los niveles (3/5 cursiva, resto normal); bucle 1–5 y H6 plano. **Desvío restante, documentado:** los niveles 4/5 van en bloque (sangrado), no «run-in» como pide APA 7 |
| 26 | Las plantillas claras (APA/manuscrito/judicial) arrastraban estilos de Dark Castle: «Nota de escena» en gris `#9C9C9C` (2,75:1 sobre blanco) y Segoe UI en la base «Heading» | Media | `quitar_estilos_ajenos()` en los tres generadores (el manuscrito conserva los suyos) + fuente fijada en «Heading». XML verificado: 0 «Nota de escena», 0 «Segoe UI» en las tres |
| 27 | Judicial/manuscrito: los títulos H2+ quedaban de fábrica (18 pt, cursiva, Title 28 pt) | Media-baja | Normalizados: planos, 12 pt, negrita, interlineado del documento |
| 28 | El escrito judicial precargaba texto jurídico sustantivo como si fuera genérico: delegación de representación (arts. 80/74 CPC) fija en el OTROSÍ, «Copia legible del DNI» fija en el anexo 1-A y una fecha caduca («7 de diciembre de 2026») | Media | Los tres pasan a marcadores JumpEdit con pista («borrar si no aplica»); la fecha es «Lima, … de … de …» |
| 29 | `contraste.py`: un color ausente del esquema salía OMITIDO y **no contaba** como fallo → `V70` podía dar PASS con colores perdidos; sin pares del tema claro | Media | Los omitidos cuentan como fallo (código de salida); añadidos tres pares del tema claro. Sobre el XCU real: **0 bajos, 0 omitidos** |
| 30 | Huecos de `verificar.py`: las `.ott` solo se comprobaban que existieran; sin chequeo de la Basic instalada; V82 sin las exclusiones (formato directo/estilo propio) | Media | Nuevas V83 (piezas Basic instaladas) y V84 (contenido XML de las 4 `.ott`); V82 reforzado con formato directo y estilo con fuente propia |
| 31 | `aplicar_tema.py` reescribía el XCU in-place sin respaldo ni escritura atómica, y su filtro por línea asume que el nodo del esquema ocupa una línea | Media | Guardas previas (exactamente 1 nodo del esquema + XML válido; si no, aborta sin tocar nada), respaldo fechado y `os.replace`. La reescritura con parser XML completo queda como mejora futura: hoy la guarda aborta seguro |
| 32 | `aplicar_idioma.py --quitar` borraba el diccionario y el `.dat` enteros, incluidas palabras que el usuario añadiera después por la GUI; el registro solo se guardaba al final (un fallo a mitad dejaba lo aplicado sin registro); `grupo_mytexts` rompía con IndexError en perfiles sin grupo | Media | `--quitar` poda solo las entradas del registro y conserva el archivo si hay entradas propias posteriores; el registro se persiste tras las tildes; error claro si no hay grupo |
| 33 | `revertir_ajustes.py` devuelve los valores de fábrica, no los previos del usuario | Baja | **Sin cambio** (decisión consciente): restaurar lo previo son los respaldos de `restaurar-mejoras.ps1`; el script lo documenta |

## 2. Limitaciones del filtro Markdown de LibreOffice (confirmadas, sin pérdida de texto)

- El **título de un enlace** `[texto](url "título")` se pierde al exportar y la URL gana una `/` final. Hoy la bóveda no tiene ningún enlace con título (verificado por búsqueda), así que el impacto es nulo.
- Las **listas ordenadas** pierden su numeración inicial y su reinicio (`3.` vuelve `1.`; el segundo grupo continúa en vez de reiniciar).
- La **alineación izquierda** de una tabla vuelve neutra (`|:--|` → `| - |`); en Obsidian se ve igual.
- El cierre `##` de un título ATX se pierde (cosmético). `==resaltado==` y `~~tachado~~` sí se conservan.

## 3. Cifras del LEEME, re-medidas

- **Tildes:** 2884 entradas en `acor_es-PE.dat` del usuario; 2158 en el de fábrica ⇒ **726 nombres nuevos**, más **1 corrección** de un nombre de fábrica (`mostro → mostró`, que de fábrica salía «monstruo») registrada aparte (727 tocadas en total). El LEEME ahora dice «726 reglas nuevas».
- **Diccionario:** 58 nombres (CSV y `escritura.dic` coinciden). **Autotextos:** 30.
- **Contraste:** 33 pares modelados + 27 de autores = **0 bajos, 0 omitidos** sobre el XCU real. Sigue sin modelar el texto deshabilitado (exento en WCAG: componente inactivo) ni el fondo de miniaturas del Centro de inicio.

## 4. Verificación ejecutada (evidencia en `evidencias\auditoria-v32\`)

- `verificar.py --perfil clon`: **55 PASS, 0 FAIL, 2 OMITIDO** (V64/G6 = no; V71/G10 = no).
- `probar_avanzadas.py --perfil clon`: **A01–A13, 0 FAIL** (nuevas A11 puente v3.1, A12 tipografías, A13 tablas/notas).
- Sonda del puente (10 variantes Markdown, 2 vueltas): todas estables; persisten solo las 3 limitaciones cosméticas del §2.
- Batería pura con el Python del sistema (import, normalizador, diálogo, INFLESZ, puente identidad): 0 fallos.
- XML de las 4 `.ott` del clon: interlineados, posturas, 0 Segoe/0 «Nota de escena» en las claras, 0 textos fijos en el judicial.
- `contraste.py` sobre el XCU real: 0 bajos, 0 omitidos (salida 0).
- `probar_restaurar.py` con el código nuevo: **R0A y R00–R12 en PASS, 0 FAIL** (antes: 55 PASS; tras -Parcial = línea base).
- Integridad: el diff del perfil real contra el respaldo previo a v3.1 sigue siendo solo los 6 archivos esperados; bóveda y `datos\` sin cambios de esta sesión; `Dark Castle.ott` real idéntica a su respaldo (la regenerada está en el clon, lista para desplegar).

## 5. Pendientes

1. **Despliegue de v3.2 al perfil real** — requiere LibreOffice cerrado (estaba abierto desde las 08:37 durante la auditoría; no se tocó):
   respaldo del perfil → `instalar_escritura.py --perfil real` → copiar las 4 `.ott` del clon a `user\template` (borrar sus `.pack` para forzar caché) → `verificar.py --perfil real` fresco.
2. **T1.3 (autoguardado, P0 del plan):** la prueba sin ventana fue no concluyente (no guardó en 200 s); falta la prueba en la GUI del clon con una copia `.docx` (vigilando los 56 `w:highlight` de la tesis de prueba).
3. **Pruebas de ventana pendientes:** teclear tildes y F3 reales, y abrir «Elegir tipografía» y la Ayuda (su lógica y texto están probados por API; el diálogo no se ha abierto jamás en pantalla).
4. **Fase 8 (P3, opcional):** S1 (máquina de escribir) sigue sin hacerse; S2–S5 ya están implementados desde v3.

## 6. Mejoras futuras sugeridas (no implementadas, con motivo)

- **Parser XML completo en `aplicar_tema.py`** en vez de filtro por líneas: hoy hay guardas que abortan sin escribir si el formato cambia; el parser sería la solución definitiva.
- **Proteger enlaces con título y listas ordenadas** en el puente: técnicamente posible (mismo patrón que las tareas), pero hoy la bóveda tiene 0 casos; se haría cuando aparezcan.
- **Rotación de `respaldos-notas`**: crecen sin límite con cada exportación a la bóveda.
- **Normalizador y viñetas manuales con estilo de texto:** un `- Primero…` con estilo «Cuerpo de texto» es indistinguible por texto de un diálogo tecleado con guion; la guarda actual salta los párrafos con estilo de lista. Resolverlo exigiría heurística de contenido con riesgo de falsos negativos: se deja como limitación conocida.

## Adenda (2026-12-08, despliegue)

Cerrado LibreOffice por el usuario, se desplegó v3.2 al perfil real: respaldo
`respaldos\perfil-20261208-132447-antes-v32` (81 archivos), `instalar_escritura.py --perfil real`
sin errores, las 4 `.ott` regeneradas copiadas a `user\template` (hashes idénticos a los del clon;
cachés `.pack` retirados para forzar su regeneración), `verificar.py --perfil real` fresco:
**55 PASS, 0 FAIL, 2 OMITIDO**, y `probar_avanzadas.py --perfil real`: **A01–A13, 0 FAIL**.
Evidencias en `evidencias\auditoria-v32\` (`instalar-real.txt`, `verificar-real.txt`,
`probar-avanzadas-real.txt`). El punto 1 de «Pendientes» queda por tanto cumplido; siguen
pendientes el 2 (T1.3 en GUI), el 3 (tecleo/diálogos en ventana) y el 4 (Fase 8).

## Adenda 2 (2026-12-08, ronda QoL visual y rendimiento)

- **Contraste:** el modelo crece de 60 a **74 pares** (texto deshabilitado, enlaces visitados e
  indicadores de Calc/Writer). El «antes» medido era exactamente 2 bajos: `DisabledTextColor`
  #575757 (2,91:1 sobre ventana, 2,41:1 sobre fondo de app). Corregido a **#8A8A8A** en
  `aplicar_tema.py` (6,08:1 / 5,04:1 medidos). Clon y real: **0 bajos, 0 omitidos**.
- **Barra «Escritura»:** entra «Tipografía» y «Estilos» (`.uno:StyleApply` sin parámetros) pasa a
  «Panel lateral» (`.uno:Sidebar`). 10 botones.
- **Respaldos de notas:** `RespaldarNota` rota `datos\respaldos-notas` a un máximo de 50 (prueba A14);
  la rotación nunca bloquea la exportación.
- **Rendimiento medido** (`herramientas\rendimiento.py`): arranque en frío después 1,53 s (antes
  2,00 s); mediana caliente +14,9 % sobre el perfil previo (dentro del tope del 20 % fijado en T7.1);
  documento pesado en caché caliente: apertura 1,41 s, PDF de 34 páginas 0,37 s, memoria
  91→227 MB, en línea con diciembre. Sin regresión atribuible a v3.2.
- **T1.3 (2.º intento):** sin `Hidden` (controlador y marco presentes) tampoco guardó en 220 s;
  el temporizador no corre en sesiones invisibles. Sigue pendiente la prueba en GUI.
- **S1 (máquina de escribir):** diferida. El controlador no expone API de scroll (solo
  `ViewCursor`/`ViewData`/`ViewSettings`); `ViewCursor.Position` informa coordenadas, pero no hay
  una vía verificada sin ventana para desplazar la vista, y verificar el efecto exige GUI. Se
  implementará en una sesión con ventana visible, no a ciegas.

## Adenda 5 (2026-12-09, mejoras aplicadas)

Aplicadas y desplegadas al perfil real (respaldo `respaldos\perfil-20261209-044341-antes-mejoras2`;
verificar real fresco **55 PASS, 0 FAIL**; `probar_avanzadas.py --perfil real` **A01–A19, 0 FAIL**):

- **E1 Leer en voz alta:** SAPI local (PowerShell 5.1, voz `es-*` Sabina en esta máquina medido),
  selección o párrafo del cursor, máximo 2000 caracteres por lectura, modo `simular` en pruebas (A15).
- **E2 Radiografía v2:** anáforas involuntarias (3+ arranques seguidos), nombres propios frecuentes
  a media oración y muletillas editables desde `datos\muletillas.txt` (A18 + batería pura).
- **E3 Comillas:** rectas balanceadas → «» en el normalizador; pulgadas (`12"`) intactas (A19).
- **E4** queda absorbido por E2 (mismo archivo de muletillas).
- **V2 Columna centrada:** estilo de página «Escritura centrada» (ancho útil 15 cm) reversible
  guardando el estilo original en propiedad del documento (A17). Propiedades reales UNO usadas:
  `PageDescName` y `Width`/`LeftMargin`/`RightMargin` (las primeras dos versiones del código
  usaban nombres inexistentes).
- **V3 Inmersivo:** concentración + lienzo continuo en una pulsación (A16). El dispatch de pantalla
  completa se **retiró por robustez**: sobre marcos invisibles tumbó la sesión dos veces con crash
  nativo (4 volcados `.dmp` en el perfil de pruebas); la pantalla completa nativa sigue disponible.
  En la suite, A16 usa documento oculto por el mismo motivo.
- **E8 Campanita:** `winsound.Beep` al auto-completarse el sprint, silencioso si no hay audio.
- **P1:** `autojunk=True` solo en párrafos >4000 caracteres (el resultado texto es idéntico por
  construcción; A02/A13 en verde).

Siguen sin aplicar: V1 (sonda visible pendiente de ausencia del usuario), V4/V5/V6, E5/E6/E7 y P2
de `IDEAS-MEJORAS-VISUAL-ESCRITURA.md`.
- **Despliegue:** ronda aplicada al perfil real (respaldo
  `respaldos\perfil-20261208-133239-antes-qol`): `verificar.py --perfil real` fresco **55 PASS,
  0 FAIL** y `probar_avanzadas.py --perfil real` **A01–A14, 0 FAIL**.

## Adenda 3 (2026-12-08, rendimiento del normalizador y sonda S1)

- **Optimización medida del diff quirúrgico.** El cuello no eran las llamadas UNO sino
  `difflib.SequenceMatcher` (O(n²) sin autojunk): sobre un párrafo accidental de 14.790 caracteres
  consumía ~90 s. Se probó primero un cursor único derecha→izquierda: fue **más lento** (113 s vs
  91 s) y **incorrecto**, porque tras cada `setString` el cursor aterriza al final del párrafo (no al
  final del tramo insertado), invalidando las posiciones siguientes. La solución desplegada comprueba
  antes si el párrafo es de formato uniforme y sin campos/notas/enlaces (`_parrafo_texto_uniforme`)
  y lo reemplaza de una vez, saltándose el matcher; los párrafos mixtos siguen la vía quirúrgica
  opcode a opcode. Cronometraje en el clon (40 párrafos, 1160 cambios, resultados idénticos):
  **3495/3903 ms → 689/691 ms (≈5,3×)**. Regresión A02/A13 en verde en clon y real.
- **Arranque (2.ª medición, cachés calientes):** mediana caliente +9,1 % sobre el perfil previo
  (dentro del tope +20 % de T7.1); el delta está en cargar la plantilla por defecto, no en el motor.
- **S1 (máquina de escribir), diferida con evidencia:** en sesión invisible con marco real, los
  dispatch de scroll no alteran `ViewData` y reescribir sus campos vía `restoreViewData` no se
  sostiene al releer (además dos campos varían entre repeticiones idénticas). No hay mecanismo
  verificable sin ventana visible; se hará en una sesión con GUI, no a ciegas.
- **Despliegue de la optimización:** perfil real con respaldo
  `respaldos\perfil-20261208-135559-antes-perf`; verificar real fresco **55 PASS, 0 FAIL** y
  `probar_avanzadas.py --perfil real` **A01–A14, 0 FAIL**.

## Adenda 4 (2026-12-08, descomposición del arranque y S1)

- **Desglose del arranque en caliente** (medición por fases, perfiles antes/después, medianas):
  lanzamiento→UNO 0,413/0,411 s; documento factory 0,464/0,419 s; carga de la `.ott` 0,064/0,073 s.
  Ningún componente penaliza al perfil nuevo de forma sistemática (el registro mayor —696 vs 597
  items— no cuesta tiempo medible; la plantilla por defecto es la misma Dark Castle de 8 KB en ambos).
  Con 6 vueltas, la mediana caliente queda en **0,92 s vs 0,93 s (−0,8 %)**: la brecha +9,1 %/+14,9 %
  de las corridas cortas era varianza entre pasadas. No hay un componente optimizable por encima del
  ruido, y el motor no participa en el arranque (se carga al primer uso de un macro).
- **S1 (máquina de escribir):** sonda de ventana visible **preparada** en
  `herramientas\sonda_typewriter_visible.py` (perfil clon, se cierra sola) y **no ejecutada** porque
  requiere al usuario ausente (abriría una ventana real y robaría el foco). Las sondas invisibles
  previas ya mostraron que ni los dispatch de scroll ni la reescritura de `ViewData` desplazan la
  vista de forma verificable sin ventana. Decisión pendiente de esa corrida.
