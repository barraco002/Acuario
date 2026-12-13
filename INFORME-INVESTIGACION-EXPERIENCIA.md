# Investigación profunda: mejorar la experiencia de escritura en LibreOffice Dark Castle

**Fecha:** 2026-12-08. **Alcance:** investigación (web + mediciones locales). **Nada nuevo está
implementado por este informe** salvo la corrección de la sonda preparada
`herramientas\sonda_typewriter_visible.py`. Base: v3.2 instalada y verificada (55 PASS, A01–A14).
Las tarjetas ejecutables viven en `IDEAS-MEJORAS-VISUAL-ESCRITURA.md`; este informe aporta la
evidencia externa y local para decidirlas, y corrige dos cosas de las sondas previas (unidades de
`ViewData` y una voz TTS disponible en esta máquina).

---

## 1. Método y fuentes

| Fuente | Qué aporta | URL |
|---|---|---|
| Investigación comparada de modo máquina de escribir (repo `manuscript`, 337 líneas) | Comportamiento estándar, casos borde, plugins de referencia (Obsidian davisriedel, deathau), cómo lo resuelven iA/Ulysses/Typora/Scrivener/VS Code | github.com/DoktorDaveJoos/manuscript/blob/main/docs/research/typewriter-mode-implementation.md |
| iA Writer, Focus Mode (oficial) | Atenuación por oración/párrafo y typewriter como toggles independientes; aviso de saltos al editar | ia.net/writer/support/editor/focus-mode |
| Ask LibreOffice, «LocationOnScreen…» (post de Racho) | Decodificación de los 9 campos de `ViewData` | ask.libreoffice.org/t/locationonscreen-absolute-x-y-in-pixels-for-selected-text-in-write-how-to/116539 |
| API oficial LO 26.8 + docs ooodev | `XSelectionChangeListener` y `XSelectionSupplier.addSelectionChangeListener` existen en el controlador | api.libreoffice.org · python-ooo-dev-tools.readthedocs.io |
| UXPin / Dyson & Haselgrove / Baymard vía síntesis | Longitud de línea: rango 45–75 CPL, objetivo ~66, ~55 CPL óptimo de velocidad; >80 CPL se salta 41 % más | uxpin.com/studio/blog/optimal-line-length-for-readability |
| Guías SAPI/PowerShell (michlstechblog, dev.to, PDQ) | `System.Speech` solo en Windows PowerShell 5.1; `SelectVoiceByHints`, `Rate` −10..10 | michlstechblog.info · dev.to/adbertram · pdq.com/blog/powershell-text-to-speech-examples |
| Mediciones propias (esta máquina) | Sondas ViewData (5), geometría de las 4 `.ott`, voces instaladas, desglose de arranque | `evidencias\auditoria-v32\typewriter-sonda*.txt`, `rendimiento-*.txt` |

---

## 2. Máquina de escribir (cursor siempre centrado): qué hace el resto y cómo sería aquí

### 2.1 Comportamiento estándar consolidado (consenso entre editores)

De la investigación comparada y la documentación de iA/Ulysses/Scrivener/Typora:

- El cursor queda a una altura fija (defecto: centro) y el documento se desplaza debajo al teclear
  y al moverse con flechas. Al pulsar Enter sube una línea.
- **Clics de ratón: NO recentrar** (Scrivener 3 lo corrigió expresamente; Ulysses «Variable» solo
  fija al empezar a teclear; iA advierte de saltos si se combina con edición intensa). Centrar en
  cada clic es el error más común reportado.
- **Inicio del documento:** no fabricar espacio fantasma arriba; centrar solo cuando el cursor ya
  pasó el umbral («only maintain offset when reached», Obsidian davisriedel).
- **Final del documento:** Scrivener añade líneas fantasma al final; en LibreOffice eso **modificaría
  el texto del usuario**, así que la línea final no se centrará (igual que VS Code). Aceptarlo.
- Zona muerta y animación suave (lerp) en editores web; en LO el scroll es instantáneo por dispatch,
  así que la zona muerta (no actuar si el cursor ya está en el tercio central) es la protección anti-parpadeo.
- Offset configurable (tercio superior / centro / cuarto inferior) en Scrivener y Ulysses.

Referencias de implementación más cercanas: el plugin de **Obsidian de davisriedel** (el más completo:
offset configurable, solo-al-escribir, atenuación y «Hemingway» como toggles separados) y el original
**deathau/cm-typewriter-scroll-obsidian** (el que el plan de Fase 8 cita como instalado y desactivado
en la bóveda). VS Code lo aproxima con `editor.cursorSurroundingLines: 9999`.

### 2.2 Cómo sería en LibreOffice: los campos de `ViewData`, ahora decodificados con datos nuestros

