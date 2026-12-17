# Aquarius Reliability and UX Polish Implementation Plan

> **For agentic workers:** Use `superpowers:executing-plans` to implement this plan task-by-task. Every production change follows TDD (RED before GREEN). The user authorized autonomous execution without intermediate “what next?” pauses.

**Goal:** Improve the existing Aquarius theme/appearance selector, Google-Docs-style counter/Sprint, and Google Docs Sync, fixing verified correctness losses without replacing their current architecture.

**Architecture:** Keep the UNO event bridge, tkinter overlay/Estudio/Google Docs UI, current theme JSON, and local PKCE/Drive backend. Isolate counter arithmetic and geometry as pure helpers; connect them to the live UI only after unit tests pass. Theme and GDocs UI changes preserve existing storage/API formats and add coverage to current test harnesses.

**Tech Stack:** Python 3.14 system test runner, LibreOffice Python/PyUNO 3.13, Tkinter, Win32 helpers, JSON/JSONL, existing mock HTTP transport. No new runtime dependencies.

**Spec:** `docs/superpowers/specs/2026-12-16-aquarius-polish-design.md`

## Global Constraints
- Product is LibreOffice 26.8.3.1 on Windows 10; do not touch `D:\LibreOffice`, the real Obsidian vault, or real user documents.
- Test first in `D:\temp\lo-pruebas\perfil`; before real-profile install, require LibreOffice closed and a complete verified backup.
- No new dependencies, no new remote services, no broader OAuth scopes; Google HTTP tests use mocks only.
- Preserve old theme JSON and Google link/token formats; do not silently overwrite local/remote edits.
- Keep appearance (application chrome), theme/paper colors, icon pack, and workspace as independent choices. Theme selection may load its suggested icon pack; toggling appearance alone must not rewrite paper colors, icon pack, or save a duplicate preset.
- A live HUD must not cover the visible page when a margin/gutter exists; when it does not, adapt/collapse without leaving the screen. It must not steal Writer focus.
- Do not patch/hide LibreOffice’s internal `StylesPreviewWindow` gallery.

## Review Focus
1. First positive edit/paste on a new calendar day must count while the file contains yesterday’s total — test in Task 1.
2. A throttled edit followed by retarget must be committed once to its source; a live GUI close after keyboard input must retain the final delta — Task 1 A57 plus Task 5 visible close test.
3. Sprint growth, horizontal page panning, small/partially off-screen windows, and popups larger than the monitor must not cover the text or clip — test in Task 2.
4. A rescued theme ID with accents/spaces and changing only app appearance must resolve/apply without changing paper colors or cloning a preset — test in Task 3.
5. A GDocs operation completing after a slow mock response or after its window closes must update safely, never double-submit, and leave an actionable status — test in Task 4.

---

### Task 1: Counter deltas, midnight rollover, and listener lifecycle

**Files:**
- Modify `mejoras/herramientas_prosa.py` (daily-progress state helper and schema).
- Modify `mejoras/motor_escritura.py` (`_EscuchaContador` event/debounce, retarget, disposing, `_emitir`).
- Modify `herramientas/probar_powerhouse.py` (pure progress tests).
- Modify `herramientas/probar_avanzadas.py` (UNO integration cases).

**Interfaces:**
- Keep `actualizar_progreso_hoy` as the single pure arithmetic seam, but revise its parameters/state to distinguish a fresh listener baseline from a live date transition; return JSON-serializable state plus integer day count.
- Add a listener snapshot/flush seam so a pending update carries its document generation/source; do not let an old queued timer read a new `self.doc`.

- [ ] Add failing PH18 cases: old-day total 1000 → new day total 1005 yields +5; positive first-day block of 1000 counts; fresh listener on a pre-existing 1000-word file counts +0; deletion clamps at zero; same-day state read after process restart preserves count; missing/corrupt state reconstructs from history without counting pre-existing text.
- [ ] Run `python herramientas\probar_powerhouse.py`; confirm PH18 fails for the current midnight case.
- [ ] Implement versioned/legacy-compatible daily state and correct live-vs-fresh baseline semantics.
- [ ] Add failing listener tests: update scheduled within throttle then retarget A→B; ensure A’s delta persists once, B’s pre-existing words add zero, B’s next edit adds its delta, and a stale callback cannot overwrite B. Add an UNO close/reopen persistence test after the pending metrics have been observed.
- [ ] Run those focused tests and observe failures before code changes.
- [ ] Implement source-generation timers, synchronous word-count snapshots in modification callbacks, drain-before-retarget, and local-only disposing persistence; no UNO calls from a disposed document. Task 5 separately exercises real keyboard input followed by immediate GUI close to check the event-delivery boundary.
- [ ] Run `probar_powerhouse.py` and `D:\LibreOffice\program\python.exe herramientas\probar_avanzadas.py --perfil clon`; require PH18 and the new counter cases PASS, A01–A56 unchanged PASS.
- [ ] Commit `fix(counter): preserve day and pending document deltas`.

