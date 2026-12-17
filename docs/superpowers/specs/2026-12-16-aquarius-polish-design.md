# Diseño — pulido integral Aquarius: temas, contador y Google Docs

**Base:** `f0a49102137e82d29e50147e9849ed0b3e2f9298` (`depuracion-2026-12-13`).
**Decisión de alcance:** el usuario pidió continuar autónomamente, maximizar mejoras y dio prioridad al selector de temas/apariencias, al contador estilo Google Docs y a Google Docs Sync. Por ello este diseño fija un pase integrado y acotado a esas áreas, sin ronda de aclaraciones.

## Intención
Hacer que Aquarius sea más confiable para escribir a diario: los contadores no pierden deltas, la cápsula no se mete en el texto aunque cambie el ancho, se entiende y se aplica el tema/apariencia correcto, y la sincronización muestra estados y evita acciones duplicadas/confusas.

## Enfoques considerados
1. **Solo remediar los cuatro hallazgos** — menor riesgo, pero deja sin atender la prioridad explícita de mejorar selector y sincronización.
2. **Pulido integrado sobre las implementaciones existentes (elegido)** — conservar Tkinter, PyUNO, las seis paletas, los perfiles/espacios, el esquema de vínculos Google Docs y OAuth PKCE; corregir concurrencia/fecha, adaptar HUD/menús, hacer más explícita la selección de tema/apariencia y fortalecer feedback/acciones de sync. Buena cobertura con poca migración.
3. **Reemplazar las tres interfaces/arquitecturas** — descartado: aumenta riesgo de regresión en una integración ya verificada y no es necesario para los objetivos.

## Metas
- **Contador y Sprint:** no perder el último delta al cambiar de Writer ni cerrar documento; al cruzar el día, contar el primer bloque escrito hoy y dejar de mostrar el día anterior; `+N hoy` sigue siendo neto, no cuenta texto previo abierto y persiste entre sesiones. HUD compacto y adaptable al margen visible; Sprint en progreso no debe ampliar la cápsula sobre la hoja; popup se mantiene completo dentro del área de trabajo, sin robar foco.
- **Temas y apariencias:** el usuario distingue claramente (a) paleta/hoja, (b) apariencia del cromo, (c) pack de iconos y (d) espacio de trabajo. Catálogo de temas base, propios y rescatados reconocible; preview/contraste corresponde a lo que se aplicará; cambiar solo apariencia o iconos no debe crear presets duplicados ni alterar los colores de hoja. La apariencia del tema es la recomendación inicial; una preferencia explícita del usuario prevalece hasta restablecerla. En el estado actual se confirmó un bug: los IDs rescatados (`rescatado:<nombre>`) no resuelven al tema rescatado y caen al tema Aquarius por defecto; el selector debe aplicar el esquema rescatado real. Guardar/eliminar preset propio conserva los demás.
- **Google Docs Sync:** mantener OAuth 2.0 local PKCE y Drive v3 existentes, backups y resolución de conflictos. El usuario ve estados legibles (listo/sincronizando/actualizado/error/conflicto), no dispara sync duplicado por doble clic y recibe error accionable. No enviar texto a ningún servicio nuevo ni ampliar permisos de Google.
- Suites automatizadas con casos reproducibles y matriz visual real para interacciones/foco.

## No metas / límites
- No rehacer LibreOffice ni mover la integración a un servidor/nube propia.
- No cambiar el formato de datos de temas/vínculos sin lectura de formatos anteriores y migración reversible.
- No cambiar la semántica de push/pull/conflicto ni sobrescribir una edición local/remota sin respaldo/decisión del usuario.
- No parchear el binario ni ocultar la galería WYSIWYG «Estilo» del Notebookbar.
- No tocar D:\LibreOffice, la bóveda real ni documentos reales. El perfil real solo se instala tras clon verde, LibreOffice cerrado y respaldo verificado.
- Sin dependencias nuevas.

## Restricciones y compatibilidad
- Windows 10, LibreOffice 26.8.3.1, Python de LibreOffice para UNO y Python del sistema para pruebas puras.
- Mantener la compatibilidad con los perfiles Dark Castle/Aquarius, seis paletas, custom presets, rescued schemes, marcador de workspace y usuarios existentes.
- Mantener el tema y apariencia usados por los documentos; el preview informa de contraste insuficiente, pero no cambia silenciosamente contenido ya escrito.
- No hacer llamadas a red en nuevas pruebas: usar transporte mock existente para Google Docs.

