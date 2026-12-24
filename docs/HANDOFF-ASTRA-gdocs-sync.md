# Traspaso para Astra · Sincronización «perfecta» Writer ⇄ Google Docs

Fecha: 2026-12-16. Rama: `depuracion-2026-12-13` (remoto `acuario` = `barraco002/LibreOffice-Aquarius`). Base: commit `002e286`.
Si este archivo y `git log` no coinciden, manda `git log`.

**Tu tarea:** **evaluar** esta propuesta, no implementarla todavía. Confirma o refuta los hallazgos, ajusta la arquitectura y prioriza las fases. Devuelve un veredicto por fase (ir / ajustar / descartar) con su justificación. Solo implementa la **Fase 0** si el dueño lo aprueba.

## En 30 segundos

- La sincronización actual funciona, pero es por **documento entero**:
  - al subir, reemplaza todo el Google Doc con un `.docx`;
  - al bajar, recarga todo el documento en Writer;
  - si hay cambios en los dos lados, el usuario tiene que elegir una de las dos versiones completas.
- Con eso, «perfecta» es imposible: cada subida borra los comentarios y las sugerencias de Google y crea una revisión gigante. Cada bajada destruye los estilos propios de Writer («Separador de escena», «Cuerpo de texto»…), el historial de deshacer y la posición del cursor.
- **El camino viable**, verificado en la documentación oficial (fuentes en §9), tiene cinco piezas:
  1. Un **modelo intermedio común** de bloques.
  2. Una **base** guardada de la última sincronización.
  3. **Diff de tres vías**.
  4. Subida **incremental** con `documents.batchUpdate` + `writeControl.targetRevisionId`: Google fusiona por su cuenta nuestras ediciones con las de otros colaboradores.
  5. Bajada **incremental** aplicada con UNO solo a los párrafos cambiados, en un único paso de deshacer.
- Los estilos propios se preservan con **rangos con nombre** (`createNamedRange`), invisibles en Google Docs, que marcan el estilo y una ID estable de cada párrafo.
- Hay **3 problemas que hay que arreglar antes de nada** (Fase 0, §4):
  - el detector de cambios no ve las notas al pie (medido);
  - el token de Google caduca cada 7 días mientras la app está en modo «Testing»;
  - el alcance `drive` es «restringido».