El controlador expone `getViewData()/restoreViewData(string)` con 9 campos separados por `;`.
El foro los decodifica como: 0=X cursor, 1=Y cursor, 2=%zoom, 3=scroll horizontal, 4=scroll vertical,
5=ancho de ventana, 6=alto de ventana, 7/8=sin uso claro. Nuestras mediciones (120 párrafos,
cursor en 5/60/110) permiten afinar con números:

| Campo |-unidades- | para 5 | para 60 | para 110 | Deducción |
|---|---|---|---|---|---|
| 0 | twips | 2366 | 2366 | 2366 | X del cursor (constante: mismo margen en cada párrafo) |
| 1 | twips | 3808 | 35662 | 62344 | Y del cursor (Δ/ΔcursorY(100th-mm) = 0,567 exacto = conversión a twips; +1418 de offset) |
| 2 | % | 100 | 100 | 100 | Zoom |
| 3 | twips | 0 | 0 | 0 | Scroll horizontal |
| 4 | twips | 1320 | 33240 | 56760 | **Scroll vertical** (salta con el cursor, 1:1 en twips) |
| 5 | twips | 14370 | 14370 | 14370 | Ancho de la zona visible (constante) |
| 6 | twips | 9630 | 41550 | 65070 | Fondo visible = campo4 + alto (campo6−campo4 = **8310** constante en las tres capturas) |
| 7–8 | — | 0 | 0 | 0 | Sin uso observado |

Fórmula de centrado resultante (en twips): `nuevo_campo4 = campo1 − (campo6 − campo4)/2`,
con clamp a `[0, scrollMaximo]`. La sonda visible ya preparada usa exactamente esta fórmula.

### 2.3 Evidencia negativa en sesión invisible (por qué aún no está implementado)

- Los dispatch `.uno:ScrollLineDown/.uno:ScrollDown` vía `DispatchHelper` devuelven OK pero
  **`ViewData` no cambia** (cadena idéntica antes/después) en sesión invisible.
- Reescribir el campo 4 con la fórmula correcta (twips) y `restoreViewData` **tampoco se sostiene**:
  al releer, el campo vuelve a su valor previo en los tres casos probados (párrafos 10/60/110).
- Dos campos (4 y 6) cambian entre repeticiones idénticas de `gotoRange` al mismo párrafo: el
  layout invisible no está asentado, así que tampoco sirve para calibrar.
- El controlador **sí** acepta la interfaz de eventos: `XSelectionChangeListener` +
  `XSelectionSupplier.addSelectionChangeListener` existen en la API 26.8 (a confirmar en la sonda
  visible con `hasattr`, ya incluido en el script).

**Veredicto:** el mecanismo (campo 4 + listener) es plausible y ahora está calculado en las unidades
correctas, pero solo una ventana visible puede demostrar que `restoreViewData` desplaza la vista sin
pelearse con el scroll nativo. Diseño recomendado si la sonda confirma: listener con throttle ~150 ms,
zona muerta (no actuar si el cursor ya está en el tercio central), filtro por distancia (ignorar
saltos lejanos tipo clic: si el cursor se movió >1 viewport, no centrar esa vez), sin líneas fantasma
(la última pantalla no se centra) y toggle en el menú Escritura sin atajo hasta ver el comportamiento.

---

## 3. Atenuación del texto que no escribes (foco por oración/párrafo)

iA Writer atenúa todo excepto la oración/párrafo activo y lo documenta como ayuda de concentración
recomendada para crear, no para editar. En LibreOffice **no hay capa visual separable**: cualquier
atenuación exige tocar `CharColor` del documento, con restauración perfecta como requisito (tarjeta
V5 de IDEAS). La investigación no cambia ese veredicto: el coste/riesgo sigue siendo alto frente a
ganancia (la concentración actual ya oculta barras y márgenes). **Recomendación: no perseguir
atenuación de texto; el foco útil aquí es typewriter + columna estrecha + inmersivo (V3).**

## 4. Longitud de línea: nuestras plantillas, medidas

Consenso tipográfico (Bringhurst; Dyson & Haselgrove: ~55 CPL rinden mejor en velocidad;
Baymard: >80 CPL se salta un 41 % más): **45–75 caracteres por línea, objetivo ~66**.

Geometría real de nuestras `.ott` (medida del XML de página):

| Plantilla | Ancho útil | Fuente | CPL estimado* |
|---|---|---|---|
| Dark Castle (escritura libre) | 17,0 cm (márgenes 2+2 cm) | Segoe UI 12 pt | ~74–82 |
| APA 7 | 15,92 cm (2,54+2,54) | Times 12 pt | ~73–79 |
| Manuscrito | 15,92 cm | Times 12 pt | ~73–79 |
| Escrito judicial | 15,5 cm (3+2,5) | Times 12 pt | ~72–78 |

\* Estimación con avance medio 0,48–0,55 em (rango honesto según fuente); el ejecutor debe medir
caracteres reales por línea_wrap en ventana visible antes de fijar márgenes.

