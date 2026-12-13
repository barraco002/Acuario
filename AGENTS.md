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

Habla con el usuario en español sencillo de Perú y sé breve.