## Diseño propuesto
### A. Estado de conteo
- Separar explícitamente «primera lectura/reapertura» de «cambio de fecha con listener vivo».
- El listener conserva snapshots por documento (identidad estable dentro del proceso + último total observado) y drena el delta de la fuente anterior antes de retarget; callbacks diferidos llevan generación/fuente y nunca leen accidentalmente el documento nuevo.
- En disposing, persistir el último total ya capturado sin reentrar al UNO dispuesto; invalidar callbacks pendientes después de guardar.
- Versionar el JSON de progreso con lectura del formato actual; al iniciar un listener nuevo, baselinea el total del archivo abierto para no contar prosa previa. En cambio de fecha vivo, usa el último snapshot de ese mismo documento para incorporar el delta desde la última emisión. Si el estado falta/corrompe, reconstruir desde el historial sin duplicar la sesión viva.
- Pruebas RED→GREEN: primera edición/paste post-medianoche, nuevo día sin edición (refresh de HUD), reinicio de proceso, delete/paste neto, A→B→A, switch antes del throttle, callback tardío y estados corruptos. El headless de LO puede disponer un documento programáticamente sin entregar `modified`/`OnPrepareUnload`; por ello, el cierre con edición de teclado justo antes de cerrar se verifica aparte en la prueba GUI visible, sin consultar UNO desde `disposing`.

### B. HUD/Sprint adaptable
- Mantener una lectura principal grande tipo Google Docs y una cápsula compacta.
- Medir disponibilidad horizontal del Writer y el borde visible de hoja en la vista actual; escoger un gutter real cuando exista. Si no alcanza, reducir contenido a un estado compacto pegado al borde inferior izquierdo, con controls accesibles por popup, sin desbordar el monitor.
- Sprint activo usa una forma abreviada (tiempo/meta) y barra de progreso acotada al ancho disponible; pausa/reanuda/cancela siguen a un clic, sin activar Writer ni perder foco.
- Los menús/popup usan tamaño máximo del área de trabajo, y si su contenido excede, scroll interno/reflow en lugar de recortar fuera de pantalla. Mantener el anclaje horizontal/intención del usuario.
- Probar intersección real cápsula/página, pantalla pequeña, Writer restaurada/minimizada, página desplazada horizontalmente, Sprint activo y popups alto/ancho máximo.

### C. Selector de temas/apariencias
- Reorganizar la interfaz actual como catálogo agrupado «Incluidos / Míos / Rescatados», filtro por texto y preview del elemento seleccionado.
- Control claro/oscuro con override opcional en `aquarius_workspace.json`; si no hay override, seguir la apariencia recomendada por la paleta. Añadir selector de iconos independiente con override opcional; si no hay override, usar el icono recomendado por la paleta. Al escoger una paleta nueva se carga su recomendación solo cuando no exista override explícito. Ambas preferencias se pueden restablecer a «recomendado por el tema». No persistir una paleta personalizada salvo que se editen/guarden colores como preset.
- Preset propio: nombre validado, confirmación al reemplazar/eliminar, no permitir eliminar temas base/rescatados, restauración clara de paleta seleccionada y contraste AA visible para tinta/hoja y tokens HUD.
- Mantener estructura JSON actual; tests para lista/filtrado/clasificación, aplicar sólo apariencia, guardar/reemplazar/eliminar presets, migración/lectura de XCU rescatado, contraste y persistencia del workspace.

### D. Google Docs Sync
- Preservar el backend de OAuth/Drive. En la UI, modelar una operación en curso y bloquear duplicados mientras se resuelve; comandos muestran resultado real (no solo retardo fijo) y errores visibles. La UI independiente debe consumir las respuestas del command bridge y actualizar el estado tras operaciones largas; hoy varios botones solo refrescan tras 1.4–1.7 s fijos, de modo que pueden quedar mostrando estado viejo.
- Actualizar los callbacks de worker con guardas de ventana viva y estado; cancelar/descartar resultados si la UI se cerró.
- Indicador consistente en gestor, HUD y Estudio; distinguir cuenta conectada de documento vinculado y sync activo/error/conflicto.
- Test de transporte mock y command bridge: éxito, token expirado/refresh, sin permisos, doble acción, conflicto, cierre de UI mientras carga lista, respuesta tardía. Nunca probar contra cuenta de usuario.

## Aceptación
1. Las cuatro fallas detectadas en revisión (midnight delta, callback perdido al retarget/cierre, HUD sobre hoja, límites de popup) tienen prueba que falla antes y pasa después.
2. El selector permite elegir cualquiera de las seis paletas y presets propios/rescatados, y cambiar apariencia de cromo sin alterar hoja ni crear un preset accidental.
3. Google Docs conserva todas las pruebas existentes PH14–PH16; las nuevas pruebas mock pasan y ningún flujo de conflicto sobrescribe datos automáticamente.
4. Clon: verificar, A01–A56 más las pruebas nuevas, temporales, UI guard, contraste, salud y O13 visible en verde.
5. Perfil real: respaldo verificable, hashes instalados iguales a fuente, mismas suites PASS, validación visual con documento sintético temporal, 0 procesos/locks auxiliares al cerrar.
6. `BITACORA.md` y `LEEME.md` reflejan exactamente el comportamiento entregado; rama limpia y commit final. Push solo al cierre validado.

## Lo que queda al implementador
Resolver identidad estable de documentos y API de geometría visible a partir de las técnicas/propiedades ya probadas en este repositorio; mantener el delta/estado JSON serializable y migrable. Orden recomendado: tests de estado/deltas; flush y lifecycle; HUD geometry; selector; sync UI; integración, clon, real, captura y cierre.