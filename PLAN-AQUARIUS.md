# LibreOffice AQUARIUS Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Evolucionar la configuración actual de Writer a LibreOffice AQUARIUS con foco estable, arranque sin reparaciones innecesarias, macros sin fallos silenciosos y una identidad visual coherente, sin perder las funciones ya verificadas.

**Architecture:** Se conserva el perfil y el motor actual, pero la identidad se centraliza en un manifiesto de tema y la UI se repara solo cuando existe una deriva. Toda modificación se prueba primero en un clon; el perfil real se toca únicamente con LibreOffice cerrado, respaldo completo y evidencia previa en el clon.

**Tech Stack:** LibreOffice 26.8.3.1, Writer UNO, StarBasic, Python de LibreOffice, Python del sistema, Tk/Win32 para la píldora, XML/XCU, PowerShell 5.1 y VBScript/CMD para el acceso silencioso.

**Spec:** Este documento, especialmente «Diseño aprobable de AQUARIUS» y las paletas de la sección 3. La paleta queda pendiente de elección del usuario; no se implementa la Fase 3 sin esa elección y sin aprobar este plan.

## Global Constraints

- No modificar `D:\LibreOffice`, documentos del usuario ni la bóveda real de Obsidian.
- No cerrar ni matar `soffice.bin` o `updater.exe`; con el perfil real en uso, no se escribe ningún archivo.
- Mantener `MacroSecurityLevel=2`, sin `Option VBASupport`, sin IA, descargas ni servicios en línea.
- Conservar la ruta del repositorio `D:\Claude\libreoffice-dark-castle`, la biblioteca Basic interna `Escritura.Escritura` y `datos\`: cambiar esas rutas rompería macros y atajos sin mejorar la UI.
- AQUARIUS es la identidad visible; no se renombra la instalación ni se crea un segundo perfil permanente.
- No migrar ni recolorear documentos existentes. La plantilla nueva se aplica a documentos nuevos; la limpieza PDF/EPUB reconocerá tanto Dark Castle como AQUARIUS.
- Mantener los ocho controles de la única barra normal y el modo concentración sin chrome. No reintroducir pantalla completa por dispatch ni «máquina de escribir».
- No tocar Skia, OpenCL, Quickstarter, Java, asociaciones de archivos ni registro de Windows.
- Máximo dos trabajos baratos simultáneos. Muse Ember solo revisa; DeepSeek Flash puede editar únicamente los archivos asignados. Toda devolución se verifica antes de integrar.
- Capturas únicamente con `PrintWindow` de la ventana de LibreOffice; teclado solo con el usuario ausente y comprobación de foco. Nunca `CopyFromScreen`.
- Los informes históricos y respaldos antiguos no se reescriben ni se eliminan.

## Review Focus

1. **Recuperación incompleta tras cierre anómalo:** menú, barra, scroll y lienzo deben volver; si una restauración falla, el snapshot no se borra. Lo cubre F1.1 y su prueba A32 reforzada/A49.
2. **Ventana equivocada del overlay:** Centro de inicio, Calc, diálogos y otra ventana del mismo PID no deben mostrar la píldora de Writer. Lo cubren F1.2 y la prueba visible de foco.
3. **Perfil en uso o proceso indeterminado:** lanzador y reparador deben fallar cerrado, sin escribir XCU. Lo conservan A38 y la nueva prueba de arranque en caliente.
4. **Documentos antiguos con colores Dark Castle:** exportar PDF/EPUB debe seguir limpiándolos y alternar tema no debe marcar como modificado un documento limpio. Lo cubren A06/A08 y las nuevas comprobaciones de compatibilidad de Fase 3.
5. **Falso PASS por excepciones tragadas:** las pruebas deben comprobar valores y archivos, no solo ausencia de excepción; los errores Basic/Python deben quedar en logs acotados. Lo cubren F1.1, F2.3 y la revisión final de logs.

---

# 1. Auditoría del estado actual

Corte de la auditoría: 2026-12-12, fuente en `main` commit `4f34e22`, working tree limpio. No se modificó configuración durante esta auditoría.

## 1.1 Estado verificado ahora

- LibreOffice: `D:\LibreOffice`, versión **26.8.3.1**. Perfil real: `C:\Users\Joseph\AppData\Roaming\LibreOffice\4\user`.
- No había procesos `soffice*` ni `updater` activos durante la comprobación.
- `mejoras\ui_guard.py verificar-ui --perfil real`: **0 derivas**. El esquema actual es Dark Castle, iconos `sifr_dark_svg`, reglas/lateral/formato ocultos y una sola `standardbar` de ocho controles.
- `herramientas\contraste.py --xcu <XCU-real>`: **0 pares bajos y 0 omitidos** en los pares modelados.
- `herramientas\salud_perfil.py --perfil real`: XCU válido, sin `.lock` huérfano, sin SafeMode ni volcado pendiente; aviso por **261 temporales** en `%TEMP%`.
- Los Python principales y las suites de verificación pasan análisis sintáctico AST. Motor y overlay instalados tienen el mismo contenido de texto que sus fuentes; sus bytes difieren solo por fin de línea. Basic instalada equivale a `Escritura.bas` tras sustituir `{{BOVEDA}}` y `{{DATOS}}`.
- Los 12 atajos propios existen en el XCU real. `C_SHIFT_MOD1_MOD2` apunta a `AlternarContador` en `registrymodifications.xcu:4`; `F_SHIFT_MOD1_MOD2` apunta a `ModoConcentracion` en `:7`.
- Última evidencia completa, `evidencias\auditoria-v36\E-verificar-real.txt:1-65`: 60 PASS, 0 FAIL, 2 OMITIDO y 1 AVISO. `E-avanzadas-real.txt:1-46`: A01–A48, 0 FAIL. Los dos omitidos son decisiones del usuario (sin LanguageTool y sin diálogos oscuros), no errores.
- No existe `datos\escritura-error.log`. `datos\launcher.log:1-4` solo contiene las dos ejecuciones del 2026-12-09, sin error. No se encontró un log de overlay de producción.

## 1.2 Inventario funcional

- **Interfaz:** `user\config\soffice.cfg\modules\swriter\toolbar\standardbar.xml:4-12` contiene Concentración, Sprint, Pulir, Prosa, Guardar, Deshacer, Rehacer y ¶. `menubar.xml:819-856` contiene el menú Escritura completo. El manifiesto que fija UI y estados es `mejoras\ui_manifest.json:1-63`.
- **Tema:** `aplicar_tema.py:29-78` define la paleta completa; `crear_plantilla.py:16-21,26-105` define estilos de Writer. El esquema activo está en `registrymodifications.xcu:466`.
- **Basic:** `mejoras\Escritura.bas`, 1.459 líneas; concentra/inmersivo (`:362-607`), sprints (`:610-803`), Obsidian (`:805-953`), revisión (`:955-1173`), exportación (`:1175-1326`) y tema (`:1328-1366`).
- **Python:** `mejoras\motor_escritura.py`, 3.021 líneas; motor Obsidian, prosa, sprints, exportación, contador y diagnóstico. `mejoras\contador_overlay.py`, 447 líneas; píldora externa Tk/Win32.
- **Instalación/UI:** `mejoras\instalar_escritura.py`, `podar_standardbar.py` y `ui_guard.py`; copias activas en `user\Scripts\python` y `user\basic\Escritura`.
- **Lanzadores:** `Abrir-Escritura-Dark-Castle.vbs`, `.cmd` y acceso `C:\Users\Joseph\Desktop\Escritura Dark Castle.lnk`. El acceso usa `wscript.exe`, el VBS y el icono de LibreOffice.
- **Verificación:** `verificar.py`, `probar_avanzadas.py`, `probar_ui_guard.py`, `contraste.py`, `salud_perfil.py`, `ventana.ps1`, `probar_teclado.ps1`, `rendimiento.py` y pruebas de restauración.
- **Pendientes heredados:** autoguardado en GUI y `.docx` (`LEEME.md:94-99`), diálogos/tipeo en ventana y las pruebas visibles H14/E-04 (`AUDITORIA-2026-12-10.md:32-40`).

# 2. Diagnóstico técnico con causa y ubicación

## 2.1 Errores activos o brechas deterministas

### A. Alta — la recuperación huérfana de concentración no restaura toda la UI

- `mejoras\Escritura.bas:348-359`, `RestaurarDesdeEstadoConc`: repone corrector, barra de estado, lateral y reglas, pero no muestra menú/standardbar, no repone scroll horizontal y no deshace `HideWhitespace`. Después borra el snapshot.
- `mejoras\Escritura.bas:378-382`: la rama de sesión anterior huérfana llama directamente esa rutina y retorna; no pasa por el recuperador de barras de `:398-413`.
- `mejoras\Escritura.bas:296-311`: el snapshot no incluye los elementos ocultos ni el estado de scroll/lienzo. Además, cualquier error de escritura se ignora.
- `herramientas\probar_avanzadas.py:817-849`: A32 comprueba retorno, corrector y borrado del JSON, pero no la visibilidad final de menú/barra ni `HideWhitespace`; por eso no detecta la brecha.
- **Corrección:** snapshot versionado, restauración comprobada y borrado solo tras verificar; reforzar A32 y añadir una prueba visible E-04.

### B. Alta — la píldora no distingue Writer de otras ventanas de LibreOffice

- `mejoras\contador_overlay.py:117-143`: `buscar_writer` acepta cualquier ventana visible del PID; obtiene la clase, pero no la usa para filtrar ni comprueba «LibreOffice Writer» en el título.
- `mejoras\contador_overlay.py:379-407`: `debe_verse` acepta `fg_pid == self.pid`; otra ventana de Calc, Centro de inicio o diálogo del mismo proceso mantiene visible la píldora aunque Writer no tenga el foco.
- `mejoras\motor_escritura.py:2927-2939`: la referencia rectangular ayuda a elegir, pero no corrige esos dos criterios.
- **Corrección:** candidatos solo de Writer, selección por rectángulo de referencia y visibilidad ligada al HWND de Writer/píldora, no a cualquier ventana del PID. Probar Centro de inicio, Calc, dos Writers, minimizado, Alt+Tab y cierre.

### C. Media — fuga lógica de temporales al abrir Markdown

- `mejoras\motor_escritura.py:593-607`: intenta borrar `lo-obs-open-*.md` inmediatamente después de cargar el documento. Windows/Writer lo mantiene abierto; el `except` silencia el fallo y no hay limpieza al cerrar el documento.
- Evidencia actual: **261 archivos**, todos `lo-obs-open-*.md`, 98.593 bytes, entre 2026-12-08 y 2026-12-10. No se afirma una penalización de arranque sin medición; sí es una acumulación evitable.
- `herramientas\salud_perfil.py:94-134` los detecta, pero la limpieza es manual.
- **Corrección:** limpieza al cerrar mediante listener y retiro seguro de restos antiguos que no correspondan a documentos abiertos; probar éxito, archivo bloqueado y cierre con error.

### D. Media — reparación y reescritura en cada arranque frío aunque no haya deriva

- `Abrir-Escritura-Dark-Castle.vbs:73-80`: sin `soffice.bin`, ejecuta siempre `reparar-ui`; no consulta primero `verificar-ui`.
- `mejoras\ui_guard.py:521-561`: `reparar` siempre crea respaldo (`:533`), reescribe XCU (`:535-539`), reescribe standardbar y elimina su `.pack` (`:542-556`), incluso con cero derivas.
- El estado actual está limpio, por lo que esas escrituras son innecesarias y fuerzan reconstrucción de caché.
- **Corrección:** verificar primero; reparar solo con deriva. `reparar` también debe ser no-op por sí mismo cuando la UI está limpia. En caliente, conservar el comportamiento de no tocar perfil (`VBS:81-83`).

### E. Media — errores de recuperación/instalación pueden quedar ocultos

- `mejoras\Escritura.bas:278-293`: lectura/escritura booleana de configuración devuelve valores por defecto o ignora errores sin registrarlos.
- `mejoras\Escritura.bas:348-359`: restaura con `Resume Next` y borra el estado aunque una llamada falle.
- `mejoras\instalar_escritura.py:366-385`: errores al fijar estados de ventana se ignoran y la instalación puede informar éxito con UI incompleta.
- `mejoras\Escritura.bas:435` y `:1033`: no se pasa `ruta_log`; `contador_overlay.py:409-414` captura `tick_error`, pero en producción no queda registro.
- **Corrección:** errores explícitos y log acotado, conservando la regla de cero popups durante concentración. La instalación debe fallar si no puede escribir estados requeridos.

## 2.2 Fricciones, sobrecarga y pruebas con puntos ciegos

- **Menú saturado:** `mejoras\instalar_escritura.py:46-88` genera 35 entradas contando separadores; el menú real está en `menubar.xml:819-856`. Todas las funciones conviven al mismo nivel.
- **Doble fuente para la barra:** `mejoras\podar_standardbar.py:16-36` duplica lo declarado en `ui_manifest.json:5-11` y generado por `ui_guard.py:375-393`.
- **Guardas de proceso divergentes:** `aplicar_tema.py:14-24` depende de `wmic`, sin fallback ni timeout; `ui_guard.py:76-120` ya tiene la versión robusta. `herramientas\rendimiento.py:37-43` y `probar_restaurar.py:134-137` también dependen de `wmic`.
- **Aviso permanente de versión:** `herramientas\verificar.py:153-156` solo considera normal 26.2.x; con 26.8.3.1 siempre emite AVISO aunque las rutas ya fueron comprobadas en esta build.
- **Cobertura incompleta de atajos:** `herramientas\verificar.py:36-48` no incluye el atajo C del contador, aunque está instalado correctamente. `probar_teclado.ps1:29-39` no prueba las dos teclas muertas ni todos los atajos seguros en vivo.
- **Documentación desactualizada:** `LEEME.md:1-3` sigue anunciando v3.4; el perfil tiene v3.6. Los avisos de versión del motor/Basic también dicen v3.2.
- **Sin evidencia visible reciente:** H14 y E-04 están corregidos solo por lectura (`AUDITORIA-2026-12-10.md:32-40`). El autoguardado no debe darse por probado por tener V12 en PASS.

## 2.3 Conservar, refactorizar o eliminar

### Conservar

- Motor Obsidian, normalizador, radiografía, sprints, plantillas, diccionario/autotexto y exportaciones: tienen regresión A01–A48.
- Biblioteca y nombres internos de macros; los 12 atajos actuales y la protección AltGr.
- Una sola barra normal de ocho controles; concentración por ventana y lienzo continuo sin dispatch de pantalla completa.
- Píldora externa sin UNO, con `WS_EX_NOACTIVATE`, subclase Win32 y emisión JSON atómica.
- Guardián de perfil por proceso, escrituras atómicas, respaldos y pruebas A37/A38.
- Contraste actual, iconos Sifr Dark y diálogos de Windows claros.

### Refactorizar

- Recuperación de concentración y observabilidad de errores.
- Overlay, ciclo de vida de temporales y lanzador.
- `ui_guard` como única implementación de reparación/no-op; manifiesto de tema como única fuente de identidad.
- Menú Escritura en grupos/submenús sin eliminar comandos.
- Verificadores para comprobar estados visibles reales, no solo configuración.
- Guardas WMI unificadas y versión soportada 26.8.x.

### Eliminar tras migrar y probar

- `mejoras\podar_standardbar.py`, una vez que instalador y reparador usen el mismo generador del manifiesto.
- Nombres visibles y accesos «Dark Castle» del flujo AQUARIUS, conservando respaldos y documentación histórica.
- Temporales `lo-obs-open-*` solo cuando no estén asociados a documentos abiertos.
- No se eliminan funciones, macros, plantillas antiguas ni respaldos durante esta remodelación.

# 3. Diseño aprobable de AQUARIUS

## 3.1 Enfoque

**Recomendado: evolución endurecida del perfil actual.** Primero se corrigen estabilidad y ciclo de vida, después se simplifica el arranque y al final se cambia la identidad. Una reescritura desde fábrica se descarta porque perdería funciones verificadas y aumentaría el riesgo sin resolver los bugs de concentración.

La identidad se centralizará en `mejoras\aquarius_theme.json`: nombre del esquema, plantilla, colores semánticos, mapeo a propiedades LO, equivalentes claros, colores del overlay y autores. `aplicar_tema.py`, `ui_guard.py`, `crear_plantilla.py`, `motor_escritura.py`, `contador_overlay.py` y `contraste.py` leerán esa fuente; el instalador copiará el JSON al perfil.

## 3.2 Variante A — «Abismo mineral» (recomendada)

Acabado mate, azul casi negro, texto frío y acento verde agua. Sin brillos ni degradados; borde fino y píldora sobria al 93 % de opacidad. Es la opción más coherente con concentración y largas sesiones.

| Uso | Color |
|---|---|
| Documento/fondo app | `#0D141B` |
| Superficies/botones | `#16222C` / `#1B2A35` |
| Texto documento / UI | `#D8E6E8` / `#D7E2E5` |
| Título 1 | `#7DD3C7` |
| Títulos 2–6 | `#8FB8D8` |
| Énfasis | `#79C7E3` |
| Enlaces/acento | `#8FD8B4` |
| Ortografía | `#F28B8B` |
| Marcas/bordes | `#5D6B75` / `#26343E` |
| Selección con texto blanco | `#175E68` |
| Píldora | fondo `#111C24`, borde `#2E5361`, texto `#9FE3D6` |