Lectura: los formatos de entrega (APA/manuscrito/judicial) están fijados por norma — no se tocan.
La única superficie libre es **Dark Castle**, y está en el borde alto del rango. La tarjeta V2
(columna centrada) tiene ahora objetivo cuantificado: **ancho útil 14,5–15,5 cm** (márgenes
≈2,8–3,2 cm en A4) ⇒ ~66–72 CPL según la fuente. Eso, y no un número exacto fingido, es el criterio.

## 5. Corrección de oído: TTS local viable en esta máquina

- Patrón confirmado en guías: Windows PowerShell 5.1 (System.Speech no existe en PS 6+),
  `Add-Type -AssemblyName System.Speech`, `SpeechSynthesizer`, `SelectVoiceByHints(oscuro)`,
  `Rate` −10..10, `Speak(texto)`. Sin red, encaja con las reglas del proyecto (R10, sin IA).
- **Medido en este equipo:** voces instaladas `Microsoft Sabina Desktop | es-MX` y
  `Microsoft Zira Desktop | en-US`. Hay voz en español utilizable con `SelectVoiceByHints(...,"es")`.
- Diseño para el ejecutor (tarjeta E1 actualizada): subproceso `powershell.exe` (5.1) sin shell como
  en `revisar_tesis_unfv`, texto solo de la selección/párrafo (máx. ~2000 caracteres por llamada con
  aviso), modo `simular=True` obligatorio en pruebas (construye el comando sin sonar), y selección de
  voz es-* con fallback a la predeterminada si no existiera.

## 6. Arranque y rendimiento: dónde está y dónde no está el tiempo

Del desglose por fases (mediana de 3): lanzamiento→UNO 0,41 s en ambos perfiles; documento factory
0,42–0,46 s; carga de la `.ott` ~0,07 s. Con 6 vueltas, la mediana caliente difiere en −0,8 %.
Conclusión de investigación aplicada: **no hay ganancia de arranque disponible por encima del ruido**
sin tocar la plantilla por defecto que eligió el usuario; las cachés `.pack` ya existen en ambos
perfiles. Lo único accionable es el chequeo-aviso P2 de IDEAS (que falte una caché se note en
`verificar.py`, no al abrir Writer un lunes).

## 7. Matriz de veredictos y plan de aplicación

| Idea | Evidencia clave | Veredicto | Esfuerzo |
|---|---|---|---|
| V1 Máquina de escribir | Campo 4 = scroll (twips) decodificado con datos propios; invisible no retiene | Ejecutar sonda visible → implementar solo si retiene | Medio |
| V2 Columna centrada | 66–72 CPL objetivo; DC hoy ~74–82 | Hacer: márgenes a ancho útil 14,5–15,5 cm, reversible por estilo de página | Bajo-medio |
| V3 Inmersivo 1 atajo | Compone piezas probadas (concentración + lienzo + fullscreen) | Hacer | Bajo |
| V5 Atenuar texto | Sin capa visual en LO; restauración = riesgo | Solo con restauración probada; si no, descartar | Alto |
| E1 Leer en voz alta | Sabina es-MX instalada; patrón SAPI confirmado | Hacer (con `simular` en pruebas) | Medio |
| E2 Radiografía v2 | Reusa `_segmentar_oraciones` ya probado | Hacer | Bajo |
| E3 Comillas « » | Regla acotada en función pura existente | Hacer | Bajo |
| E8 Campanita sprint | El auto-stop ya existe en el motor | Hacer si no molesta (una línea + flag de prueba) | Bajo |
| P1 autojunk >4000 | El matcher domina solo en párrafos mixtos muy largos | Medir antes; desplegar solo si >20 % | Bajo |

**Orden sugerido para el ejecutor:** (1) sonda visible V1 y decisión; (2) E1 TTS; (3) V2 con medición
de CPL real en ventana; (4) E2+E3 (puro, rápido); (5) V3; (6) resto por tarjetas de IDEAS.
Cada paso con su cierre estándar: clon en verde → despliegue real con respaldo y LO cerrado →
verificación fresca → bitácora y LEEME.

## 8. Limitaciones de esta investigación

- La ventana visible de S1 sigue sin ejecutarse (requiere usuario ausente): la fórmula de campo 4
  está derivada de datos invisibles + foro, no observada en ventana real.
- El CPL de las plantillas es estimado por factor de avance medio; no se midió contando caracteres
  por línea renderizada.
- Las fuentes web de legibilidad son síntesis secundarias (UXPin/Medium) sobre Dyson & Haselgrove y
  Baymard; se citan como tales, no como acceso al estudio primario.
- La evidencia de foros de LO es anecdótica por naturaleza; por eso cada afirmación crítica se
  contrastó con medición local antes de entrar en la matriz.
