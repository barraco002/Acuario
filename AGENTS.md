# AGENTS.md: LibreOffice Dark Castle

Este proyecto mejora el LibreOffice del usuario:
- instalación en `D:\LibreOffice`;
- perfil en `%APPDATA%\LibreOffice\4\user`.

**Antes de hacer nada, lee completo `PLAN-MEJORAS-LIBREOFFICE.md`, empezando por las secciones 0 a 4.**
- Es la única fuente de verdad.
- El prompt de arranque está al final del plan.
- Anota cada paso en `BITACORA.md`.

## Reglas que no se negocian

El detalle está en la sección 2 del plan.

### LibreOffice y el perfil
- **No cierres ni mates LibreOffice ni `updater.exe`.** Si `Get-Process soffice.bin` muestra algún proceso, pide al usuario que lo cierre.
- **Prueba primero en el clon** `D:\temp\lo-pruebas\perfil`.
  - Al perfil real solo pasa lo que dio PASS en el clon.
  - Respalda el perfil real antes de cambiarlo.

### Archivos del usuario
- No toques `D:\LibreOffice`.
- No toques la bóveda `D:\OBsid\Boveda\Escritura`.
- No toques los documentos del usuario. Trabaja con copias.

### Seguridad y privacidad
- Sin funciones de IA: nada de DeepL.
- Descargas y servicios en línea solo con permiso del usuario.
- No bajes la seguridad de macros.
- No actives `Option VBASupport`.

### Cómo trabajar
- **Una sola consulta al usuario: el Gate 0.** Después, pregunta solo lo marcado «requiere permiso».
- **Cada tarea:**
  1. Hazla.
  2. Verifica su criterio de aceptación.
  3. Anótala en `BITACORA.md` con evidencia.
- **La aprobación final no es tuya:** la da Claude Code o el usuario.

### Código Python y arranque (regla del dueño, 2026-12-16)
- **No engordes `mejoras/motor_escritura.py`.** El código nuevo (por ejemplo IR, diff y parcheo UNO de la Fase 1 de Google Docs) va en módulos aparte, cargados bajo demanda solo cuando se usan.
- Se instalan en `Scripts\python\pythonpath\` (o junto a `gdocs_sync.py` si los carga `_importar_modulo_local`) y el instalador les deja el `.pyc` con `precompilar_pyc`: el Python de LibreOffice no lo escribe solo.
- Los ganchos de arranque (`OnViewCreated`, `OnFocus`) viven en `mejoras/aquarius_eventos.py` y deben seguir mínimos: nada de importar el motor ni módulos pesados en ventanas ocultas o que no son de Writer.
- Si agregas un módulo, súmalo a `instalar_escritura.py` (instalar y desinstalar), a V81/V95 de `verificar.py` y a ID04/ID05 de `probar_idempotencia.py`, y repite `rendimiento.py arranque` (T7.1, tope +20 %).

Habla con el usuario en español sencillo de Perú y sé breve.