### Task 2: HUD and Sprint fit the available writing gutter

**Files:**
- Modify `mejoras/contador_overlay.py` (layout calculation, compact Sprint presentation, work-area clamp, popup geometry).
- Modify `herramientas/probar_overlay.py` (pure layout tests and visible O13).
- Modify `herramientas/probar_avanzadas.py` only if a UNO measurement seam is required.

**Interfaces:**
- Implement `calcular_rect_pagina_visible(rect_writer, view_rect, page_width_100mm, visible_width_twips, scroll_x_twips) -> (left, top, right, bottom) | None` in `contador_overlay.py`. `view_rect` is `getContainerWindow().getPosSize()` in screen coordinates (external measurement: it coincides with `getLocationOnScreen()`), with a relative-origin fallback for headless `(0,0)` values. Derive pixels-per-twip as `view_width_px / visible_width_twips`, and subtract the horizontal scroll field before centering the current page. Invalid/zero ViewData returns None.
- Implement `calcular_layout_hud(rect_writer, rect_pagina, area_trabajo, ancho_solicitado, alto_solicitado, posicion="izquierda", ancho_minimo=44, elevacion=10) -> (x, y, ancho, alto, confianza)` in `contador_overlay.py`.
- All rectangles are `(left, top, right, bottom)` in physical screen pixels. With a visible page rect, prefer the user-selected safe gutter and shrink to its available width; `centro` centers within the larger gutter. If neither gutter can hold `ancho_minimo`, return a 44px edge capsule with `confianza=False`. If page geometry is unavailable, cap to 240px and mark confidence false. Always cap width/height to the monitor work area.
- `motor_escritura.py` adds `page_geometry={view_rect, page_width_100mm, visible_width_twips, scroll_x_twips}` to metrics JSON using `getViewData()` fields 3/5 and current PageStyle width. If parsing/validation fails, use the explicitly marked compact fallback, never assume the full gutter. The current headless UNO probe returns zero ViewData fields; visible geometry verification remains mandatory in Task 5.

- [ ] Add failing tests for: idle and active Sprint width vs visible page edge; a page panned left; no gutter; narrow Writer window; multi-monitor with negative coordinates; HUD/popup wider/taller than work area. Assert right/bottom are on-screen and no page intersection when a gutter exists.
- [ ] Run focused overlay tests and observe failures.
- [ ] Probe the current visible Writer/UNO/Win32 geometry using a synthetic document and `PrintWindow`; use only APIs available in LibreOffice 26.8.3.1.
- [ ] Implement an adaptive compact capsule; keep the main word figure prominent, but abbreviate active Sprint content to the available width. Put secondary values/actions in the upward popup when width is constrained.
- [ ] Cap popup dimensions to work area and add internal scrolling/reflow when content exceeds it; keep the bottom anchor and no-activate behavior.
- [ ] Run `python herramientas\probar_overlay.py` and `python herramientas\probar_overlay.py --visible`; require O13, O35–O37 and new rectangle assertions all PASS.
- [ ] Run the synthetic visible Writer test at 1440×900 and 1366×768, with idle Sprint and active Sprint; capture HUD + sheet and assert rectangle nonintersection.
- [ ] Commit `fix(hud): adapt capsule and popups to page gutter`.

### Task 3: Theme catalog, appearance separation, and rescued-theme resolution

**Files:**
- Modify `mejoras/estudio_temas.py` (resolver/listing/UI/state application).
- Modify `mejoras/ui_guard.py` (workspace schema/effective manifest appearance and icon overrides).
- Modify `mejoras/motor_escritura.py` (live application using effective workspace overrides).
- Modify `herramientas/probar_powerhouse.py`, `herramientas/probar_aquarius.py`, and `herramientas/probar_ui_guard.py` for pure behavior and XCU/workspace outcomes.

**Interfaces:**
- `resolver_tema()` must accept both raw rescued names and public `rescatado:<name>` IDs returned by `listar_temas()`.
- Keep the existing root theme schema (`palettes`, `custom_presets`, `rescued_schemes`) and preset IDs; store explicit `application_appearance_override` (null/1/2) and `symbol_style_override` (null/string) in the existing workspace JSON, defaulting to null for legacy profiles.
- `construir_manifiesto_efectivo()` resolves each override independently; `cambiar_tema_powerhouse()` preserves explicit overrides, while a reset returns to the selected theme’s recommendations.
- Add `apariencia_efectiva(estado_workspace, tema_obj) -> int` in `estudio_temas.py`; all launchers (including Google Docs UI) use it.
- Add `agrupar_filtrar_temas(temas, consulta="") -> dict[str, list[dict]]` in `estudio_temas.py`, separate from Tk construction.

