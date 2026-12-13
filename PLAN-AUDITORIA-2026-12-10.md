# Plan de auditoría y depuración — 2026-12-10

Objetivo (/goal del usuario): auditar el LibreOffice modificado (Dark Castle + Escritura v3.5b) y depurar lo que falle. Primero el plan, luego la ejecución. Reglas de `AGENTS.md`: clon primero, respaldo antes de tocar el perfil real, no tocar `D:\LibreOffice`, la bóveda ni documentos del usuario, no cerrar LO si está abierto.

## Estado de partida (medido al empezar)
- Git limpio, un commit (`97180fb`), repo privado.
- LibreOffice cerrado; versión instalada 26.8.3.1 (buildid 861effc…), la misma de v34/v35.
- Perfil real sin cambios desde el despliegue v35b (`registrymodifications.xcu` 2026-12-09 22:49), sin `crash\`, sin `SafeMode`.
- Último resultado conocido: verificar 60 PASS / 0 FAIL, suite A01–A43 0 FAIL, ui_guard 0 FAIL, verificar-ui 0 derivas.
- Hallazgos abiertos de la auditoría v35 (informes en `D:\temp\auditoria-2026-12-10\`): motor H2, H8, H10, H13, H14; Basic E-03, E-04 (sin registrar como hecho), E-07, E-08 (dudoso), E-09.

## Fase A — Línea base (solo lectura)
1. `verificar-ui` real, `verificar.py --perfil real`, `probar_ui_guard.py`.
2. Compilación de todo el Python (`py_compile`) con el Python de LO y el del sistema; pyflakes si está.
3. Revisar logs: `datos\escritura-error.log`, `launcher.log`, carpeta `crash` del clon y del real.
4. Comparar lo instalado en el perfil real con el repo (hash de `motor_escritura.py`, `Escritura.xba` vs `Escritura.bas`, `ui_guard`).

## Fase B — Revisión estática
1. Re-verificar contra el código actual cada hallazgo abierto (¿sigue? ¿línea?). Descartar los que ya no aplican, con evidencia.
2. Barrido nuevo del Basic (`Escritura.bas`): variables sin declarar, `On Error` sin `Resume`/`Exit`, `And`/`Or` que Basic no cortocircuita, llamadas al motor con retorno ignorado.
3. Barrido nuevo del motor e instalador: excepciones tragadas, escrituras no atómicas sobre archivos del usuario, rutas fijas.

## Fase C — Pruebas dinámicas en el clon
1. Clonar de nuevo si el clon está viejo o sucio (`lo.py preparar`).
2. `verificar.py --perfil clon`, `probar_avanzadas.py --perfil clon` (A01–A43).
3. Pruebas dirigidas para cada hallazgo confirmado (Python puro cuando se pueda, UNO headless si no).

## Fase D — Depuración
Por cada hallazgo confirmado, en orden de severidad: prueba que falla → arreglo → prueba pasa → suite completa en el clon sin regresión. Nuevas pruebas desde A44. Lo que exija ventana visible queda documentado, no se envía a ciegas.

## Fase E — Despliegue y cierre
1. Si todo pasa en el clon y LO sigue cerrado: respaldo `respaldos\perfil-<fecha>-antes-v36`, instalar en real, verificación fresca (verificar, suite, verificar-ui).
2. `BITACORA.md`, informe `AUDITORIA-2026-12-10.md`, commit y push al repo privado, memoria actualizada.

## Criterio de terminado
Todos los hallazgos confirmados arreglados o justificados por escrito; clon y real con 0 FAIL; evidencia en `evidencias\auditoria-v36\`.
