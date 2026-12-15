# Handoff para opencode (2026-12-13)

Copia todo lo de abajo como instrucción para opencode.

```
Eres opencode en el PC de Fermín (Windows). Proyecto: LibreOffice Aquarius.
Antes de nada lee AGENTS.md del proyecto y cúmplelo. En resumen:
- No cierres ni mates LibreOffice ni updater.exe. Si están abiertos, para y pide a Fermín que cierre LibreOffice.
- Prueba primero en el clon D:\temp\lo-pruebas\perfil. Al perfil real solo pasa lo que dio PASS en el clon.
- Respalda el perfil real antes de tocarlo.
- No toques D:\LibreOffice, la bóveda D:\OBsid\Boveda\Escritura ni documentos de Fermín.
- Anota cada paso en BITACORA.md con evidencia (comando, salida, PASS/FAIL).
- No hagas push, no toques main, no bajes la seguridad de macros.

OBJETIVO
Aplicar y probar 2 commits de la rama depuracion-2026-12-13 del repo
https://github.com/barraco002/LibreOffice-Aquarius
  dc62762  Lanzador: verificar-ui en proceso y reparar con el Python de LibreOffice
  b596eea  Píldora, motor y guardián: contador sin cifras viejas, reintentos ante archivos bloqueados, detección de LibreOffice abierto más exacta
(ambos encima de main dee4caa). Los detalles están en las 2 últimas filas de BITACORA.md.

1) TRAER LA RAMA (PowerShell)
   cd D:\Claude\libreoffice-dark-castle
   git status
     -> si hay cambios sin commitear: PARA y pregunta a Fermín.
   git remote -v
     -> si no existe el remoto "acuario":
        git remote add acuario https://github.com/barraco002/LibreOffice-Aquarius.git
   git fetch acuario
   git checkout depuracion-2026-12-13
     -> si la rama local no existe:
        git checkout -b depuracion-2026-12-13 acuario/depuracion-2026-12-13
   git merge --ff-only acuario/depuracion-2026-12-13
   git log --oneline -3
     -> arriba debe verse el commit del handoff, luego b596eea y luego dc62762.

2) QUÉ CAMBIA (para que sepas qué mirar)
   a) mejoras\lanzador_aquarius.py: al arrancar, verificar-ui ya no abre otro python.exe;
      carga mejoras\ui_guard.py y llama a verificar() en el mismo proceso (verificar_en_proceso).
      Mismo contrato: 0 = UI limpia, 2 = deriva (repara), None = fallo (no repara y arranca igual).
      reparar-ui sigue siendo un subproceso.
   b) reparar-aquarius.cmd: usa D:\LibreOffice\program\python.exe si existe; si no, python del PATH;
      si no, py -3.
   c) mejoras\contador_overlay.py, Pildora.leer_datos: el mtime del contador.json solo se marca como
      leído si el JSON cargó bien. Antes, una lectura a medio escribir dejaba la píldora con la cifra
      vieja hasta el siguiente cambio.
   d) mejoras\motor_escritura.py: nueva _reemplazar_con_reintentos().
      - _emitir (contador.json): si Windows lo tiene bloqueado porque la píldora lo está leyendo,
        reintenta 6 veces cada 20 ms; si sigue bloqueado borra el .tmp y reemite a los 0,45 s.
        Antes la cifra se perdía y quedaba un contador.json.<hilo>.tmp huérfano.
      - _escribir_atomico (exportar nota a Obsidian): reintenta 10 veces cada 50 ms; si sigue
        bloqueada da un error claro y deja la nota anterior intacta, sin .tmp.
   e) mejoras\ui_guard.py, soffice_usa_perfil: compara con límite de palabra (el clon "perfil" ya no
      casa con "perfil-restaurar") y decodifica la URL de UserInstallation (%20, acentos), para no dar
      por cerrado un LibreOffice que usa un perfil con espacios o tildes.
   Tests nuevos: L13a-c (probar_lanzador), O29-O31 (probar_overlay), S3j-S3l (rendimiento --sonda-guardas).
   Ojo: motor_escritura.py, contador_overlay.py y ui_guard.py se COPIAN al perfil
   (user\Scripts\python) con instalar_escritura.py; hasta reinstalar, LibreOffice usa los viejos.

3) PRUEBAS QUE NO NECESITAN LIBREOFFICE (Python del sistema)
   python herramientas\probar_lanzador.py
     -> esperado 0 FAIL, con L13a, L13b y L13c en PASS.
   python herramientas\probar_overlay.py
     -> esperado 0 FAIL (O13 sale OMITIDO si no se pasa --visible), con O29, O30 y O31 en PASS.
   python herramientas\rendimiento.py --sonda-guardas
     -> esperado 0 FAIL, con S3j, S3k y S3l en PASS.
   Si algo falla aquí: PARA, anótalo en BITACORA.md y avísame qué salió.

4) COMPROBAR QUE LIBREOFFICE ESTÁ CERRADO
   Get-Process soffice*, updater -ErrorAction SilentlyContinue
   Si sale algún proceso: PARA y pide a Fermín que cierre LibreOffice. No lo cierres tú.

5) CLON PRIMERO (Python de LibreOffice)
   D:\LibreOffice\program\python.exe mejoras\instalar_escritura.py --perfil clon --boveda D:\OBsid\Boveda\Escritura --datos D:\Claude\libreoffice-dark-castle\datos
   D:\LibreOffice\program\python.exe herramientas\verificar.py --perfil clon
   D:\LibreOffice\program\python.exe herramientas\probar_avanzadas.py --perfil clon
   D:\LibreOffice\program\python.exe herramientas\probar_ui_guard.py
   Todo debe dar 0 FAIL. Si algo falla: PARA, anótalo y no pases al perfil real.

6) RESPALDO DEL PERFIL REAL (LibreOffice cerrado)
   $f = Get-Date -Format yyyyMMdd-HHmmss
   $dst = "D:\Claude\libreoffice-dark-castle\respaldos\perfil-$f-antes-depuracion-nube\user"
   robocopy "$env:APPDATA\LibreOffice\4\user" $dst /E /COPY:DAT /R:1 /W:1
   Comprueba: mismo número de archivos en origen y copia, y el mismo SHA-256 de
   registrymodifications.xcu (Get-FileHash). Anota la ruta del respaldo en BITACORA.md.

7) PERFIL REAL
   D:\LibreOffice\program\python.exe mejoras\instalar_escritura.py --perfil real --boveda D:\OBsid\Boveda\Escritura --datos D:\Claude\libreoffice-dark-castle\datos
   D:\LibreOffice\program\python.exe mejoras\ui_guard.py verificar-ui --perfil real
     -> 0 derivas.
   D:\LibreOffice\program\python.exe herramientas\verificar.py --perfil real
     -> 0 FAIL.
   D:\LibreOffice\program\python.exe herramientas\probar_avanzadas.py --perfil real
     -> 0 FAIL.

8) PRUEBA REAL CON FERMÍN (pídesela; no la fuerces tú)
   - Que abra Writer con su acceso directo de siempre (Abrir-Escritura-Aquarius): debe abrir igual o
     un poco más rápido, con la píldora visible.
   - Que escriba unas frases rápido: la cifra de la píldora sube sin quedarse atrás.
   - Después, que cierre Writer. Comprueba que en la carpeta del contador.json no quedan archivos
     contador.json.*.tmp.
   - No pruebes la exportación a Obsidian sobre la bóveda real (ya está cubierta por O31).

9) CÓMO DESHACER
   - Perfil: con LibreOffice cerrado,
     robocopy "<ruta del respaldo del paso 6>" "$env:APPDATA\LibreOffice\4\user" /MIR /COPY:DAT /R:1 /W:1
   - Código: git checkout main (el código anterior). La rama queda intacta en GitHub.

AL TERMINAR
Añade una fila a BITACORA.md con los resultados (PASS/FAIL por paso y ruta del respaldo) y
haz un commit local en la rama. No hagas push sin preguntar a Fermín.

PENDIENTE QUE NO SE TOCÓ (decisión de Fermín)
contador_overlay.py main() llama a ctypes.windll.shcore.SetProcessDpiAwarenessContext, que no
existe en shcore (está en user32), así que siempre cae a SetProcessDPIAware. Corregirlo cambia cómo
se coloca la píldora en pantallas con escala o varios monitores. Solo tócalo si Fermín ve la
píldora borrosa o mal colocada, y pruébalo en pantalla antes de dejarlo.
```