- El usuario **aún no ha conectado ninguna cuenta** (no existe `%LOCALAPPDATA%\Aquarius\gdocs\`). Se puede rediseñar sin migrar datos de nadie.

## 1. Qué es y dónde está

- Proyecto: LibreOffice AQUARIUS (Edición Escritor), tema + herramientas de escritura para el LibreOffice personal del dueño (`D:\LibreOffice`, 26.8.3.1).
- Repo: `D:\Claude\libreoffice-dark-castle`.
- El dueño **no programa**. Háblale en español simple, con la conclusión primero.
- Fuentes de verdad, en orden:
  1. `git log` y `BITACORA.md` (registro de cada cambio, con su evidencia).
  2. `LEEME.md` (lo que el usuario ve).
  3. El código citado abajo.
  4. Este traspaso.

### Archivos de la sincronización actual

| Archivo | Qué hace |
|---|---|
| `mejoras/gdocs_sync.py` | OAuth 2.0 + PKCE con `urllib` (sin dependencias), Drive v3, registro de vínculos, máquina de estados, ventana Tk del gestor. Funciones clave: `actualizar_google_doc_con_docx` (l. ~505), `descargar_google_doc_como` (~524), `decidir_accion_sync` (~668), `sincronizar_documento_datos` (~686), `RastreadorOperaciones` (~830). |
| `mejoras/motor_escritura.py` | Lado Writer (UNO): `_sha256_contenido_doc` (~5265), `_exportar_docx_limpio_bytes` (~5282), `_aplicar_pull_en_doc` (~5314), `gdocs_sincronizar_doc` (~5474), sondeo cada 60 s, `_extraer_bloques_doc` (~4881). |
| `herramientas/probar_powerhouse.py` | PH14–PH16 y PH21 prueban la sincronización con transporte HTTP simulado (sin red). |

Datos en disco (cuando se conecte): `%LOCALAPPDATA%\Aquarius\gdocs\` con `client_secret`, `token.json`, `links.json` y `backups\`.

## 2. Reglas que no se negocian

- **Nunca** pruebes contra la cuenta real del dueño sin su permiso explícito: crear o modificar un Google Doc es publicar contenido suyo. Las pruebas automáticas van siempre con transporte simulado (`_http_fn`), como PH14–PH16.
- **Nunca** leas, imprimas ni subas `token.json` ni el `client_secret`.
- No se pierde texto del usuario jamás: antes de cualquier bajada que cambie el documento local, respaldo (ya existe `respaldar_archivo_local`). Ante la duda, **conflicto visible**, nunca sobrescritura silenciosa.
- Perfil de LibreOffice: primero el **clon** (`D:\temp\lo-pruebas\perfil`), el real solo con LibreOffice cerrado y con respaldo. Las suites de LO van **en serie**.
- Python: `D:\LibreOffice\program\python.exe` (tiene UNO, no tiene tkinter) para suites UNO; `C:\Users\Joseph\AppData\Local\Microsoft\WindowsApps\python.exe` para las suites Tk/puras.
- No mergear a `main`.

## 3. Cómo funciona hoy (verificado leyendo el código)

1. **Subida** (`push`): Writer → copia oculta → `limpiar_colores_tema_doc` → `.docx` → `PATCH upload/drive/v3/files/{id}?uploadType=multipart`. Google **reconvierte todo el documento**.
2. **Bajada** (`pull`): `GET files/{id}/export?mimeType=docx` → si el local es `.odt`, se convierte el `.docx` a `.odt` y **se sobrescribe el archivo** → `frame.loadComponentFromURL(..., "_self")` recarga la ventana.
3. **Detección**: local = SHA-256 de `_extraer_bloques_doc` (texto + negrita/cursiva/enlace + tipo h1/h2/h3/quote/p/hr); remoto = `modifiedTime` de Drive.
4. **Decisión** (`decidir_accion_sync`): sin cambios → nada; solo local → push; solo remoto → pull; ambos → **conflicto** (el usuario elige una versión entera).
5. Disparadores: al guardar (`Ctrl+G`) y sondeo cada 60 s.

### Medición propia: ida y vuelta local Writer → DOCX → Writer (clon, 2026-12-16)

Con el mismo filtro del push (`MS Word 2007 XML`), un documento con «Heading 1», «Text body», «Separador de escena» centrado, nota al pie y comentario **volvió idéntico**: estilos, alineación, nota al pie y comentario intactos.
Conclusión: **la pérdida no está en LibreOffice, está en Google**. Google Docs solo tiene 9 estilos con nombre fijos (`NORMAL_TEXT`, `TITLE`, `SUBTITLE`, `HEADING_1…6`, verificado en la referencia `NamedStyleType`), así que los estilos propios se aplanan a formato directo y al bajar ya no existen.
Limitación de la sonda: las cursivas no se aplicaron en el documento de prueba, así que cursiva no quedó medida (DOCX la soporta). Script: está en el scratchpad de la sesión; reescríbelo si lo necesitas (≈90 líneas, `lo.Sesion("clon", …)`).
**No medido** (requiere cuenta real): qué pierde exactamente la conversión de Google en ida y vuelta. Es la prueba G1 de §7.

## 4. Fase 0: bugs y riesgos que hay que cerrar antes de rediseñar

| # | Hallazgo | Evidencia | Arreglo propuesto |
|---|---|---|---|
| F0.1 | **Editar solo una nota al pie no se sincroniza.** `_extraer_bloques_doc` descarta las porciones que no son `"Text"` (la nota es `"Footnote"`) y nunca lee `doc.Footnotes`; también ignora párrafos vacíos, alineación, comentarios y estilos que no sean h1/h2/h3/quote/p. Cambios así dejan el hash igual → `in_sync` → nunca se suben. | **Medido** en el clon con la función real (`herramientas\sonda_gdocs_hash.py`): cambiar el texto de la nota, centrar el párrafo o añadir un párrafo vacío → *hash igual: True*; control (texto nuevo) → *False*. Convierte la sonda en la prueba RED. | Hash de un modelo canónico completo (ver §5.1) que incluya notas, párrafos vacíos, estilo real de párrafo y alineación. Mantener `_extraer_bloques_doc` para AO3/Markdown, no para sync. |
| F0.2 | **El token caduca a los 7 días.** Con el proyecto OAuth en estado «Testing», las autorizaciones y el refresh token expiran 7 días tras el consentimiento. El dueño usará su propio `client_secret`, casi seguro en Testing. | Ayuda oficial de Google Cloud (fuente S3). | Tras `invalid_grant`, mensaje claro y botón «Reconectar» (no un error genérico). Documentar en `LEEME.md` cómo pasar el proyecto a «In production» (uso personal: aparece la pantalla de «app no verificada», que se acepta). Avisar en el HUD al día 6. |
| F0.3 | **Alcance `drive` = «Restricted».** `SCOPES_DEFECTO` pide `.../auth/drive`, el alcance más amplio y más vigilado. | Tabla oficial de alcances (fuente S2): `drive.file` es «Recommended / Non-sensitive»; `drive` es «Restricted». | Pasar a `drive.file` + `documents`: el doc creado por la app queda accesible. El hueco: «vincular un Google Doc existente» necesita que el usuario lo abra con la app (Google Picker, que es web). **Decisión del dueño:** ¿vale la pena perder «elegir cualquier doc existente» a cambio de pedir menos permisos? Alternativa: mantener `drive` solo como opción avanzada. |
| F0.4 | **Eco del propio push.** Tras subir se guarda el `modifiedTime` que devuelve el PATCH. Si la conversión de Google vuelve a tocar el archivo segundos después, el siguiente sondeo lo verá «cambiado en remoto» y **bajará nuestra propia versión** (recarga innecesaria y pérdida de estilos). | Hipótesis por diseño, **no medida**. | Medir con G2 (§7). Si ocurre, comparar por `revisionId` de Docs o por hash del contenido exportado, no por fecha. |
| F0.5 | La bajada a un `.odt` **sobrescribe el archivo** con la conversión de Google y lo recarga: se pierden los estilos propios, el historial de deshacer y la posición del cursor (hay respaldo, pero el daño en el documento vivo queda). | Lectura de `_aplicar_pull_en_doc`. | Paliativo inmediato: antes de recargar, avisar «Google Docs no conserva tus estilos propios; se aplicará como formato directo». El arreglo real es la Fase 2. |

## 5. Arquitectura propuesta (la sincronización «perfecta»)

### 5.1 Modelo intermedio común (IR)

Una lista de bloques, igual para Writer y para Google:

```text
Bloque  = { id, rol, estilo_writer, alineacion, runs[], notas[] }
rol     = p | h1..h6 | title | subtitle | quote | hr | lista(nivel) | vacio
Run     = { texto, bold, italic, underline, strike, link, sup/sub }
Nota    = { ancla_en_run, runs[] }
```

- `id`: identidad estable del párrafo (ver 5.4). No depende del texto.
- `estilo_writer`: el nombre real («Separador de escena»). Google no lo tiene, así que viaja en el rango con nombre (5.4).
- Serialización canónica (JSON ordenado), hash = SHA-256 de eso. Esto arregla F0.1.

### 5.2 Base de tres vías

- Por cada vínculo se guarda `base/<doc_id>.json` = IR de la última sincronización buena + `revisionId` de Docs.
- Al sincronizar: `local` (IR de Writer), `remoto` (IR de `documents.get`), `base`.
  - `diff(base→local)` y `diff(base→remoto)` a nivel de **bloque por id**, y dentro de un bloque cambiado en los dos lados, diff3 a nivel de **palabras**.
  - Solo hay **conflicto real** cuando el mismo tramo de un mismo párrafo cambió distinto en los dos lados. Todo lo demás se fusiona solo.

### 5.3 Subida incremental (Docs API)

- Del `diff(base→local)` se generan peticiones mínimas: `insertText`, `deleteContentRange`, `updateTextStyle`, `updateParagraphStyle(namedStyleType, alignment)`, `createFootnote`, `createNamedRange`.
- Se envían en **un** `documents.batchUpdate` (atómico: si una petición falla, no se aplica nada; fuente S1) con `writeControl.targetRevisionId = base.revisionId`. Según la referencia oficial, si alguien editó el Google Doc entre medio, **el servidor de Docs transforma nuestras ediciones contra las del colaborador y las fusiona**: la app se comporta como un colaborador más. Si la revisión es «demasiado vieja» (unos minutos, menos en docs muy editados), devuelve 400 → releer, rehacer el diff y reintentar.
- Variante paranoica: `requiredRevisionId` (falla si cambió algo) → bajar primero, fusionar en local y reintentar. Astra: decide cuál por defecto. Propuesta: `targetRevisionId` para texto y `requiredRevisionId` cuando el diff toca muchos bloques.
- Trampa de implementación: los índices de Docs son **unidades UTF-16** (los emojis cuentan 2; la raya `—` y las tildes, 1). Generar las peticiones **de atrás hacia adelante** para no recalcular índices.
- Consecuencia: los comentarios, sugerencias y revisiones de Google **sobreviven**, porque ya no se reemplaza el documento entero.

### 5.4 Identidad y estilos que sobreviven a Google: rangos con nombre

- Al crear o subir, cada párrafo con estilo propio recibe un rango con nombre invisible: `aq|s|<estilo>|<id>` (estilo + identidad). Los párrafos normales pueden llevar solo `aq|i|<id>` (identidad) si el coste lo permite; si no, se identifican por diff de contenido.
- Los rangos se desplazan con las ediciones en Google. Al bajar, el IR remoto restaura `estilo_writer` desde el rango, así que «Separador de escena» vuelve como estilo real y no como formato directo.
- Casos a diseñar: un párrafo dividido en Google (el rango cubre las dos mitades: las dos heredan el estilo) y un rango borrado (vuelve a `NORMAL_TEXT` → «Cuerpo de texto»).
- **A medir** (G3): límite práctico de rangos con nombre por documento y coste de `documents.get` en una novela de ~100 000 palabras.

### 5.5 Bajada incremental (UNO, sin recargar)

- Del `diff(base→remoto)` se aplican cambios **solo en los párrafos afectados**, con `XTextCursor`, dentro de **un** contexto de deshacer (`UndoManager.enterUndoContext("Google Docs")`). El usuario puede deshacer la bajada entera con un solo `Ctrl+Z`.
- Se conservan el cursor, la vista, el historial y los estilos de los párrafos no tocados. Ya no se usa `loadComponentFromURL(_self)`.
- Si el usuario está escribiendo justo en un párrafo que llegó cambiado: no se toca ese párrafo y se marca para resolver (ver 5.7).

### 5.6 Detección de cambios barata

- Sondeo con la **API de cambios de Drive**: `changes.getStartPageToken` una vez, y después `changes.list(pageToken)` → `newStartPageToken` (fuente S4). **Una** llamada cubre todos los documentos vinculados, en vez de un `files.get` por documento.
- `documents.get` solo para los documentos que aparezcan cambiados. Comparar por `revisionId`, no por `modifiedTime` (arregla F0.4).
- Push en tiempo real con `changes.watch` exige un webhook HTTPS público: **descartado** para una app local. (Idea lateral, ver B12.)

### 5.7 Conflictos de verdad

- Selector por **párrafo**, no por documento: «Tu versión / La de Google / Las dos (una debajo de otra)», con las diferencias resaltadas palabra a palabra.
- Opción «Subir mis cambios como **sugerencias**» (`writeControl.writeMode = SUGGEST`, en la referencia de `update_doc`, fuente S1): el colaborador las acepta o rechaza en Google Docs. **Verificar** que `writeMode` esté disponible en la REST pública de `documents.batchUpdate` y no solo en la herramienta MCP de Google.

## 6. Ideas de mejora (brainstorm, para que priorices)

Valor y esfuerzo estimados por mí (A = alto, M = medio, B = bajo). Ajusta tú.

| ID | Idea | Valor | Esfuerzo | Nota |
|---|---|---|---|---|
| B1 | **Comentarios bidireccionales**: `documents.get` con `commentsViewMode=COMMENTS_VIEW_MODE_INCLUDED` devuelve hilos con `anchorId` → `CommentAnchor.ranges` (posición exacta); `insertComment` crea comentarios anclados. Mapear a anotaciones de Writer. | A | M | Requiere `includeTabsContent=true` y `suggestionsViewMode=SUGGESTIONS_INLINE` (restricciones documentadas). Verificar que estos campos estén en la REST pública. |
| B2 | **Sugerencias de Google ⇄ control de cambios de Writer**: bajar las sugerencias como cambios registrados para aceptarlas o rechazarlas en Writer. | A | A | Muy útil con editores o beta-readers. |
| B3 | **Modo «Revisión»**: subir siempre como sugerencias (`SUGGEST`) para que un coautor apruebe. | M | B | Depende de la verificación de 5.7. |
| B4 | **Pestañas de Google Docs = capítulos**: `includeTabsContent` permite mapear cada pestaña a un capítulo o sección de Writer. | M | M | Encaja con novelas largas. |
| B5 | **Cola sin conexión**: si no hay red, guardar el diff pendiente y subirlo al volver, con reintentos y espera creciente. HUD: «☁ 3 cambios pendientes». | A | B | Barato con la base de tres vías. |
| B6 | **Historial navegable**: lista de revisiones de Drive con «comparar con mi versión» y «restaurar este párrafo». | M | M | |
| B7 | **Indicador fino en el HUD**: «☁ al día · hace 12 s», «☁ subiendo 4 párrafos», «☁ 1 conflicto en cap. 3» (clic → salta al párrafo). | M | B | Reusa `resumen_estado_para_hud`. |
| B8 | **Batería de fidelidad** (corpus dorado): notas reales del dueño (rayas, incisos, «», notas al pie, separadores) → IR → Google (cuenta de prueba) → IR; informe de rasgos perdidos. | A | M | Base de G1. Sin esto, «perfecta» no se puede afirmar. |
| B9 | **Mapa de estilos editable** (JSON): «Cita» ↔ `NORMAL_TEXT` + sangría, «Título 1» ↔ `HEADING_1`, etc., para que el dueño decida cómo se ve cada estilo en Google. | M | B | |
| B10 | **Limpieza de tema en el IR**: en vez de exportar una copia y limpiar colores (`limpiar_colores_tema_doc`), el IR simplemente no transporta colores del tema oscuro. | M | B | Simplifica y acelera la subida (sin copia oculta). |
| B11 | **Sincronizar al pausar la escritura** (2–3 s sin teclear) además de al guardar, con el diff incremental ya barato. | M | B | Evaluar cuota: Docs API tiene límites por minuto. |
| B12 | **Webhook vía Tailscale Funnel** (el dueño ya lo usa para DSH móvil): `changes.watch` → notificación instantánea. | B | A | Solo si el sondeo de 15–30 s no basta. Superficie expuesta: evaluar seguridad. |
| B13 | **Vincular desde Google**: abrir un Google Doc en Writer conserva el vínculo y la base desde el primer momento (hoy ya existe `gdocs_abrir_en_writer`; adaptarlo al IR). | M | B | |
| B14 | **Exportación de solo lectura** para lectores: además del Doc editable, publicar un PDF/EPUB limpio en la misma carpeta de Drive. | B | B | Reusa los exportadores existentes. |

## 7. Pruebas que harían falta (G = requieren cuenta de prueba, con permiso del dueño)

- **Sin red (obligatorias, en `probar_powerhouse.py` o una suite nueva `probar_gdocs.py`):**
  - F0.1 en RED → GREEN (nota al pie, párrafo vacío, cambio de estilo y de alineación cambian el hash).
  - IR ida y vuelta Writer → IR → Writer sin pérdidas (clon).
  - Generador de peticiones: dado `base` y `local`, el `batchUpdate` producido, aplicado a un **simulador** del modelo de Docs, da `local`. Incluye UTF-16 (emoji), rayas, notas al pie y párrafos divididos/unidos.
  - Fusión de tres vías: tabla de casos (mismo párrafo/distinto párrafo, borrado contra edición, división de párrafo).
  - Bajada incremental aplicada por UNO: un solo `Ctrl+Z` la deshace; cursor y estilos de párrafos no tocados intactos.
  - `invalid_grant` → estado «reconectar», sin traza ni bucle.
- **G1** Fidelidad real de Google con el corpus B8 (doc de prueba en una cuenta de prueba, nunca en documentos reales del dueño).
- **G2** ¿El `modifiedTime`/`revisionId` cambia después de nuestro propio push sin que nadie edite? (F0.4.)
- **G3** Coste de `documents.get` y límite de rangos con nombre con un documento de ~100 000 palabras.
- **G4** `targetRevisionId` con edición concurrente real (dos pestañas del navegador editando mientras se sube).

## 8. Plan por fases (para tu veredicto)

| Fase | Contenido | Riesgo | Valor |
|---|---|---|---|
| **0** | F0.1–F0.5 + pruebas sin red. Sin cambiar la arquitectura. | Bajo | Arregla fallos reales hoy |
| **1** | IR + base de tres vías + detección por `changes.list`/`revisionId`. Push/pull siguen siendo de documento entero, pero el conflicto ya es por párrafo (5.7) y la bajada ya no recarga (5.5 sobre el IR completo). | Medio | Grande: deja de perder cursor/estilos al bajar |
| **2** | Subida incremental con `batchUpdate` + `targetRevisionId` + rangos con nombre para estilos e identidad. | Medio-alto | Comentarios/sugerencias de Google sobreviven |
| **3** | B1, B2/B3, B5, B7. | Medio | Colaboración real |
| **4** | B4, B6, B11, B12 según uso. | Variable | Pulido |

Alcance y verificación de la app OAuth (F0.2/F0.3) los decide el dueño antes de la Fase 1.

**Regla de arquitectura para la Fase 1 (decisión del dueño, 2026-12-16):** el IR, el diff y el parcheo UNO van en módulos separados, cargados bajo demanda (por ejemplo `gdocs_ir.py`, `gdocs_diff.py`, `gdocs_parche_uno.py`), nunca dentro de `motor_escritura.py`. Detalle y lista de lo que hay que tocar al agregar un módulo: `AGENTS.md`, sección «Código Python y arranque».

## 9. Fuentes verificadas (2026-12-16)

- **S1** Docs API `documents.batchUpdate` y `WriteControl` (`requiredRevisionId`, `targetRevisionId`; atomicidad del lote; `WriteMode EDIT/SUGGEST` en la referencia de `update_doc`): <https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/batchUpdate> y buenas prácticas <https://developers.google.com/workspace/docs/api/how-tos/best-practices>.
- **S2** Alcances de la Docs API (`drive.file` no sensible y recomendado; `documents` sensible; `drive` restringido): <https://developers.google.com/workspace/docs/api/auth>.
- **S3** Estado «Testing»: autorizaciones y refresh tokens caducan a los 7 días: ayuda de Google Cloud <https://support.google.com/cloud/answer/15549945> y <https://developers.google.com/identity/protocols/oauth2/production-readiness/overview>.
- **S4** Cambios de Drive (`changes.getStartPageToken`, `changes.list`, `newStartPageToken`, `changes.watch`): <https://developers.google.com/workspace/drive/api/guides/manage-changes>.
- **S5** Modelo del documento: `NamedStyleType` (9 estilos fijos), `CommentThread`/`CommentAnchor`, `documents.get` (`suggestionsViewMode`, `includeTabsContent`, `commentsViewMode`), `insertComment`, `createNamedRange`: <https://developers.google.com/workspace/docs/api/reference/rest/v1/documents> y <https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/get>.

Lo de comentarios (`commentsViewMode`, `CommentAnchor`, `insertComment`) y `WriteMode SUGGEST` aparece en la documentación actual, pero parece reciente: **verifica que funcione en la REST pública** con una llamada de prueba antes de comprometer B1/B3.

## 10. Preguntas abiertas para el dueño (no las decidas tú)

1. ¿Aceptas `drive.file` (menos permisos, pero solo documentos creados o abiertos por la app) o prefieres seguir pudiendo vincular cualquier Google Doc existente?
2. ¿Pasamos tu proyecto OAuth a «In production» para que el token no caduque cada 7 días? (Verás la pantalla de «app no verificada» una vez.)
3. ¿Colaboras con otras personas en esos documentos (editores, beta-readers)? Si sí, las Fases 2–3 suben de prioridad; si escribes solo, la Fase 1 cubre casi todo.
4. ¿Autorizas una cuenta o carpeta de prueba de Google para G1–G4?