Contrastes calculados sobre `#0D141B`: cuerpo 14,48:1; H1 10,60; H2–6 8,84; énfasis 9,79; enlaces 11,16; ortografía 7,80; marcas 3,38. Blanco/selección 7,40:1.

## 3.3 Variante B — «Marea de porcelana»

Superficie azul-gris algo más clara, texto ligeramente cálido, títulos agua/lavanda y acento ámbar. La píldora usa opacidad del 96 % y borde suave; el documento sigue mate, sin efecto cristal.

| Uso | Color |
|---|---|
| Documento/fondo app | `#151B22` |
| Superficies/botones | `#202B35` / `#293844` |
| Texto documento / UI | `#E5E1D8` / `#DEE5E8` |
| Título 1 | `#A8DADC` |
| Títulos 2–6 | `#B8C0FF` |
| Énfasis | `#89CFF0` |
| Enlaces/acento | `#E0B872` |
| Ortografía | `#F19A9A` |
| Marcas/bordes | `#66727D` / `#33414C` |
| Selección con texto blanco | `#2E5964` |
| Píldora | fondo `#1B2630`, borde `#45616D`, texto `#B7E3E4` |

Contrastes calculados sobre `#151B22`: cuerpo 13,28:1; H1 11,33; H2–6 9,92; énfasis 10,11; enlaces 9,30; ortografía 8,11; marcas 3,52. Blanco/selección 7,69:1.

