# Handoff — Aquarius polish (2026-12-16)

> **CERRADO el 2026-12-16 21:30.** Todo lo de §4 quedó hecho; el resultado y la
> evidencia fresca están en `BITACORA.md` (entrada «Aquarius polish Task 5»).
> Correcciones a este documento: el respaldo persistente vive en
> `%LOCALAPPDATA%\Aquarius\backups\20261216-193902-067093` (no en `respaldos\`), y
> la matriz fresca encontró A56 intermitente (carrera de un `sleep(0.55)` fijo en
> la prueba, no un fallo del motor), corregido en `herramientas\probar_avanzadas.py`.

**Para:** Claude Code (siguiente sesión)
**Proyecto:** `D:\Claude\libreoffice-dark-castle`
**Rama:** `depuracion-2026-12-13` (remoto `acuario` = https://github.com/barraco002/LibreOffice-Aquarius.git)
**Plan:** `docs/superpowers/plans/2026-12-16-aquarius-polish.md`
**Ledger SDD:** `.superpowers/sdd/2026-12-16-aquarius-polish/progress.md`

> Este handoff se escribió al cerrar la sesión que ejecutó el plan. Resume qué está
> hecho y verificado, y qué queda. No rehagas lo listado como completado sin releer
> el diff.

---

## 1. Estado en una línea

Tareas 1–4 del plan completas y ya desplegadas en el perfil real; el único cambio
sin commitear es el fix final de `mejoras/contador_overlay.py` (+20/−16 sobre
`46a3e10`). Falta: corregir docs/ledger, commit, push y el informe final al usuario.

- Último commit: `46a3e10 feat(aquarius): adaptive HUD gutter, theme overrides, and safe GDocs operations`
- Commit anterior: `55a85fc fix(counter): preserve daily and pending document word deltas`
- Working tree: `M mejoras/contador_overlay.py` (nada más)
- **Nada pusheado aún** a `acuario`.

## 2. Qué se completó

| Tarea | Estado | Evidencia principal |
|---|---|---|
| Task 1 contador/Sprint | completa, commiteada `55a85fc` | PH18, A57, A58; snapshot en `disposing` sin reentrar a UNO |
| Task 2 HUD adaptativo | completa, commiteada `46a3e10` | O13/O38/O39/O40 visibles; layout gutter/compacto/Sprint abreviado |
| Task 3 temas/Estudio/overrides | completa, commiteada `46a3e10` | IDs `rescatado:` resueltos; catálogo agrupado; apariencia e iconos independientes |
| Task 4 Google Docs Sync | completa, commiteada `46a3e10` | operación única, `op_id`, `--resp`, cierre seguro de ventana |
| Fix final Tk/Sprint | **sin commitear** | `contador_overlay.py`: se quitó `pack(before=sep_2)` que lanzaba `TclError` en cada tick con Sprint compacto; chip empaquetado si `sp and modo != "edge"` (antes deadlock micro→nunca crece, O13 `ctl=False`); controles según modo; chip GDocs solo en `full` |

Instalación real ya hecha con el código final:

- Respaldo persistente: `respaldos\20261216-193902-067093` (LO 26.8.3.1, sha256 `3d66e5fe20d1024a`).
- Hashes instalados vs fuente: `real comparados=9 distintos=0`.
- Respaldos de perfil: `respaldos\perfil-20261216-193142-antes-hud-tclfix\user` (118 archivos) y `respaldos\perfil-20261216-192841-antes-aquarius-polish`.
- Datos de usuario restaurados: `datos\progreso-hoy.json` = `{"version":2,"fecha":"2026-12-16","palabras":60,"ultimo_total":0}`; `datos\sesiones-escritura.jsonl` 12 líneas; sin `aquarius-cmd.json`/`aquarius-resp.json`; sin procesos `soffice`/`pythonw`/`updater`.

## 3. Verificación ya obtenida (re-ejecutar antes del commit)

Resultados registrados en la sesión saliente. El handoff no sustituye la
evidencia fresca: corre de nuevo la matriz y compara cuentas.

### Clon (`D:\temp\lo-pruebas\perfil`)

- `python -m compileall -q mejoras herramientas`: OK
- `probar_powerhouse`: 0 FAIL (PH01–PH21)
- `probar_overlay`: 0 FAIL / 1 OMITIDO (O13 se pide con `--visible`)
- `probar_aquarius`: 10 PASS / 0 FAIL
- `probar_lanzador`: 0 FAIL
- `rendimiento --sonda-guardas`: 0 FAIL
- `probar_ci_sintetico`: 0 FAIL
- `probar_idempotencia --con-lo --desde-clon`: 0 FAIL
- `verificar --perfil clon`: 67 PASS / 0 FAIL / 2 OMITIDO / 0 AVISO
- `probar_avanzadas --perfil clon`: A01–A58, 0 FAIL
- `probar_temporales --perfil clon`: 0 FAIL
- `probar_ui_guard`: 0 FAIL
- `ui_guard.py verificar-ui --perfil clon`: 0 deriva
- `contraste.py --xcu D:\temp\lo-pruebas\perfil\user\registrymodifications.xcu`: 0 bajos / 0 omitidos
- `salud_perfil --perfil clon`: 0 avisos

### Perfil real (`C:\Users\Joseph\AppData\Roaming\LibreOffice\4`)

- `verificar --perfil real`: 67 PASS / 0 FAIL / 2 OMITIDO / 0 AVISO
- `probar_avanzadas --perfil real`: 0 FAIL (A29 PASS; A56–A58 PASS)
- `probar_temporales --perfil real`: 0 FAIL
- `probar_ui_guard`: 0 FAIL
- `ui_guard.py verificar-ui --perfil real`: 0 deriva
- Contraste XCU real: 0 bajos / 0 omitidos
- `salud_perfil --perfil real`: 0 avisos; `soffice.bin abierto: NO`

### Pruebas visibles de GUI

`probar_overlay.py --visible`: O13, O38, O39, O40 PASS; `RESUMEN: 0 FAIL, 0 OMITIDO`.

Arnés visible con perfil real (`D:\temp\opencode\cierre-visual.ps1`):

```
writer_arrancado True      uno_texto True           pildora_visible True
foco_en_writer True        hoja_izq_px 331         capsula_derecha_px 190
capsula_no_tapa_hoja True  capsula_abajo 854       writer_abajo 899
tarjeta_abre_hacia_arriba True  foco_tras_sprint True  sprint_ensancha True
vuelve_a_compacta True     multidoc_releva_ida_y_vuelta True
oculta_minimizado True     vuelve_al_restaurar True
soffice_tras_cerrar 0      pythonw_tras_cerrar 0    lock_temporal False
```

Tecleo real + cierre inmediato (`cierre_teclado_ultimo.ps1`; la última palabra se
teclea y se cierra en <400 ms, antes del throttle):

```
metricas_tras_tecleo 4    metricas_tras_cierre 4
progreso_hoy_tras_cierre 68   ultimo_total_tras_cierre 4
ok_pendiente_persistido True
```

En la corrida previa del mismo arnés, la reapertura del ODT guardado dio
`reabierto_palabras 4`, `reabierto_hoy 64`, `progreso_hoy_reabierto 64`,
`ok_reabre_sin_doble True`. Cobertura combinada: el pendiente se persiste al
cerrar y al reabrir no se recuenta. Nota honesta: no hubo una única corrida
que validara ambas cosas a la vez.

### Veredicto Ribbon «Estilo»

No se tocó: la galería es render WYSIWYG interno (`StylesPreviewWindow`/`IconView`),
sin clave XCU que gobernar; el bug de LibreOffice 143098 figura cerrado
WORKSFORME. Documentarlo así en la bitácora/informe.

## 4. Lo que falta (en orden)

### 4.1 Corregir docs y ledger

- [ ] `BITACORA.md`: agregar entradas de Tasks 2–5 con evidencia exacta (la última entrada es de Task 1, 19:02). Incluir el veredicto del Ribbon.
- [ ] `LEEME.md`: actualizar si cambió comportamiento/atajos documentados: HUD adaptativo a gutter, catálogo de temas agrupado y filtrado, overrides de apariencia e iconos independientes, operación única de Google Docs.
- [ ] `.superpowers/sdd/2026-12-16-aquarius-polish/progress.md`: **está desactualizado**: dice Task 2 completa pero Tasks 3/4/5 «not started». Corregir: Tasks 2–4 completas, Task 5 en curso (solo queda commit/push/informe).
- [ ] Decidir qué hacer con este handoff: incluirlo en el commit de docs o dejarlo sin trackear.

### 4.2 Re-verificación mínima y commit

- [ ] `git diff --check` (hoy solo avisa LF→CRLF, esperado).
- [ ] Re-ejecutar al menos: `probar_powerhouse`, `probar_overlay`, `verificar --perfil clon`, `probar_avanzadas --perfil clon`, y las suites reales de §3 si se quiere repetir la evidencia.
- [ ] Commit del fix, p. ej. `fix(hud): avoid Tk pack errors and keep Sprint chip visible`.
- [ ] Commit de docs/bitácora si va aparte.
- [ ] `git status` limpio.
- [ ] `git push acuario depuracion-2026-12-13` (solo tras todas las validaciones).
- [ ] **No** mergear a `main`.

### 4.3 Limpieza

Borrar temporales fuera del repo cuando ya no se necesiten:
`D:\temp\opencode\cierre-visual*`, `cierre-teclado*`, `cierre_teclado*.ps1`,
`cierre_teclado_uno.py`, `run_powerhouse.ps1`, `run_real_suites.ps1`,
`dbg_*.py`, `clickdbg`, `o13dbg-*`. No tocar datos del usuario.

### 4.4 Informe final al usuario (en español)

Debe incluir:

- Archivos y cambios de HUD/Sprint.
- Resultados exactos de los casos límite.
- Veredicto de la galería «Estilo» del Ribbon.
- Salida de las suites en clon y perfil real.
- Hash del commit final y confirmación del push.
- Ideas de mejora de apariencia/temas (p. ej. miniaturas de preview por tema, badge de contraste WCAG en Estudio, presets por tipo de documento, preview del pack de iconos, tema claro/oscuro automático por horario, más modos compactos del HUD).
- Una revisión final del trabajo antes de cerrar.

## 5. Trampas y recetas (no perder tiempo)

- **Python:** `D:\LibreOffice\program\python.exe` (LO, PyUNO) **no tiene tkinter**. Suites que importan `contador_overlay` (`probar_powerhouse`, `probar_overlay`) con `C:\Users\Joseph\AppData\Local\Microsoft\WindowsApps\pythonw.exe`. Suites UNO (`verificar`, `probar_avanzadas`, `probar_temporales`, `ui_guard`) con el Python de LO.
- **Suites de LO siempre en serie**; en paralelo fallan por `ServiceManager`.
- **PowerShell 5.1:** no usar `&&`; usar `;`.
- **Antes de pruebas visibles:** snapshots de `datos\progreso-hoy.json` y `datos\sesiones-escritura.jsonl` (en `D:\temp\opencode\cierre-visual\pre-*` y `cierre-teclado\pre-*`); restaurarlos al terminar porque el documento sintético infla el conteo diario.
- **Cierre inmediato en GUI:** guardar por UNO antes de cerrar (`cierre_teclado_uno.py guardar`) para evitar el diálogo «¿Quiere guardar?»; el pendiente del throttle se valida igual.
- **No llamar UNO desde `disposing`.** El cierre inmediato con teclado se valida en GUI visible.
- **Foco real:** `SW_SHOWNOACTIVATE` no reactiva Writer; para «vuelve al restaurar» usar `SW_RESTORE` + `SetForegroundWindow` y volver a localizar la píldora.
- **Clic real:** `postMessage`/`SendMessage` no disparan bindings de Tk; usar `SetCursorPos` + `mouse_event` y restaurar el cursor.
- **Perfil real:** cerrar LibreOffice antes de instalar/verificar; el usuario autorizó cerrarlo/abrirlo («cierra y abre como quieras»).

## 6. Archivos clave

- `mejoras/contador_overlay.py` — único cambio sin commitear.
- `mejoras/motor_escritura.py` — `_EscuchaContador` (línea ~3516), `evento_foco_vista`, `evento_vista_creada`, `_reabrir_hud_si_queda_writer`.
- `mejoras/gdocs_sync.py` — `--resp`, `RastreadorOperaciones`, gating UI.
- `mejoras/estudio_temas.py` — catálogo/overrides/Estudio.
- `mejoras/ui_guard.py` — overrides workspace.
- `herramientas/probar_powerhouse.py` (PH01–PH21), `herramientas/probar_overlay.py` (O01–O40), `herramientas/probar_avanzadas.py` (A01–A58).
- `D:\temp\opencode\cierre-visual.ps1`, `cierre_visual_uno.py`, `cierre_teclado.ps1`, `cierre_teclado_ultimo.ps1`, `cierre_teclado_uno.py` — arneses visibles temporales.