- [ ] Add failing tests proving every `listar_temas()` ID round-trips through `resolver_tema()`, including rescued names with spaces/accents and name collisions.
- [ ] Add failing tests proving changing only application appearance or icon pack does not create/update a custom preset or alter `DocColor`/`FontColor`; palette selection respects explicit overrides; resetting overrides restores theme recommendations.
- [ ] Add failing tests for catalog grouping/filtering (Included / My presets / Rescued), custom preset replacement/removal guards, and contrast warning for low-contrast custom pair.
- [ ] Implement resolver compatibility, scrollable/grouped/filterable catalog, explicit separate appearance/icon controls, and apply only requested state; custom palette is written only on an explicit Save preset action.
- [ ] Verify all six bundled themes and custom/rescued themes remain selectable and `ui_guard` still sees valid workspace/theme IDs.
- [ ] Run `python herramientas\probar_powerhouse.py`, `python herramientas\probar_aquarius.py`, and `D:\LibreOffice\program\python.exe herramientas\probar_ui_guard.py`; require all current plus new theme checks PASS.
- [ ] Capture Estudio screenshots with base/custom/rescued catalogs and light/dark appearance; inspect persistence after close/reopen.
- [ ] Commit `feat(themes): separate appearance and improve preset catalog`.

### Task 4: Google Docs Sync status and action safety

**Files:**
- Modify `mejoras/gdocs_sync.py` (UI operation lifecycle, response/status polling, callback guards).
- Modify `mejoras/contador_overlay.py` and/or `mejoras/motor_escritura.py` only if necessary to expose the current sync state consistently.
- Modify `herramientas/probar_powerhouse.py` for mock HTTP/state-machine/UI helper cases.

**Interfaces:**
- Consumes `estudio_temas.apariencia_efectiva(estado_workspace, tema_obj)` from Task 3 for the manager’s light/dark palette.
- Keep OAuth/Drive public functions and existing token/link JSON formats stable; reuse the current `aquarius-resp.json` bridge and add `--resp` to `gdocs_sync.py` launched by Writer.
- Add an operation tracker with state/result/error and operation ID; only one mutation (connect/create/push/pull/resolve) may be active at a time.
- A closed Tk window must ignore late worker results without touching dead widgets. A response is correlated to the command/operation before updating state.

- [ ] Add failing mock tests for slow success, error, token refresh failure, double-click duplicate, conflict resolution result, and completion after UI close.
- [ ] Run focused tests and observe failures.
- [ ] Implement busy-state button disabling and real result consumption (replace fixed 1.4–1.7 s-only refresh); keep actionable status/error and no extra network calls.
- [ ] Keep old local/remote conflict rules and verify backups still occur before a pull that changes the local document.
- [ ] Run PH14–PH16 and new sync tests with mocked transport; no real OAuth/browser/network calls.
- [ ] Capture dark/light manager states (connected, syncing, error/conflict) using synthetic data.
- [ ] Commit `feat(gdocs): report sync results and guard duplicate actions`.

### Task 5: Documentation, integrated clone verification, and real deployment

**Files:**
- Modify `LEEME.md`, `BITACORA.md`, tests only for any confirmed regression discovered in this phase.

- [ ] Run `python -m compileall -q mejoras herramientas`.
- [ ] Run full offline suite: `python herramientas\probar_powerhouse.py`, `python herramientas\probar_overlay.py`, `python herramientas\probar_aquarius.py`, `python herramientas\probar_lanzador.py`, `python herramientas\rendimiento.py --sonda-guardas`, `D:\LibreOffice\program\python.exe herramientas\probar_ci_sintetico.py`, `D:\LibreOffice\program\python.exe herramientas\probar_idempotencia.py --con-lo --desde-clon`, and `D:\LibreOffice\program\python.exe herramientas\contraste.py --xcu D:\temp\lo-pruebas\perfil\user\registrymodifications.xcu`.
- [ ] With LO closed, install in clone; run `verificar.py --perfil clon`, `probar_avanzadas.py --perfil clon`, `probar_temporales.py --perfil clon`, `probar_ui_guard.py`, `ui_guard.py verificar-ui --perfil clon`, `salud_perfil.py --perfil clon`; require 0 FAIL, 0 drift, 0 health warnings, contrast 0 low/0 omitted.
- [ ] Before real install, confirm no `soffice.bin`/updater; create full backup and verify file count + XCU SHA-256.
- [ ] Install to real profile; verify source-installed hashes; run same real-profile suites; take real UI captures with a disposable synthetic document (never user text), test theme selection, active Sprint/counter no overlap, Google Docs mock status (not real account/network), type via the Writer window then close immediately while a trailing metric update may be pending, minimize/focus/close, and verify daily progress on reopen plus 0 auxiliary processes/locks.
- [ ] Remove only the test-created document, screenshots, command/response and test progress/session records; preserve unrelated user data.
- [ ] Update docs/bitácora with exact evidence. `git diff --check`, clean status, commit final integration, push branch only after every gate passes.

## Decision log
- Builder-check question answered from existing UI: icon pack remains an independent preference; theme selection preselects the theme’s recommended pack, but toggling application appearance alone does not change it.
- Design-skill opt-out: the user instructed autonomous execution and explicitly said not to stop for “what next”; implement the chosen approach without intermediate approval prompts. Keep project safety gates (clone first, backup, no real profile while LO open).