## 3.4 Chrome y menú

- **Normal:** una sola fila con los ocho controles actuales; sin barra de formato, reglas ni riel lateral. Menú principal y título nativos se conservan para no comprometer accesibilidad.
- **Concentración:** cero barras, cero reglas, sin riel ni barra de estado cuando la píldora está operativa; lienzo continuo y foco real. Si falla la píldora, barra de estado visible como respaldo.
- **Menú:** acciones diarias al primer nivel (Concentración, Sprint, Pulir, Prosa, Tipografía, Exportar a Obsidian) y submenús «Sprints y estadísticas», «Revisión», «Documento», «Exportar», «Plantillas» y «AQUARIUS». Se conservan todos los comandos y atajos, pero no 35 filas planas.
- **Tipografía/iconos:** Segoe UI y Sifr Dark; sin descargas. Las plantillas APA/manuscrito/judicial mantienen su formato de entrega.

# 4. Fases atómicas de implementación

## Fase 1 — Corrección de bugs y estabilidad

**Respaldo previo obligatorio:** con LO cerrado, copia completa de `%APPDATA%\LibreOffice\4\user` a `respaldos\perfil-<sello>-antes-aquarius-f1\user`; copia del acceso de Escritorio a `respaldos\aquarius\f1\`; recrear el clon desde ese respaldo y ejecutar `lo.py preparar` antes de cada arranque del clon. Registrar hashes de XCU, Basic, motor, overlay, menú y barra.

### Task F1.1 Recuperación de concentración comprobable

**Archivos:**
- Modificar `mejoras\Escritura.bas:274-359,362-558`.
- Modificar `herramientas\probar_avanzadas.py:799-868` (un solo responsable de este archivo en la fase).
- Modificar `herramientas\probar_escritura_gui.py` solo para inspección visible, sin compartir edición con otro trabajo.

- [ ] Añadir primero A49 y reforzar A32: entrar, simular cierre huérfano y exigir menú/standardbar/status visibles, scroll y `HideWhitespace` restaurados, corrector original y snapshot conservado si se fuerza un fallo.
- [ ] Ejecutar en clon y confirmar que A49 falla por menú/barra/lienzo antes del arreglo.
- [ ] Versionar el snapshot, registrar errores con contexto y devolver éxito real. Mostrar los elementos necesarios, restaurar vista y borrar JSON solo si la comprobación posterior coincide.
- [ ] Mantener snapshots por primera ventana y estados en memoria por ventana; no reintroducir bandera global de inmersivo.
- [ ] Ejecutar `verificar.py --perfil clon`, `probar_avanzadas.py --perfil clon` y la sonda visible E-04. Criterio: 0 FAIL, A32/A47/A48/A49 verdes, cero entradas nuevas de error.

**Delegación barata sin solape:** DeepSeek puede escribir exclusivamente A49 en `probar_avanzadas.py`; el implementador principal se reserva `Escritura.bas` y `probar_escritura_gui.py`. Muse Ember solo revisa la matriz entrada/salida/error, sin editar.

### Task F1.2 Overlay anclado a Writer y log útil

**Archivos:**
- Modificar `mejoras\contador_overlay.py:117-143,357-414`.
- Modificar `mejoras\Escritura.bas:435,1021-1039` para pasar el log (lo toca el mismo responsable que F1.1, nunca en paralelo).
- Crear `herramientas\probar_overlay.py` para selección/visibilidad con Win32 simulado y prueba visible.
- Crear `datos\contador-overlay.log` solo en ejecución, con rotación; no versionar su contenido.

- [ ] Escribir pruebas de candidatos: Writer A/B, Calc, Centro de inicio, diálogo, minimizado y PID distinto.
- [ ] Filtrar por ventana real de Writer y sustituir la condición de foco por PID por HWND específico.
- [ ] Añadir log acotado con hora, tipo de error y transición; no registrar texto del documento.
- [ ] Ejecutar prueba visible: dos Writers, Calc, Centro de inicio, Alt+Tab, minimizar, mover/redimensionar, clic en píldora y cierre. Criterio: píldora solo sobre Writer activo, menú usable, Writer conserva foco, 0 huérfanos y 0 `tick_error`.

**Delegación barata sin solape:** un trabajador puede tener `contador_overlay.py` + `probar_overlay.py`; el principal conserva Basic. No delegar la decisión Win32 final ni la revisión de foco.

### Task F1.3 Ciclo de vida de temporales Obsidian

**Archivos:**
- Modificar `mejoras\motor_escritura.py:585-622` y añadir el listener/janitor en una sección próxima.
- Crear `herramientas\probar_temporales.py`.
- Modificar `herramientas\salud_perfil.py` solo si hace falta mostrar edad/tipo; no tocar el motor en ese trabajo.

- [ ] Escribir pruebas que demuestren archivo en uso, cierre normal, excepción de apertura y restos antiguos.
- [ ] Registrar el temporal por documento, borrar al cerrar y limpiar restos solo si no aparecen en los componentes UNO abiertos. Mantener borrado inmediato cuando ya sea posible.
- [ ] Ejecutar suite Obsidian A01/A11/A42/A44/A45 y la nueva prueba. Criterio: mismo Markdown ida/vuelta, 0 temporales nuevos tras cerrar y ningún archivo activo eliminado.
- [ ] Con LO cerrado, ejecutar `salud_perfil.py --perfil real` y luego `--limpiar`; criterio: 261 restos inventariados eliminados y 0 avisos de temporales al final, sin tocar `user\backup` ni documentos.

**Delegación barata sin solape:** DeepSeek puede crear solo `probar_temporales.py` y ajustar el reporte de `salud_perfil.py`; el motor queda para el principal.

### Task F1.4 Puerta de salida de Fase 1

- [ ] Repetir verificación completa en clon: 60 PASS actuales sin regresión, A01–A49 y pruebas overlay/temporales 0 FAIL, `probar_ui_guard.py` 0 FAIL, contraste 0/0.
- [ ] Revisar solo las últimas 100 líneas de logs nuevos; sin excepciones no explicadas.
- [ ] Desplegar al real solo con LO cerrado y respaldo verificado; repetir lecturas y pruebas no destructivas.
- [ ] Actualizar `BITACORA.md` con archivos, comandos y evidencias; commit separado `fix(aquarius): estabilizar concentracion y ciclos de vida`.

## Fase 2 — Optimización de lanzador, macros y rendimiento

**Respaldo previo obligatorio:** perfil completo a `respaldos\perfil-<sello>-antes-aquarius-f2\user`, acceso `.lnk`, copias de lanzadores, `ui_guard.py`, instalador y verificadores en `respaldos\aquarius\f2\`. No iniciar si Fase 1 no está verde en real.

### Task F2.1 Lanzador silencioso verify-before-repair

**Archivos:**
- Crear `mejoras\lanzador_aquarius.py` como única lógica.
- Renombrar `Abrir-Escritura-Dark-Castle.vbs` a `Abrir-Escritura-Aquarius.vbs`, dejándolo como wrapper silencioso.
- Renombrar `Abrir-Escritura-Dark-Castle.cmd` a `Abrir-Escritura-Aquarius.cmd`, wrapper de consola.
- Renombrar `reparar-dark-castle.cmd` a `reparar-aquarius.cmd`.
- Actualizar `C:\Users\Joseph\Desktop\Escritura Dark Castle.lnk` a `Escritura AQUARIUS.lnk` en despliegue, conservando copia.
- Modificar `mejoras\ui_guard.py:521-587` para no-op interno con UI limpia.
- Crear `herramientas\probar_lanzador.py`.

- [ ] Escribir pruebas: UI limpia fría, deriva fría, Writer real abierto, clon abierto, archivo con espacios y consulta de procesos fallida.
- [ ] En frío, llamar `verificar` sin reescritura; reparar solo si hay deriva. En caliente, no verificar para escribir ni reparar y reenviar archivos a la instancia existente.
- [ ] Mantener `cmd /c start` por la limitación ya comprobada de `WshShell.Run`; no abrir consolas.
- [ ] Criterio: con UI limpia no cambian hashes de XCU/menú/barra, no aparece respaldo nuevo en `respaldos\ui` y no se borra `.pack`; con deriva se repara una vez y la siguiente ejecución es no-op. Con `soffice.bin` real abierto, A38 sigue intacto.

**Delegación barata:** DeepSeek puede crear únicamente `probar_lanzador.py`; el principal escribe lanzador, wrappers y guardián.

### Task F2.2 Eliminar duplicación y fallos silenciosos de instalación

**Archivos:**
- Modificar `mejoras\instalar_escritura.py:11-16,151-180,349-392`.
- Eliminar `mejoras\podar_standardbar.py` después de migrar sus llamadas.
- Modificar `mejoras\ui_guard.py` solo en el mismo trabajo F2.1/F2.2, nunca simultáneo.
- Modificar `herramientas\verificar.py:36-51,153-156` para atajo C y versión 26.8.x.
- Modificar `herramientas\probar_ui_guard.py` para idempotencia/no-op y errores obligatorios.

- [ ] Usar el generador del manifiesto para la barra en instalación y reparación; comprobar que el XML es byte-equivalente antes de retirar `podar_standardbar.py`.
- [ ] Reunir y elevar errores de estados de ventana; no informar instalación correcta si falta una propiedad requerida.
- [ ] Añadir V49 para `Ctrl+Alt+Shift+C`; aceptar 26.8.x como build comprobada y mantener AVISO para versiones desconocidas.
- [ ] Criterio: dos instalaciones en clon no duplican menú ni atajos, 0 FAIL, V49 PASS, 12 atajos presentes y sin deriva UI; desinstalar en sandbox sigue reponiendo fábrica.

**Delegación barata:** Muse Ember revisa la comparación de generadores, sin editar. No hay edición paralela de `ui_guard.py` o `instalar_escritura.py`.

### Task F2.3 Guardas WMI y medición

**Archivos:**
- Modificar `aplicar_tema.py:14-24` para reutilizar la guarda robusta (el cambio visual queda para Fase 3).
- Modificar `herramientas\rendimiento.py:37-43` con consulta compatible y memoria obligatoria, no cero silencioso.
- Modificar `herramientas\probar_restaurar.py:134-137` con la misma consulta.
- Modificar `herramientas\probar_teclado.ps1:29-39` para AltGr completo y atajos seguros.

- [ ] Reutilizar `ui_guard._lineas_de_comando_soffice` o extraer una única utilidad stdlib sin dependencias circulares; fallo de consulta = perfil en uso.
- [ ] Probar rama sin `wmic`, rama con proceso ilegible y perfil clon/real. Criterio: ninguna escritura con estado indeterminado.
- [ ] Ejecutar seis arranques por perfil con `rendimiento.py arranque --vueltas 6` y `pesado` sobre copia. Criterio: mediana caliente no empeora >20 % respecto a la línea base, memoria medida y sin nuevos procesos Python/Tk tras salir.
- [ ] Teclado visible: seis caracteres AltGr, raya, F y C; validar los 12 por configuración. Criterio: caracteres exactos, foco siempre en el clon y restauración de barras.

**Delegación barata sin solape:** DeepSeek A solo `rendimiento.py`; DeepSeek B solo `probar_restaurar.py` y `probar_teclado.ps1`. El principal conserva `aplicar_tema.py` y la utilidad compartida. Máximo dos trabajos activos.

### Task F2.4 Puerta de salida de Fase 2

- [ ] Suites completas en clon y real: 61 PASS esperados al añadir V49, 0 FAIL; A01–A49 y pruebas nuevas 0 FAIL; UI 0 derivas.
- [ ] `launcher.log` debe distinguir `ui limpia: sin reparar`, `deriva: reparando` y `soffice real abierto: sin tocar perfil`; sin errores.
- [ ] Logs Basic/overlay sin entradas nuevas; sin `pythonw` o `cmd` huérfanos.
- [ ] Actualizar bitácora y commit separado `perf(aquarius): lanzador y reparacion bajo demanda`.

## Fase 3 — Remodelación visual AQUARIUS y verificación real de UI

**Respaldo previo obligatorio:** perfil completo a `respaldos\perfil-<sello>-antes-aquarius-f3\user`; copia de `Dark Castle.ott`, acceso de Escritorio y fuentes visuales en `respaldos\aquarius\f3\`. La variante elegida queda escrita en `aquarius_theme.json` antes de ejecutar. No comenzar sin elección de paleta y aprobación del plan.

### Task F3.1 Identidad centralizada y plantilla nueva

**Archivos:**
- Crear `mejoras\aquarius_theme.json` con la variante elegida y equivalentes claros.
- Modificar `aplicar_tema.py`, `crear_plantilla.py`, `mejoras\ui_manifest.json`, `mejoras\ui_guard.py` e `instalar_escritura.py` para consumir esa fuente.
- Crear `%APPDATA%\LibreOffice\4\user\template\AQUARIUS.ott`; conservar `Dark Castle.ott` para reversión.
- Crear `restaurar-aquarius.ps1` para volver al respaldo pre-F3 en sandbox/real, con guarda de proceso y sin borrar `user\backup`.

- [ ] Definir pruebas de esquema/nombre/plantilla y equivalencia del manifiesto; comprobar primero que fallan con Dark Castle.
- [ ] Mapear todos los colores semánticos a propiedades LO, conservando colores de autores que ya cumplen contraste salvo ajuste necesario de la variante.
- [ ] Generar la plantilla AQUARIUS con cuerpo Automático, Segoe UI 12/150 %, estilos literarios y nuevos colores; fijarla por defecto solo en el clon durante pruebas.
- [ ] Probar reversión en sandbox: vuelve esquema, plantilla predeterminada, barra, menú y acceso pre-AQUARIUS sin tocar `user\backup`.
- [ ] Criterio: `CurrentColorScheme=AQUARIUS`, plantilla predeterminada existente, una sola definición del esquema, XCU válido tras abrir/cerrar GUI del clon y restauración R-AQUARIUS 0 FAIL.

**Delegación barata:** DeepSeek puede escribir solo las aserciones del esquema en un archivo de prueba nuevo; el principal controla JSON, generadores y restauración.

### Task F3.2 Motor, overlay y compatibilidad Dark Castle

**Archivos:**
- Modificar `mejoras\motor_escritura.py:1171,1528-1531,2000-2016,2260-2316` para tema/HTML/limpieza/adaptación.
- Modificar `mejoras\contador_overlay.py:185-215,281-284` para leer colores del JSON.
- Modificar `mejoras\Escritura.bas:1328-1366` y el instalador para sustituir el nombre del esquema, manteniendo la biblioteca interna.
- Modificar `herramientas\probar_avanzadas.py` solo en un trabajo de pruebas asignado.

- [ ] Mantener conjunto legacy + AQUARIUS para PDF/EPUB y mapas reversibles a claro; no recolorear documentos al instalar el tema.
- [ ] Copiar `aquarius_theme.json` a `user\Scripts\python` y comprobar su hash en verificación.
- [ ] Aplicar acabado de píldora elegido sin cambiar foco, geometría ni menú.
- [ ] Criterio: A06/A08/A29/A41 y exportaciones con documentos legacy y nuevos 0 FAIL; colores directos no relacionados permanecen intactos; overlay sin errores de tema ni foco.

**Delegación barata:** un trabajador puede preparar exclusivamente los casos legacy/AQUARIUS en `probar_avanzadas.py`; el principal edita motor/Basic/overlay.

### Task F3.3 Menú agrupado y textos visibles

**Archivos:**
- Modificar `mejoras\instalar_escritura.py:46-88` para submenús y etiquetas AQUARIUS.
- Modificar `mejoras\ui_manifest.json:12-25` y `ui_guard.py:415-468` para validar menús anidados sin exigir una lista plana.
- Modificar `LEEME.md` a AQUARIUS v4, conservando limitaciones reales y atajos.
- No modificar auditorías ni entradas históricas de bitácora.

- [ ] Generar la estructura aprobada con todas las macros exactamente una vez; comprobar unicidad de mnemotécnicos y persistencia tras dos instalaciones.
- [ ] Cambiar textos de diagnóstico/ayuda a AQUARIUS sin renombrar URLs Basic.
- [ ] Criterio: menú con acciones diarias visibles y resto agrupado, 0 comandos perdidos, V45/V49 y A36 verdes, UI 0 derivas.

**Delegación barata:** DeepSeek puede actualizar solo `LEEME.md` a partir del inventario final; el principal revisa que no prometa autoguardado ni pruebas todavía ausentes.

### Task F3.4 Contraste y verificación visual real

**Archivos:**
- Modificar `herramientas\contraste.py:10-70` para leer el JSON y añadir pares de la nueva variante.
- Modificar `herramientas\verificar.py` y `probar_ui_guard.py` para AQUARIUS, plantilla y hash del JSON.
- Crear `herramientas\probar_aquarius_visible.py` o ampliar `revision_visual.ps1`, con capturas en `evidencias\aquarius\`.
- Actualizar `BITACORA.md` y marcas de versión en fuentes.

- [ ] Ejecutar contraste en clon: 0 bajos/0 omitidos, incluyendo texto, selección, autores, marcas, overlay y equivalentes claros.
- [ ] Capturar Normal y Concentración, selección, comentarios, enlaces, navegador y menú abierto a 1440×900 y 1366×768.
- [ ] Repetir foco real: 20/20 muestras sin barra de estado en concentración con píldora operativa; fallback visible si se fuerza fallo; dos ventanas, Calc/Centro de inicio y salida sin huérfanos.
- [ ] Probar E-04 visible y autoguardado T1.3 en copias ODT/DOCX durante tres minutos; reabrir DOCX y comparar PDF. Si no se ejecuta la prueba visible, queda explícitamente PENDIENTE, nunca PASS.
- [ ] Abrir «Elegir tipografía» y las dos ayudas; teclear tildes y F3 en copia; verificar que diálogos no se cortan.
- [ ] Repetir suites completas, lanzador no-op, salud de perfil, arranque seis vueltas y restauración. Criterio: 0 FAIL, logs limpios, 0 derivas, 0 temporales nuevos y capturas revisadas.
- [ ] Desplegar al real solo después del pase en clon, con LO cerrado; repetir capturas y pruebas no destructivas en real. Actualizar bitácora y commit `feat(aquarius): identidad visual y verificacion de writer`.

**Delegación barata sin solape:** DeepSeek A solo `contraste.py`; DeepSeek B solo `verificar.py` + `probar_ui_guard.py`. El principal ejecuta y revisa toda la GUI. Muse Ember puede revisar capturas/resultados sin editar, pero sus hallazgos requieren comprobación local.

# 5. Criterios globales de aceptación

- Estabilidad: A32/A47/A48/A49, E-04 y dos ventanas sin pérdida de corrector, menú, foco ni vista.
- Arranque: UI limpia no cambia ningún hash ni crea respaldo; instancia existente nunca provoca escritura de perfil.
- Macros: 12 atajos correctos, AltGr íntegro, cero errores nuevos en logs y cero procesos auxiliares huérfanos.
- Regresión: todas las comprobaciones previas y nuevas en 0 FAIL; omitidos solo por decisiones del usuario o pruebas visibles marcadas pendientes con causa.
- Visual: variante elegida aplicada coherentemente a esquema, documentos nuevos, overlay, menú y textos; contraste 0/0 y capturas Normal/Concentración aprobadas.
- Reversibilidad: restauración pre-F1/F2/F3 localizada y restauración AQUARIUS probada en sandbox sin tocar copias de documentos.
- Higiene: sin nuevos temporales tras cerrar, sin cambios en instalación/bóveda/documentos y working tree revisado antes de commit.

# 6. Decisión pendiente

Elegir **A — Abismo mineral** o **B — Marea de porcelana** y aprobar o corregir este plan. Hasta entonces no se modifica ningún archivo de configuración ni se inicia la Fase 1.
