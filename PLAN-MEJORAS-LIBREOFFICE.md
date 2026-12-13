# Plan maestro: LibreOffice al máximo (calidad de vida y funciones)

**Versión 1.1. Fecha: 2026-12-05.** Lo preparó Claude Code (Opus 5.5) para que lo ejecute **otro agente**.
**Novedades de la 1.1:** la Fase 0 ya está hecha (§3.6), y se corrigieron recetas con lo aprendido: T5.2, T6.1, B10, Apéndice C y trampas 17 a 19.
**Carpeta del proyecto:** `D:\Claude\libreoffice-dark-castle`. Todas las rutas relativas de este plan parten de ahí.

> **Agente ejecutor:** lee completas las secciones 0 a 4 antes de tocar nada. Este archivo es la única fuente de verdad. Si algo del sistema no coincide con lo que dice aquí, detente en esa tarea, anótalo en `BITACORA.md` y sigue con la siguiente tarea independiente.

---

## Índice

0. [Objetivo](#0-objetivo)
1. [Cómo trabajar](#1-cómo-trabajar)
2. [Reglas duras](#2-reglas-duras-no-negociables)
3. [Estado actual verificado](#3-estado-actual-verificado-el-2026-12-05)
4. [Mapa de fases](#4-mapa-de-fases)
5. [Fase 0: preparación, respaldo, arnés y listas candidatas](#fase-0--preparación-respaldo-arnés-y-listas-candidatas-p0)
6. [Gate 0: consulta única al usuario](#gate-0--consulta-única-al-usuario-p0)
7. [Fases 1 a 9](#fase-1--ajustes-de-calidad-de-vida-p0)
8. [Apéndice A: rutas de configuración verificadas](#apéndice-a--rutas-de-configuración-verificadas-en-26271)
9. [Apéndice B: recetas técnicas](#apéndice-b--recetas-técnicas)
10. [Apéndice C: comprobaciones de `verificar.py`](#apéndice-c--comprobaciones-de-verificarpy)
11. [Apéndice D: trampas conocidas](#apéndice-d--trampas-conocidas-ya-pisadas)
12. [Apéndice E: riesgos](#apéndice-e--riesgos-y-mitigación)
13. [Apéndice F: qué NO hacer](#apéndice-f--qué-no-hacer-ideas-descartadas)
14. [Definición de terminado](#definición-de-terminado-global)
15. [Prompt de arranque](#prompt-de-arranque-para-el-agente)

---

## 0. Objetivo

Dejar el LibreOffice del usuario cómodo y potente para sus dos usos reales, sobre todo en Writer:

1. **Escritura creativa.** Escribe relatos de terror en Obsidian (bóveda `D:\OBsid\Boveda\Escritura`, tema «Dark Castle»). Necesita:
   - concentración;
   - sprints de palabras, como su plugin de Obsidian;
   - un puente con Obsidian en Markdown;
   - raya de diálogo;
   - tildes que se le escapan (escribe «sotano», «cadaver», «cancion»).
2. **Trabajos de Derecho (UNFV).** Necesita:
   - una plantilla APA 7;
   - un PDF limpio para imprimir;
   - frases legales frecuentes;
   - ortografía de español de Perú.

A eso se suma calidad de vida general:
- autoguardado;
- menos avisos;
- más pasos para deshacer;
- accesibilidad del tema oscuro.

**Todo debe ser reversible.**

El usuario **ya aprobó** el estilo visual (tema Dark Castle). Prefiere una sola aprobación y luego construcción autónoma. No quiere funciones de IA.

---

## 1. Cómo trabajar

- **Orden:** Fase 0 → Gate 0 → Fases 1 a 9, en ese orden (el mapa de la §4 explica las dependencias).
- **Prioridades:**
  - **P0:** obligatoria.
  - **P1:** recomendada.
  - **P2:** si sobra tiempo.
  - **P3:** experimento con tope de 60 minutos. Si no sale robusto, se descarta y se documenta.
- **Ciclo por tarea:** hacer → verificar el criterio de aceptación (**CA**) → anotar en `BITACORA.md`. Cada entrada lleva fecha y hora, ID de tarea, comandos clave, evidencia y PASS/FAIL.
- **Si un paso falla 2 veces seguidas:**
  1. Revierte esa tarea.
  2. Márcala como **BLOQUEADA** con el error exacto.
  3. Sigue con otra tarea independiente.

  No improvises cambios fuera del plan.
- **«Hecho» solo con evidencia:** la salida de `herramientas\verificar.py`, un PDF inspeccionado o una captura en `evidencias\`.
- **Con el usuario:** español sencillo de Perú, breve. Solo se le pregunta en el **Gate 0** y en lo marcado «**requiere permiso**».
- **Entorno:** Windows 10 y PowerShell 5.1.
  - No uses `&&`: usa `;` o `if ($?) { }`.
  - Git Bash también está disponible.
- **Dos Python distintos:**
  - **Python de LibreOffice** (`D:\LibreOffice\program\python.exe`): para todo lo que use `import uno`.
  - **Python del sistema** (`python` 3.14.6, trae `pymupdf` 1.28.2): para analizar PDF, CSV y textos. Importa con `import pymupdf`; el nombre `fitz` está obsoleto.
- **Revisión final:** la hace Claude Code o el usuario (ver T9.6). El agente ejecutor no se da a sí mismo la aprobación final.

---

## 2. Reglas duras (no negociables)

| # | Regla | Motivo |
|---|---|---|
| R1 | Antes de modificar el **perfil real**, `Get-Process soffice.bin` debe salir vacío. Si LibreOffice está abierto, pide al usuario que lo cierre. **Nunca lo mates**: puede tener trabajo sin guardar. | Al cerrarse, LO reescribe `registrymodifications.xcu` y borra lo que no reconoce. |
| R2 | Toda prueba va primero en el **perfil clon** (`D:\temp\lo-pruebas\perfil`). Al perfil real solo pasa lo que ya dio PASS en el clon. | Proteger el perfil real. |
| R3 | Antes de cada fase que toque el perfil real, haz un respaldo completo y prepara su script de reversión. | Reversibilidad. |
| R4 | Nunca lances `soffice --headless` ni `--convert-to` con el perfil real mientras la interfaz gráfica (GUI) esté abierta. Siempre `-env:UserInstallation=` con el clon. | El comando se desvía a la instancia abierta. |
| R5 | No modifiques `D:\LibreOffice`, que es la instalación. Todo va en el perfil del usuario. | Las actualizaciones reemplazan la instalación. |
| R6 | No mates `updater.exe`, el actualizador de LO (se ejecuta desde `D:\temp\lu*.tmp\`). | El 2026-12-05 actualizó solo de 26.2.6.3 a 26.2.7.1 en el segundo arranque, y el tema sobrevivió. |
| R7 | **Sin funciones de IA.** No configures DeepL (`/org.openoffice.Office.Linguistic/Translation/Deepl`) ni nada parecido. | Preferencia firme del usuario. |
| R8 | **Requiere permiso:** toda descarga (antes di archivo, origen y tamaño) y todo servicio en línea que reciba texto del usuario. | Privacidad y seguridad. |
| R9 | La bóveda real de Obsidian es de **solo lectura** para pruebas. Copia las notas a `D:\temp\lo-pruebas\boveda`. | No dañar notas. |
| R10 | Los documentos del usuario son de solo lectura; trabaja sobre copias. Ejemplo: la tesis `D:\Ultimo tesis (viudas corregido).docx`. | No dañar trabajos. |
| R11 | No bajes la seguridad de macros: `MacroSecurityLevel` se queda en 2. | Las macros de «Mis macros» ya son de confianza. |
| R12 | No cambies las asociaciones de archivos ni el registro de Windows. | Alcance. |
| R13 | No pises atajos existentes: revísalos con `herramientas\atajos_libres.py`. El teclado es **Latinoamericano** (`0000080a`) y en Windows AltGr equivale a Ctrl+Alt. Con AltGr, este teclado solo escribe `@` (tecla Q), `~` (tecla `+`), `\` (tecla `'`), `¬` (tecla a la izquierda del 1) y las teclas muertas `` ` `` (tecla `}`) y `^` (tecla `{`). Shift+AltGr no escribe nada y la tecla `-` no tiene carácter con AltGr (verificado con `ToUnicodeEx` el 2026-12-05). Tras asignar atajos, comprueba que esos seis caracteres se siguen escribiendo (T4.9). | Evitar que un atajo se trague caracteres. |
| R14 | Sin `push` a remotos. Opcional: `git init` local en la carpeta del proyecto, ignorando `respaldo*` y `evidencias`. | Alcance. |

---

## 3. Estado actual (verificado el 2026-12-05)

### 3.1 Sistema

| Elemento | Valor |
|---|---|
| LibreOffice | `D:\LibreOffice`, versión **26.2.7.1** (canal `LOOnlineUpdater`; se actualiza solo) |
| Perfil real | `C:\Users\Joseph\AppData\Roaming\LibreOffice\4\user` (`%APPDATA%\LibreOffice\4\user`) |
| Java | Eclipse Adoptium JDK 21.0.12, detectado y elegido por LO |
| Diccionarios | `dict-es` con `es_PE.dic` (ortografía), `hyph_es.dic` (silabeo) y `th_es_v2` (sinónimos) |
| Teclado | Latinoamericano (es-PE y es-MX) |
| Interfaz | Español (`ooLocale=es`, único idioma instalado). Los atajos están en español: ver la trampa 16 del Apéndice D |
| Obsidian | Bóveda `D:\OBsid\Boveda\Escritura`: 7 notas `.md`, unos 104 KB. Plugins activos: lineage, obsidian-word-sprint, obsidian-fullscreen-plugin. `cm-typewriter-scroll-obsidian` está instalado pero desactivado |
| Tesis | `D:\Ultimo tesis (viudas corregido).docx` (395 KB). Texto plano en `D:\deepseek harness\tesis\texto-vigente.md` (72 KB) |
| Fuente del documento | Segoe UI (Inter no está instalada) |

### 3.2 Hecho y verificado: no rehacer

**Tema Dark Castle** (copia del tema de Obsidian del usuario):
- Esquema de colores «Dark Castle» para interfaz y documento, apariencia oscura e íconos Colibre (dark).
- Plantilla por defecto de Writer `Dark Castle.ott`:
  - Segoe UI 12, interlineado 1,5;
  - Título 1 en `#BAE67E`; Títulos 2 a 6 en `#FF000F`;
  - «Énfasis» y «Énfasis fuerte» en `#4DBCED`; enlaces en `#FF8040`;
  - el cuerpo queda en color «Automático», que en pantalla se ve `#FFD580` y al imprimir sale negro.
- Scripts: `aplicar_tema.py`, `crear_plantilla.py`, `restaurar-original.ps1`.
- Evidencia: `captura-writer-dark-castle.jpg` y `captura-opciones-apariencia.jpg`.
- Sobrevivió a la actualización de 26.2.6 a 26.2.7.

### 3.3 Preparado y probado a medias: NO aplicado al perfil real

| Archivo | Qué hace | Estado real |
|---|---|---|
| `mejoras\Escritura.bas` | Biblioteca Basic «Escritura»: `ModoConcentracion`, `SprintDeEscritura`, `ExportarAObsidian`, `AbrirNotaDeObsidian`, `InsertarRaya` | Se instala y carga. **Dos fallos confirmados**, ver abajo. Nada de interfaz probado. |
| `mejoras\instalar_escritura.py` | Instala la biblioteca, 5 atajos y el menú «Escritura» entre Herramientas y Ventana | **PASS en perfil temporal:** biblioteca en `user\basic\Escritura`, atajos en `registrymodifications.xcu`, menú en `config\soffice.cfg\modules\swriter\menubar\menubar.xml` |
| `mejoras\crear_plantilla_apa.py` | Plantilla «Trabajo académico APA 7» | **PASS en perfil temporal:** PDF A4 (595×842 pt), Times New Roman 12, título centrado en negrita, número de página arriba a la derecha |

**Fallos confirmados en `Escritura.bas`** (prueba real con el proveedor de scripts):

1. **`NombreSinExtension` usa `InStrRev`.** En LibreOffice Basic, sin `Option VBASupport 1`, esa función **falla en silencio y devuelve cadena vacía**: `NombreSinExtension("capitulo.uno.odt")` dio `""`. Un bucle manual con `Mid` funciona y devuelve `capitulo.uno`. Se arregla en T4.1. **No actives VBASupport.**
2. **`ThisComponent` no es el documento de prueba** cuando la macro se invoca desde Python: `EsWriter()` dio `False` y `PalabrasActuales()` dio `0`. Hay que separar la lógica (recibe `oDoc`) de la interfaz (usa `ThisComponent`) en T4.1.
3. Dato verificado: `documento.WordCount` sí devuelve el número de palabras (5 en la prueba).

### 3.4 Respaldos existentes

- `respaldo-perfil-2026-12-05\user`: perfil **de fábrica**, antes del tema.
- `respaldo-perfil-antes-de-mejoras`: perfil **con tema**, antes de las mejoras. Es el punto de retorno de este plan.

### 3.5 Herramientas ya disponibles (`herramientas\`)

| Script | Uso |
|---|---|
| `esquema.py` | `python herramientas\esquema.py Prop1 Prop2` (Python del sistema). Da la ruta completa, el tipo y el valor por defecto de cada propiedad en el esquema instalado. **Úsalo antes de escribir cualquier ajuste.** |
| `atajos_libres.py` | Python de LO con un soffice escuchando en el pipe `darkcastle`. Lista qué ocupa cada Ctrl+Alt+Shift+letra en Writer y a nivel global. Verificado: **todas libres salvo `V`** (pegar sin formato). El 2026-12-05 se volvió a comprobar en una copia del perfil: Ctrl+Alt+Shift+F, S, M, O, P, T y H y Ctrl+Alt+- están libres en Writer y a nivel global. |
| `crear_muestra.py` | Python de LO con el pipe `darkcastle`. Crea un `.odt` de muestra desde una plantilla. Uso: `crear_muestra.py <plantilla.ott> <salida.odt>`. |

> Los scripts ya existentes se conectan por el pipe **`darkcastle`**. Los nuevos deben aceptar `--pipe` y `--perfil`.

### 3.6 Fase 0 ya ejecutada (2026-12-05)

DeepSeek Harness no pudo ejecutarla porque la cuenta de River no tiene saldo (error 402). La hizo Claude Code, y está anotada en `BITACORA.md`. **El agente ejecutor no la repite**: solo corre `verificar.py --perfil clon` para confirmar la línea base.

| Tarea | Resultado |
|---|---|
| T0.1 | LO 26.2.7.1 cerrado. Existen todos los archivos de la §3 |
| T0.2 | Respaldo `respaldos\perfil-20261205-0321` (58 de 58 archivos) |
| T0.3 | Clon `D:\temp\lo-pruebas\perfil` (58 archivos) |
| T0.4 | 7 notas (101 KB) en `D:\temp\lo-pruebas\boveda`. `tesis-copia.docx` y `texto-vigente.md` en `D:\temp\lo-pruebas\docs` |
| T0.5 | `lo.py`, `verificar.py`, `verificar_pdf.py`, `contraste.py` y `ventana.ps1` probados. Línea base del clon sin Gate: 7 PASS, 23 FAIL, 18 OMITIDO. Captura en `evidencias\fase0-ventana-clon.png` |
| T0.6 | `listas\tildes.csv` (354 filas), `listas\nombres-propios.csv` (33) y `listas\frases-legales.csv` (30). Las genera `herramientas\listas_candidatas.py`. La columna `nota` marca las palabras que también son inglesas |

Uso del arnés:
- `verificar.py` y `listas_candidatas.py` arrancan su propio soffice sin ventana y lo cierran al terminar. No los corras a la vez sobre el mismo perfil.
- Las respuestas del Gate van en `datos\gate.json`. El formato está en la cabecera de `verificar.py`.
- `lo.Sesion(perfil, pipe)` abre y cierra soffice. Úsala en los scripts nuevos.

---

## 4. Mapa de fases

| Fase | Qué | Prioridad | Esfuerzo | ¿Toca el perfil real? | Depende de |
|---|---|---|---|---|---|
| 0 | Preparación, respaldo, clon, arnés de pruebas y listas candidatas | P0 | M | Solo respaldo | — |
| Gate 0 | Consulta única al usuario | P0 | S | No | 0 |
| 1 | Ajustes de calidad de vida | P0 | S | Sí | Gate |
| 2 | Fidelidad del puente con Obsidian (Markdown) | P1 | S | No | 0 |
| 3 | Plantillas | P1/P2 | M | Sí | Gate |
| 4 | Biblioteca «Escritura» v2, atajos, menú y barra | P0/P1 | L | Sí | 2, 3 |
| 5 | Idioma y corrección (diccionario, tildes, autotexto, LanguageTool) | P1 | M | Sí | Gate |
| 6 | Apariencia y accesibilidad | P1 | M | Sí | Gate |
| 7 | Rendimiento y estabilidad | P2 | S | No | 1 |
| 8 | Experimentos avanzados | P3 | M | Según resultado | 4 |
| 9 | Verificación integral y entrega | P0 | M | Solo lectura | todas |

---

## Fase 0 — Preparación, respaldo, arnés y listas candidatas (P0)

**T0.1 Inventario.**
1. Ejecuta `Get-Process soffice*`.
2. Lee la versión con `(Get-Item D:\LibreOffice\program\soffice.bin).VersionInfo.ProductVersion`.
3. Comprueba que existen todos los archivos de la §3.
4. **CA:** todo existe. Si la versión no es 26.2.7.x, vuelve a resolver con `esquema.py` cada ruta del Apéndice A antes de usarla.

**T0.2 Respaldo del perfil real.** Requiere LO cerrado (R1).
```powershell
$sello = Get-Date -Format "yyyyMMdd-HHmm"
New-Item -ItemType Directory -Force "D:\Claude\libreoffice-dark-castle\respaldos\perfil-$sello" | Out-Null
Copy-Item -Recurse "$env:APPDATA\LibreOffice\4\user" "D:\Claude\libreoffice-dark-castle\respaldos\perfil-$sello\user"
```
**CA:** la copia tiene el mismo número de archivos que el original.

**T0.3 Perfil clon de pruebas.**
```powershell
Remove-Item -Recurse -Force D:\temp\lo-pruebas\perfil -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force D:\temp\lo-pruebas\perfil | Out-Null
Copy-Item -Recurse "$env:APPDATA\LibreOffice\4\user" "D:\temp\lo-pruebas\perfil\user"
```
La URL del clon es `file:///D:/temp/lo-pruebas/perfil`; apunta a la carpeta que contiene `user`. Al ser una copia del perfil real, el clon ya tiene el tema y no muestra el diálogo de bienvenida.

**T0.4 Datos de prueba** (R9 y R10):
- Copia `D:\OBsid\Boveda\Escritura\**\*.md` a `D:\temp\lo-pruebas\boveda\`, conservando la estructura.
- Copia la tesis a `D:\temp\lo-pruebas\docs\tesis-copia.docx`.
- Copia `texto-vigente.md` a `D:\temp\lo-pruebas\docs\`.

**T0.5 Arnés de pruebas** (scripts nuevos en `herramientas\`):

| Script | Contenido |
|---|---|
| `lo.py` | Funciones `pv()`, `conectar(pipe)`, `terminar(ctx)`, `config(ctx, ruta, escribir)` y `ejecutar_macro(ctx, nombre, args)`. Ver B1, B2 y B7. |
| `verificar.py` | Python de LO. Corre las comprobaciones del Apéndice C contra el perfil indicado (`--perfil clon|real`, por defecto `clon`) e imprime `PASS/FAIL/OMITIDO  ID  descripción`. Código de salida = número de FAIL. Con `--perfil real`, **se niega a correr** si hay un `soffice.bin` abierto (R1 y R4). |
| `verificar_pdf.py` | Python del sistema con `pymupdf`. Revisa tamaño de página, márgenes, fuentes y posiciones (ver Fase 3). |
| `contraste.py` | Python del sistema. Calcula el contraste WCAG de los pares de colores del tema (fórmula en B13). |
| `ventana.ps1` | Funciones `Set-LOWindowSize` (tamaño fijo sin robar el foco), `Save-LOScreenshot` (solo la ventana de LO, con PrintWindow), `Test-LOForeground`, `Send-LOKeys` (SendKeys; se niega si la ventana activa no es LO) y `Show-LOWindow` (enfoca; solo si el usuario no está usando la PC). Ver B12 y trampa 20. |

**CA:** `verificar.py --perfil clon` corre y da la línea base: las comprobaciones del tema en PASS y las mejoras en FAIL u OMITIDO, como se espera.

**T0.6 Listas candidatas** (solo lectura). Se preparan **antes** del Gate para que el usuario las apruebe en la misma consulta. Detalle en la Fase 5:
- `listas\tildes.csv`: `incorrecta;correcta;frecuencia;origen`.
- `listas\nombres-propios.csv`: `palabra;frecuencia;contexto`.
- `listas\frases-legales.csv`: `abreviatura;frase;frecuencia`.

**CA:** las 3 listas existen, tienen encabezado y contienen al menos 5 filas, o la razón de por qué hay menos.

---

## Gate 0 — Consulta única al usuario (P0)

Envía **un solo mensaje** con este contenido (adáptalo, pero no le agregues preguntas) y adjunta las 3 listas. El usuario puede responder «todo lo recomendado» o cambiar números sueltos. Anota sus respuestas en `BITACORA.md` y, desde ahí, **no vuelvas a preguntar** salvo lo marcado «requiere permiso».

> Voy a mejorar tu LibreOffice. Dime qué activo (entre paréntesis, lo que te recomiendo):
> 1. **Autoguardado del propio archivo cada 2 minutos**, como Obsidian. Ojo: también guarda los .docx que modifiques en LibreOffice. *(Sí)*
> 2. **Comillas latinas « »** al escribir comillas. *(Sí)*
> 3. **Corrección automática de tildes** con la lista adjunta `tildes.csv` (por ejemplo sotano → sótano). Borra las filas que no quieras. *(Sí)*
> 4. **Diccionario personal** con los nombres de tus relatos y de la tesis (`nombres-propios.csv`), para que no salgan subrayados en rojo. *(Sí)*
> 5. **Textos automáticos** para frases legales frecuentes de tu tesis (`frases-legales.csv`): escribes la abreviatura y pulsas F3. *(Sí)*
> 6. **Corrector gramatical LanguageTool:**
>    a) no;
>    b) local en tu PC (hay que descargarlo, unos cientos de MB; usa el Java que ya tienes; tu texto no sale de la PC; consume RAM mientras está activo);
>    c) en línea (tu texto se envía a languagetool.org).
>    *(a o b)*
> 7. **Plantillas extra:**
>    a) manuscrito literario para enviar relatos;
>    b) escrito judicial peruano;
>    c) ninguna.
>    *(a y b)*
> 8. **Barra «Escritura» compacta**, con solo lo que usas al escribir. *(Sí)*
> 9. **Accesibilidad:** rejilla de Calc, marcas de formato y bordes un poco más visibles, para cumplir el contraste mínimo WCAG. *(Sí)*
> 10. **Diálogos de abrir y guardar oscuros** (los de LibreOffice) en vez de los de Windows, que son claros pero tienen accesos rápidos. *(No)*

Mapa de respuestas a tareas:
- G1 → T1.1;
- G2 → T1.1;
- G3 → T5.3;
- G4 → T5.2;
- G5 → T5.4;
- G6 → T5.5;
- G7 → T3.3 y T3.4;
- G8 → T4.8;
- G9 → T6.1;
- G10 → T6.4.

---

## Fase 1 — Ajustes de calidad de vida (P0)

**T1.1 Script `mejoras\aplicar_ajustes.py`.**
- **Método preferido:** la API de configuración de UNO (`ConfigurationUpdateAccess`, ver B2), con un soffice sin interfaz (headless) apuntando al perfil destino: primero el clon y luego el real, con la GUI cerrada.
- **Plan B:** editar el XML siguiendo el patrón de `aplicar_tema.py` (ver B3).
- El script debe ser idempotente y aceptar `--perfil` y las respuestas del Gate (por ejemplo `--sin-autoguardado`, `--sin-comillas`).

| Ruta | Propiedad | Tipo | Valor | Gate | Efecto |
|---|---|---|---|---|---|
| `/org.openoffice.Office.Recovery/AutoSave` | `Enabled` | boolean | `true` | — | Información de recuperación activa (ya viene así por defecto) |
| `/org.openoffice.Office.Recovery/AutoSave` | `TimeIntervall` | int | `2` | — | Cada 2 minutos (por defecto 10) |
| `/org.openoffice.Office.Recovery/AutoSave` | `UserAutoSaveEnabled` | boolean | `true` | G1 | Guarda el propio archivo, como Obsidian |
| `/org.openoffice.Office.Common/Save/Document` | `CreateBackup` | boolean | `true` | — | Copia de seguridad al guardar (ya por defecto; dejarlo explícito) |
| `/org.openoffice.Office.Common/Save/Document` | `WarnAlienFormat` | boolean | `false` | — | Quita el aviso «¿mantener formato?» al guardar en Word |
| `/org.openoffice.Office.Common/Undo` | `Steps` | int | `500` | — | 500 pasos para deshacer (por defecto 100) |
| `/org.openoffice.Office.Common/History` | `PickListSize` | int | `50` | — | 50 documentos recientes (por defecto 25) |
| `/org.openoffice.Office.Common/Misc` | `ShowTipOfTheDay` | boolean | `false` | — | Sin «Consejo del día» |
| `/org.openoffice.Office.Common/Misc` | `ShowDonation` | boolean | `false` | — | Sin botón de donación |
| `/org.openoffice.Office.Common/Misc` | `MacroRecorderMode` | boolean | `true` | — (P2) | Activa Herramientas > Macros > Grabar |
| `/org.openoffice.Office.Common/Filter/PDF/Export` | `ViewPDFAfterExport` | boolean | `true` | — | Abre el PDF al exportar |
| `/org.openoffice.Office.Writer/Content/Display` | `TextBoundaries` | boolean | `false` | — | Página limpia, sin esquinas guía |
| `/org.openoffice.Office.Writer/Content/Display` | `ShowOutlineContentVisibilityButton` | boolean | `true` | — | Botón para plegar títulos, como en Obsidian |
| `/org.openoffice.Office.Common/AutoCorrect` | `ReplaceDoubleQuote` | boolean | `true` | G2 | Sustituir comillas |
| `/org.openoffice.Office.Common/AutoCorrect` | `DoubleQuoteAtStart` | int | `171` («) | G2 | Comilla de apertura |
| `/org.openoffice.Office.Common/AutoCorrect` | `DoubleQuoteAtEnd` | int | `187` (») | G2 | Comilla de cierre |

**No tocar:**
- `UseOnlyWhiteDocBackground`: debe seguir en `false` o se rompe el tema.
- `CurrentColorScheme` y `LibreOfficeTheme`.
- Skia, OpenCL y VCL.
- `MacroSecurityLevel`.
- Java.
- DeepL.

**T1.2 Prueba de persistencia** (la trampa clave). Aplica los ajustes al clon y luego **abre y cierra la GUI con el clon**:
```powershell
Start-Process D:\LibreOffice\program\soffice.exe -ArgumentList "-env:UserInstallation=file:///D:/temp/lo-pruebas/perfil","--writer"
```
Ciérrala de forma normal y vuelve a leer cada valor con `ConfigurationAccess`.

**CA:** los 16 valores, o los que correspondan según el Gate, siguen tal cual.

**T1.3 Prueba del autoguardado** (solo si G1 es Sí). En la GUI del clon:
1. Abre una **copia** `.odt` y una **copia** `.docx`.
2. Modifica ambas y espera 3 minutos.

**CA:**
- La fecha de modificación de los archivos cambió.
- El `.docx` sigue abriéndose bien.
- Si el `.docx` sufre cambios de formato visibles, anótalo y avísalo en el informe final.

**T1.4 Aplicar al perfil real** con LO cerrado: respaldo (T0.2), ejecutar el script y repetir T1.2 sobre el perfil real.

**CA:**
- `verificar.py --perfil real` da PASS en V10 a V25.
- Captura de Writer con las flechas de plegado visibles junto a los títulos.

**Reversión:** `mejoras\revertir_ajustes.py` restablece cada propiedad a su valor por defecto del esquema (los que da `esquema.py`). Como alternativa, restaura `registrymodifications.xcu` desde el respaldo de T0.2.

---

## Fase 2 — Fidelidad del puente con Obsidian (P1)

LibreOffice 26.2 importa **y** exporta Markdown de serie. Está verificado en `writer.xcd`: filtro `Markdown`, flags `IMPORT EXPORT ALIEN`, extensiones `md markdown`. Hay que medir qué se pierde **antes** de dejar que el usuario exporte encima de sus notas.

**T2.1 Ida y vuelta sobre las copias** de `D:\temp\lo-pruebas\boveda`:
1. Para cada `.md`: `loadComponentFromURL` con `FilterName=Markdown` y `Hidden=True`.
2. `storeToURL` a `D:\temp\lo-pruebas\idayvuelta\<nombre>.md` con `FilterName=Markdown`.

**T2.2 Comparación.** Con Python del sistema y `difflib`, compara original contra exportado. Clasifica cada rasgo **presente en el original**:
- propiedades YAML (`---` al inicio);
- `[[wikienlaces]]` y `![[incrustados]]`;
- `#etiquetas`;
- callouts `> [!nota]`;
- tareas `- [ ]`;
- `==resaltado==`;
- comentarios `%% %%`;
- tablas;
- bloques de código;
- negrita y cursiva;
- títulos;
- listas;
- saltos de línea simples;
- raya y comillas;
- caracteres acentuados.

Cada rasgo queda como **se conserva**, **cambia** o **se pierde**.

**T2.3 Informe** en `evidencias\fidelidad-obsidian.md`, con la tabla y ejemplos.

**CA:** la tabla cubre todos los rasgos presentes en las 7 notas. Las conclusiones alimentan T4.2 (avisos de la macro) y el `LEEME.md`.

> **Prohibido** probar la exportación contra `D:\OBsid\Boveda\Escritura` (R9).

---

## Fase 3 — Plantillas (P1/P2)

Todas se instalan en `%APPDATA%\LibreOffice\4\user\template\` (equivale a «Mis plantillas»). Recetas en B8.

**T3.1 APA 7 completa (P1).** Amplía `mejoras\crear_plantilla_apa.py`, que ya tiene A4, márgenes de 2,54 cm, Times New Roman 12, doble espacio, sangría de 1,27 cm, niveles de título APA, número de página arriba a la derecha y los estilos «Referencias APA» (sangría francesa) y «Cita en bloque APA».

Agrega:
1. **Portada de estudiante APA 7**, centrada y a doble espacio, con campos de marcador (`com.sun.star.text.TextField.JumpEdit`, propiedad `PlaceHolder`):
   - título en negrita, a 3 o 4 líneas del borde superior;
   - una línea en blanco;
   - nombre del autor;
   - «Universidad Nacional Federico Villarreal»;
   - facultad o escuela;
   - curso;
   - docente;
   - fecha.

   Después, un salto de página.
2. **Página 2:** el título repetido como Título 1 y un párrafo de «Cuerpo de texto».
3. **Página final:** salto de página, «Referencias» como Título 1 y un ejemplo en el estilo «Referencias APA».
4. Guárdala como `Trabajo académico APA 7.ott`.

**CA** con `verificar_pdf.py`, renderizando un documento creado desde la plantilla:
- página A4;
- en un párrafo de cuerpo de varias líneas, la segunda línea empieza en x ≈ 72 pt (±3) y la primera en x ≈ 108 pt (sangría de 1,27 cm);
- fuente TimesNewRoman, 12 pt;
- distancia entre líneas del cuerpo de unos 27 a 28 pt (doble espacio);
- número de página arriba a la derecha en **todas** las páginas;
- en Referencias, la segunda línea de cada entrada con x ≈ 108 pt (sangría francesa).

**T3.2 Extras de Dark Castle (P2).**
1. En `crear_plantilla.py`, agrega el estilo de párrafo «Separador de escena»: centrado, con espacio de 0,4 cm arriba y abajo, para escribir `* * *`.
2. Regenera `Dark Castle.ott` sin cambiar lo que ya existe; la ruta del archivo es la misma.

**CA:** una muestra hecha con `crear_muestra.py` se ve igual que `captura-writer-dark-castle.jpg` y además trae el estilo nuevo.

**T3.3 Manuscrito literario (P2, solo si G7a).** Formato estándar de manuscrito:
- Times New Roman 12, doble espacio, márgenes de 2,54 cm, sangría de 1,27 cm;
- encabezado a la derecha con «Apellido / TÍTULO / número de página»;
- en la primera página, contacto arriba a la izquierda y cantidad de palabras arriba a la derecha (marcadores);
- título centrado a media página;
- estilo «Separador de escena» con `#` centrado;
- `FIN` al final.

Guárdala como `Manuscrito literario.ott`.

**T3.4 Escrito judicial peruano (P2, solo si G7b).** A4, una fuente de 12 pt e interlineado 1,5. Lleva marcadores con esta estructura:
1. Expediente N.°, Especialista, Cuaderno, Escrito N.°.
2. **Sumilla**, alineada a la derecha y en negrita.
3. «SEÑOR JUEZ DEL … JUZGADO …:».
4. Identificación: nombre, DNI, domicilio procesal y casilla electrónica.
5. Cuerpo que empieza con «Que, …».
6. «POR TANTO:» y «A usted, señor Juez, pido …».
7. «OTROSÍ DIGO:».
8. «ANEXOS:» (1-A, 1-B…).
9. Lugar y fecha.
10. Firma con la colegiatura del abogado.

Guárdala como `Escrito judicial.ott`. Indica en el `LEEME.md` que es una estructura habitual y que el usuario debe revisarla según el juzgado.

**CA común:**
- Cada plantilla se renderiza a PDF sin errores.
- Aparece en Archivo > Nuevo > Plantillas > Mis plantillas (captura).

---

## Fase 4 — Biblioteca «Escritura» v2, atajos, menú y barra (P0/P1)

**T4.1 Arreglos y estructura** (P0):
1. **Quita `InStrRev`.** Renombra `NombreSinExtension` a `SinExtension(s)` y usa un bucle con `Mid` de derecha a izquierda (probado). No actives VBASupport. Agrega también la función auxiliar `MarcaDeTiempo()`, que devuelve `AAAAMMDD-HHMMSS` (ver T4.2), porque la usan T4.2, T4.3 y T4.4.
2. **Separa la lógica de la interfaz.** Cada función que se pueda probar recibe el documento como parámetro, y cada `Sub` de interfaz llama `Funcion(ThisComponent, …)`. Por ejemplo:
   - `PalabrasDe(oDoc) As Long`;
   - `SanearNombre(s) As String`;
   - `ExportarMarkdown(oDoc, sRuta) As String`, que devuelve `""` si salió bien o el mensaje de error.
3. **Rutas parametrizadas:** el instalador sustituye `{{BOVEDA}}` (por defecto `D:\OBsid\Boveda\Escritura`) y `{{DATOS}}` (por defecto `D:\Claude\libreoffice-dark-castle\datos`). En las pruebas, `{{BOVEDA}}` apunta a la bóveda de prueba.
4. **Modo concentración por ventana.** Guarda el estado de cada marco (frame) en dos arreglos globales: marcos y listas de elementos ocultos. Busca el marco con `EqualUnoObjects`. Así no se mezclan dos documentos.

**T4.2 `ExportarAObsidian` robusto** (P0):
- **Nombre saneado:** reemplaza `\ / : * ? " < > |` por `-`, recorta espacios y puntos finales, máximo 150 caracteres; si queda vacío, «Sin título».
- **Antes de reemplazar una nota existente:** pide confirmación (ya lo hace) **y** copia la nota a `{{DATOS}}\respaldos-notas\<nombre>-<AAAAMMDD-HHMMSS>.md`.
- **Si el documento salió de la bóveda** (`ThisComponent.URL` empieza con la URL de `{{BOVEDA}}`), avisa qué se pierde según el informe de la Fase 2.
- **Fechas en Basic:** arma la marca de tiempo con `Year/Month/Day/Hour/Minute/Second` y `Right("0" & x, 2)`. No uses `Format(…,"nn")`.

**T4.3 Sprint con registro** (P1). Al terminar el sprint, agrega una línea UTF-8 a `{{DATOS}}\registro-sprints.csv` con:

`fecha;hora_inicio;minutos;palabras;palabras_por_minuto;documento`

Usa `com.sun.star.ucb.SimpleFileAccess` y `com.sun.star.io.TextOutputStream` con `Encoding="UTF-8"`. No uses `Open … For Append`, que escribe en ANSI. El progreso en vivo es el experimento S2.

**T4.4 `ExportarPDFParaImprimir`** (P1). Saca un PDF con títulos y énfasis en color automático (negro al imprimir) **sin tocar el original**:
```basic
Sub ExportarPDFParaImprimir
	If Not EsWriter() Then Exit Sub
	Dim oDoc As Object : oDoc = ThisComponent
	If Not oDoc.hasLocation() Then
		MsgBox "Guarda el documento primero (Ctrl+G) para saber dónde dejar el PDF.", 48, "PDF para imprimir"
		Exit Sub
	End If
	Dim sBase As String, sPdf As String, sTmp As String
	sBase = SinExtension(ConvertFromURL(oDoc.getURL()))
	sPdf = ConvertToURL(sBase & " (para imprimir).pdf")
	sTmp = ConvertToURL(Environ("TEMP") & "\lo-impresion-" & MarcaDeTiempo() & ".odt")
	Dim a1(0) As New com.sun.star.beans.PropertyValue
	a1(0).Name = "FilterName" : a1(0).Value = "writer8"
	oDoc.storeToURL(sTmp, a1())                 ' copia; el original no cambia de ruta ni de estado
	Dim a2(0) As New com.sun.star.beans.PropertyValue
	a2(0).Name = "Hidden" : a2(0).Value = True
	Dim oCopia As Object : oCopia = StarDesktop.loadComponentFromURL(sTmp, "_blank", 0, a2())
	QuitarColoresTema(oCopia)                   ' estilos con colores de Dark Castle -> CharColor = -1 (automático)
	Dim a3(0) As New com.sun.star.beans.PropertyValue
	a3(0).Name = "FilterName" : a3(0).Value = "writer_pdf_Export"
	oCopia.storeToURL(sPdf, a3())
	oCopia.close(True)
	Kill sTmp
	CreateUnoService("com.sun.star.system.SystemShellExecute").execute(sPdf, "", com.sun.star.system.SystemShellExecuteFlags.URIS_ONLY)
End Sub
```
`QuitarColoresTema` recorre `ParagraphStyles` y `CharacterStyles`. Cuando `CharColor` es uno de `&HBAE67E`, `&HFF000F`, `&H4DBCED`, `&HFF8040` o `&HFFD580`, lo cambia a `-1`. Envuelve el recorrido en `On Error Resume Next`.

**CA:**
- En el PDF, el texto de los títulos sale en negro (revisa el color de los spans con `pymupdf`).
- El documento original sigue igual: misma URL, y el estado de «modificado» no cambia.

**T4.5 `AlternarTema`** (P1, con un experimento de 30 minutos). Cambia entre Dark Castle y el tema claro:

| Propiedad | Dark Castle | Claro |
|---|---|---|
| `CurrentColorScheme` | `"Dark Castle"` | `"COLOR_SCHEME_LIBREOFFICE_LIGHT"` |
| `ApplicationAppearance` | `2` | `1` |
| `UseOnlyWhiteDocBackground` | `False` | `True` |
| `SymbolStyle` | `colibre_dark` | `colibre` |

Los esquemas de fábrica son `COLOR_SCHEME_LIBREOFFICE_AUTOMATIC` (el valor de la instalación), `COLOR_SCHEME_LIBREOFFICE_LIGHT` y `COLOR_SCHEME_LIBREOFFICE_DARK` (verificado en `main.xcd`).

Se hace con `ConfigurationUpdateAccess` desde Basic (receta en B2-Basic) y `commitChanges()`. Comprueba si el cambio se ve al instante.
- Si se ve: PASS.
- Si no: la macro muestra «Reinicia LibreOffice para ver el cambio». Documenta cuál de las dos opciones ocurrió.

**T4.6 `NuevoTrabajoAPA`** (P1), más `NuevoManuscrito` y `NuevoEscritoJudicial` si G7. Abren la plantilla con `AsTemplate=True`. La ruta se arma con `PathSubstitution`:
```basic
sUser = CreateUnoService("com.sun.star.util.PathSubstitution").substituteVariables("$(user)", True)
sUrl = ConvertToURL(ConvertFromURL(sUser) & "\template\Trabajo académico APA 7.ott")
```
Construye siempre las URL con `ConvertToURL` a partir de una ruta del sistema, porque hay espacios y tildes.

**T4.7 `AyudaEscritura`** (P1). Un `MsgBox` con la tabla de atajos de T4.8 y estos atajos que ya trae su LibreOffice en español. Todos se verificaron el 2026-12-05 con `getCommandByKeyEvent` en una copia del perfil:

| Atajo | Acción |
|---|---|
| Ctrl+N / Ctrl+K / Ctrl+S | Negrita / cursiva / subrayado (atajos en español) |
| Ctrl+G | Guardar |
| Ctrl+B | Barra de búsqueda |
| Ctrl+F10 | Mostrar u ocultar marcas de formato |
| Ctrl+Shift+J | Pantalla completa |
| F5 | Navegador (como el esquema de Obsidian) |
| Shift+Esc | Buscar comandos |
| Ctrl+Alt+Shift+V | Pegar sin formato |
| Ctrl+M | Quitar formato directo |
| Ctrl+F7 | Sinónimos |
| F3 | Expandir autotexto |
| `:---:` + espacio | Raya «—» |

**T4.8 Instalador v2** (`mejoras\instalar_escritura.py`), partiendo de la versión probada:
- **Conflictos de atajos:** si un atajo ya está ocupado por algo que no es «Escritura», en Writer o a nivel global (`com.sun.star.ui.GlobalAcceleratorConfiguration`), **aborta** (salvo `--forzar`) y lo informa.
- **Parámetros:** `--pipe`, `--boveda`, `--datos`, `--barra` (G8) y `--desinstalar`. Este último quita la biblioteca, los atajos (`removeKeyEvent`), el menú y la barra.
- **Idempotente:** se puede ejecutar varias veces sin duplicar nada.
- **Barra «Escritura» (G8):** `private:resource/toolbar/custom_toolbar_escritura`, con `UIName` «Escritura». Lleva:
  - el cuadro de estilos `.uno:StyleApply`;
  - `.uno:Bold`, `.uno:Italic`;
  - las macros de concentración, sprint, exportar a Obsidian y PDF para imprimir;
  - `.uno:WordCountDialog` y `.uno:Navigator`.

  Las macros no tienen ícono, así que se muestran con texto. Comprueba que se ve legible en el tema.

Atajos finales. Todos están libres en 26.2.7.1 según `atajos_libres.py`; vuelve a comprobarlo con el instalador.

| Acción | Atajo | Macro |
|---|---|---|
| Modo concentración | Ctrl+Alt+Shift+F | `ModoConcentracion` |
| Sprint (iniciar o terminar) | Ctrl+Alt+Shift+S | `SprintDeEscritura` |
| Exportar a Obsidian | Ctrl+Alt+Shift+M | `ExportarAObsidian` |
| Abrir nota de Obsidian | Ctrl+Alt+Shift+O | `AbrirNotaDeObsidian` |
| PDF para imprimir | Ctrl+Alt+Shift+P | `ExportarPDFParaImprimir` |
| Tema claro u oscuro | Ctrl+Alt+Shift+T | `AlternarTema` |
| Ayuda de Escritura | Ctrl+Alt+Shift+H | `AyudaEscritura` |
| Raya de diálogo «—» | Ctrl+Alt+- | `InsertarRaya` |

El menú «Escritura» lleva todas las entradas con separadores lógicos, más «Nuevo trabajo APA 7…» (y las plantillas de G7) y «Ayuda de Escritura».

**T4.9 Pruebas:**
1. **Lógica.** Con `ejecutar_macro()` (B7) y un documento de prueba **pasado como parámetro**. Comprueba **valores**, no solo que no haya excepción: los errores de Basic invocados así se tragan y devuelven vacío.
   - `SanearNombre('a/b:c?')` debe dar `'a-b-c-'`.
   - `PalabrasDe(doc)` debe coincidir con `doc.WordCount`.
   - `ExportarMarkdown` a la bóveda **de prueba** debe crear el `.md`.
2. **Interfaz.** GUI del clon con `--accept` y SendKeys (B12). Antes de cada `Send-LOKeys`, `Test-LOForeground` debe dar verdadero; si el usuario está usando la PC, no robes el foco: valida por UNO y anota «sin teclado» (trampa 20).
   - concentración: oculta las barras y luego las restaura; compruébalo con `LayoutManager.isElementVisible` vía UNO;
   - sprint: aparecen los diálogos y se escribe la línea del CSV;
   - exportar y abrir con la bóveda de prueba;
   - raya: se inserta «—»;
   - PDF para imprimir;
   - alternar tema: captura antes y después.
3. **AltGr (R13).** Después de instalar los atajos, en un documento del clon cada combinación debe escribir su carácter. En SendKeys, `+`, `{` y `}` se escapan entre llaves.

   | Carácter | Teclas | `Send-LOKeys` |
   |---|---|---|
   | `@` | AltGr+Q | `"^%q"` |
   | `~` | AltGr+`+` | `"^%{+}"` |
   | `\` | AltGr+`'` | `"^%'"` |
   | `` ` `` | AltGr+`}` y luego espacio | `"^%{}} "` |
   | `^` | AltGr+`{` y luego espacio | `"^%{{} "` |

   Sexto carácter, fuera de la tabla porque lleva una barra vertical: `¬` sale con AltGr + la tecla a la izquierda del 1. En SendKeys es `"^%|"`, sin escapar.

   **CA:** los seis caracteres aparecen en el texto del documento; léelo por UNO con `doc.Text.String`.
4. **CA:** todo PASS en `verificar.py` (V30 a V45) y capturas en `evidencias\escritura\`.

---

## Fase 5 — Idioma y corrección (P1)

Recetas en B10 y B11.

**T5.1 Comprobación base** (P1). Con `LinguServiceManager`, locale `es-PE`:
- `isValid("sótano")` debe dar `True`;
- `isValid("sotano")` debe dar `False`;
- `getThesaurus().queryMeanings("casa", …)` no debe venir vacío;
- el silabeo debe funcionar.

Además, el idioma por defecto de los documentos debe ser Español (Perú), como ya se ve en la barra de estado.

**T5.2 Diccionario personal (G4).** Se genera en T0.6 desde las copias de la bóveda y `texto-vigente.md`.
- **Candidatas:** palabras que empiezan con mayúscula, de 3 o más letras, que no son todo mayúsculas, y que no son válidas ni tal cual ni en minúscula.
- **Frecuencia:** 2 o más, o que aparezcan en el nombre de una nota.
- **Excluir** las que solo fallan por una tilde, porque esas van a T5.3.
- **Al aplicar:** este perfil **no tiene `standard.dic`**. Crea un diccionario propio `escritura.dic` (es-PE, positivo) con la receta B10.
  1. `createDictionary`, `addDictionary`, `setActive(True)`, `add` y `store()`.
  2. **Agrega `escritura.dic` a `ActiveDictionaries`** (`/org.openoffice.Office.Linguistic/General/DictionaryList`). Si no, queda desactivado al reiniciar LO.

  Se verificó en un perfil de prueba. Para revertir: quítalo de `ActiveDictionaries` y borra `user\wordbook\escritura.dic`.
- **CA:** cada palabra aprobada da `isValid=True` (con la lista de diccionarios activa). Si no se cumple, compruébalo en la GUI: sin subrayado rojo y con captura.

**T5.3 Tildes automáticas (G3).** Algoritmo de T0.6:
1. Toma tokens `[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+` de 3 o más letras, sin tilde, en minúscula.
2. Descarta los que el diccionario da por **válidos**. Así se excluyen solos los ambiguos como esta/está, mas/más, el/él, si/sí, publico/público o termino/término.
3. Para cada uno, toma las alternativas de `spell(w)` cuya versión sin tildes es igual a `w`. **Solo se acepta si hay exactamente una.**
4. Añade una lista base de omisiones frecuentes que pasen el mismo filtro: después, también, además, así, aquí, ahí, allí, jamás, según, través, día(s), país, raíz, ningún, algún, común, razón, corazón, canción, línea, página, cadáver, sótano, habitación, sillón, vacía, párrafo, método, debería, podría, tendría.
5. **Al aplicar:** escribe las entradas aprobadas en el archivo de autocorrección del usuario (B11).
6. **CA:**
   - escribir `sotano␣` da `sótano␣` en la GUI del clon;
   - escribir `Despues␣` a inicio de frase da `Después␣` (revisa cómo maneja las mayúsculas y anótalo);
   - `esta␣`, `mas␣` y `el␣` **no** cambian.

**T5.4 Autotexto legal (G5).**
1. Desde la copia de `texto-vigente.md`, saca n-gramas de 3 a 7 palabras que no empiecen ni terminen en palabra vacía (de, la, el, los, las, y, en, a, que, del, por, con, para, se, su, al, lo, un, una).
2. Quédate con los de frecuencia 4 o más y longitud de 20 caracteres o más.
3. Quita los contenidos en uno más largo con la misma frecuencia.
4. Toma los 30 mejores según frecuencia × longitud.
5. La abreviatura son las iniciales en minúscula, única y sin chocar con autotextos existentes.
6. **Al aplicar:** usa `com.sun.star.text.AutoTextContainer`. Busca en `ElementNames` el grupo que empieza con `mytexts` y llama `insertNewByName(abrev, título, rangoDeTexto)`. El rango sale de un documento oculto.
7. **CA:** las entradas aparecen vía UNO, y en la GUI la abreviatura + F3 se expande.

**T5.5 LanguageTool (G6).** Solo según la respuesta:
- **a) No:** no tocar nada.
- **b) Local.** **Requiere permiso** (R8): antes de descargar, confirma en la web oficial (`languagetool.org`) la URL del paquete y su tamaño exacto, y díselo al usuario.
  1. Descomprímelo en `D:\LanguageTool`.
  2. El servidor se arranca con `java -cp languagetool-server.jar org.languagetool.server.HTTPServer --port 8081 --allow-origin`.
  3. Por la RAM (el usuario ya tuvo problemas de memoria), **no** lo pongas al iniciar Windows. Agrega una entrada de menú «Escritura > Iniciar corrector gramatical» que lo arranque oculto bajo demanda.
  4. Configuración en `/org.openoffice.Office.Linguistic/GrammarChecking/LanguageTool`: `BaseURL="http://localhost:8081/v2"`, `IsEnabled=true`, `RestProtocol` vacío.
  5. Actívalo en Opciones > Idiomas > Ayudas de escritura.
  6. **CA:** «los casa» sale subrayado en azul.
- **c) En línea:** solo si el usuario lo eligió de forma explícita. `BaseURL="https://api.languagetool.org/v2"`. Avisa de los límites del servicio gratuito.

---

## Fase 6 — Apariencia y accesibilidad (P1)

**T6.1 Contraste (G9).** Contraste ya calculado (WCAG 2.2: 4,5:1 para texto y 3:1 para componentes y gráficos):

| Par | Colores | Contraste | Mínimo | Estado |
|---|---|---|---|---|
| Texto de ventana | #DADADA / #000000 | 15,0 | 4,5 | OK |
| Texto de botón | #DADADA / #292929 | 10,4 | 4,5 | OK |
| Texto de menú | #DADADA / #1A1A1A | 12,4 | 4,5 | OK |
| Menú resaltado | #FF8040 / #292929 | 5,8 | 4,5 | OK |
| Texto activo | #FFD580 / #292929 | 10,4 | 4,5 | OK |
| Texto inactivo | #9C9C9C / #000000 | 7,6 | 4,5 | OK |
| Documento: texto | #FFD580 / #000000 | 15,1 | 4,5 | OK |
| Documento: Título 1 | #BAE67E / #000000 | 14,7 | 4,5 | OK |
| Documento: Títulos 2 a 6 | #FF000F / #000000 | 5,3 | 4,5 | OK |
| Documento: énfasis | #4DBCED / #000000 | 9,7 | 4,5 | OK |
| Documento: enlaces | #FF8040 / #000000 | 8,4 | 4,5 | OK |
| Ortografía | #EF6B73 / #000000 | 7,0 | 3,0 | OK |
| **Marcas de formato** (`WriterNonPrintChars`) | #575757 / #000000 | **2,9** | 3,0 | **Bajo** |
| **Rejilla de Calc** (`CalcGrid`) | #292929 / #000000 | **1,4** | 3,0 | **Bajo** |
| **Borde de página** (`DocBoundaries`) | #292929 / #1A1A1A | **1,2** | 3,0 | **Bajo** |
| **Saltos de página** (`WriterPageBreaks`, `CalcPageBreak`, `CalcPageBreakAutomatic`) | #575757 / #000000 | **2,9** | 3,0 | **Bajo** |
| **Cuadrícula de Draw** (`DrawGrid`) | #575757 / #000000 | **2,9** | 3,0 | **Bajo** |
| **Límites de tablas y secciones** (`TableBoundaries`, `WriterSectionBoundaries`) | #333333 / #000000 | **1,7** | 3,0 | **Bajo** |
| **Cuadrícula de texto** (`WriterTextGrid`) | #292929 / #000000 | **1,4** | 3,0 | **Bajo** |

En la Fase 0, `contraste.py` revisó 29 pares y encontró **11 bajos**: los 3 de la auditoría original y 8 más, que son las últimas filas de la tabla.

Correcciones mínimas:
- `WriterNonPrintChars`, `WriterPageBreaks`, `CalcPageBreak`, `CalcPageBreakAutomatic` y `DrawGrid` → `#5E5E5E` (3,24:1);
- `CalcGrid`, `TableBoundaries`, `WriterSectionBoundaries` y `WriterTextGrid` → `#5C5C5C` (3,14:1);
- `DocBoundaries` → `#666666` (3,03:1 sobre #1A1A1A y 3,66:1 sobre #000000).

Se editan los hijos del nodo del conjunto «Dark Castle» (B2). Actualiza también `aplicar_tema.py` para que una reinstalación no las deshaga.

**CA:** `contraste.py` sin ningún «Bajo».

**T6.2 Revisión visual por aplicación.** Captura en `evidencias\visual\`, una por estado:
- **Writer:**
  - texto normal;
  - **selección de texto** (que se vea);
  - subrayado de ortografía;
  - botones de plegado;
  - Navegador (F5);
  - control de cambios;
  - comentarios;
  - marcas de formato (Ctrl+F10).
- **Calc:** rejilla, celda seleccionada, comentario, fórmula y error.
- **Impress:** que el texto de una diapositiva nueva se vea; documenta si el fondo de la diapositiva sigue siendo claro.
- **Draw, Math** y el Centro de inicio.
- **Ventanas:** Opciones, Personalizar, gestor de plantillas y la ventana de autocorrección.

Recuerda que los diálogos de Windows (abrir y guardar) quedan claros salvo G10.

**CA:** ningún texto ilegible. Cualquier hallazgo se arregla con un color de la paleta y se vuelve a pasar `contraste.py`.

**T6.3 Colores de autores** del control de cambios (P2). Si `Author1` a `Author9` no se leen sobre negro, asígnales colores de la paleta: `#FF8040`, `#4DBCED`, `#BAE67E`, `#EF6B73`, `#D8BFD8`, `#FFD580`, `#9354FF`, `#FF3399`, `#DFC200`. Verifícalos con `contraste.py`.

**T6.4 Diálogos oscuros (G10).** `/org.openoffice.Office.Common/Misc` → `UseSystemFileDialog=false`. Captura de Abrir y Guardar.

---

## Fase 7 — Rendimiento y estabilidad (P2)

**T7.1 Arranque.** Mide 3 veces en frío y 3 en caliente: el tiempo desde `Start-Process soffice.exe --writer` hasta que existe una ventana con título «LibreOffice Writer». Compara el perfil de antes de las mejoras (clon de `respaldo-perfil-antes-de-mejoras`) con el de después.

**CA:** la mediana no empeora más de un 20 %.

**T7.2 Documento pesado.** Abre la **copia** de la tesis en el clon. Mide la memoria de `soffice.bin` y el tiempo de apertura, y desplázate por el documento. Sin cambios salvo que haya un problema.

**T7.3 Tras cada actualización de LO:** procedimiento en el `LEEME.md` para ejecutar `verificar.py --perfil real`. Ya se comprobó que el tema sobrevive a una actualización menor.

No toques Skia, OpenCL, la caché gráfica ni el inicio rápido sin un problema medido.

---

## Fase 8 — Experimentos avanzados (P3, 60 minutos cada uno)

| ID | Experimento | Idea | Se descarta si… |
|---|---|---|---|
| S1 | Máquina de escribir (renglón actual siempre centrado), como el plugin `cm-typewriter-scroll-obsidian` (instalado en la bóveda, hoy desactivado) | `XSelectionChangeListener` en el controlador y desplazar la vista para centrar el cursor | No hay una API estable para desplazar la vista o parpadea |
| S2 | Progreso del sprint en vivo en la barra de estado | `XModifyListener` + `CurrentController.StatusIndicator` (`setText` / `setValue`) | El evento no llega en cada edición o bloquea la escritura |
| S3 | Estadísticas de escritura | Plantilla de Calc `Estadísticas de escritura.ots` que lee `registro-sprints.csv` con un gráfico de palabras por día | — |
| S4 | Exportar a EPUB para calibre | Macro con filtro `EPUB` (existe en `writer.xcd`) a `{{DATOS}}\exportaciones\`; añadir con `calibredb` solo con calibre cerrado y **con permiso** | — |
| S5 | Revisor de la tesis desde el menú | Ejecutar `D:\deepseek harness\tesis\tools\verificar_tesis.py` sobre una **copia** `.docx` guardada y mostrar el resultado. Lee antes `D:\deepseek harness\tesis\LEEME.md` | El script necesita algo que no está |

---

## Fase 9 — Verificación integral y entrega (P0)

**T9.1** Con LO cerrado, `verificar.py --perfil real` sin ningún FAIL, o con excepciones justificadas en la bitácora.

**T9.2** Evidencias completas en `evidencias\`: capturas, PDF, `fidelidad-obsidian.md` y la tabla de contraste.

**T9.3 `LEEME.md` para el usuario.** En español, breve, de una o dos pantallas:
- qué cambió;
- la tabla de atajos;
- las plantillas;
- cómo exportar a Obsidian y qué se pierde;
- cómo revertir.

**T9.4 Reversión:**
- `restaurar-mejoras.ps1 -Total`: restaura el perfil desde el respaldo de T0.2, con aviso de que se pierde lo hecho después de esa fecha, como los documentos recientes.
- `restaurar-mejoras.ps1 -Parcial`:
  - `instalar_escritura.py --desinstalar`;
  - `revertir_ajustes.py`;
  - borrar las plantillas nuevas;
  - quitar las entradas de autocorrección y del diccionario añadidas (guarda sus listas).

**CA:** prueba ambas sobre un clon; después de revertir, `verificar.py` vuelve a la línea base de T0.5.

**T9.5 Informe final al usuario**, de 10 a 15 líneas:
- qué quedó;
- qué se descartó y por qué;
- qué necesita una decisión suya.

**T9.6 Entrega para revisión.**
- Deja `BITACORA.md` completa, con un resumen final arriba.
- Sugiere que Claude Code haga la revisión final leyendo `BITACORA.md` y `evidencias\`.
- Si el agente es Claude Code, actualiza además la memoria `libreoffice-tema-dark-castle.md`.

---

## Apéndice A — Rutas de configuración verificadas en 26.2.7.1

Todas se resolvieron con `esquema.py` contra el esquema instalado.

| Ruta | Propiedad | Tipo | Por defecto |
|---|---|---|---|
| `/org.openoffice.Office.Recovery/AutoSave` | `Enabled` | boolean | true |
| `/org.openoffice.Office.Recovery/AutoSave` | `UserAutoSaveEnabled` | boolean | false |
| `/org.openoffice.Office.Recovery/AutoSave` | `TimeIntervall` | int | 10 |
| `/org.openoffice.Office.Common/Save/Document` | `CreateBackup` | boolean | true |
| `/org.openoffice.Office.Common/Save/Document` | `WarnAlienFormat` | boolean | true |
| `/org.openoffice.Office.Common/Undo` | `Steps` | int | 100 |
| `/org.openoffice.Office.Common/History` | `PickListSize` | int | 25 |
| `/org.openoffice.Office.Common/Misc` | `ShowTipOfTheDay` | boolean | true |
| `/org.openoffice.Office.Common/Misc` | `ShowDonation` | boolean | true |
| `/org.openoffice.Office.Common/Misc` | `MacroRecorderMode` | boolean | false |
| `/org.openoffice.Office.Common/Misc` | `UseSystemFileDialog` | boolean | true |
| `/org.openoffice.Office.Common/Misc` | `SymbolStyle` | string | (actual: `colibre_dark`) |
| `/org.openoffice.Office.Common/Filter/PDF/Export` | `ViewPDFAfterExport` | boolean | false |
| `/org.openoffice.Office.Common/Filter/PDF/Export` | `ExportBookmarks` | boolean | true |
| `/org.openoffice.Office.Common/Filter/PDF/Export` | `UseTaggedPDF` | boolean | true |
| `/org.openoffice.Office.Common/AutoCorrect` | `ReplaceDoubleQuote` | boolean | true |
| `/org.openoffice.Office.Common/AutoCorrect` | `DoubleQuoteAtStart` / `DoubleQuoteAtEnd` | int | (según el idioma) |
| `/org.openoffice.Office.Common/AutoCorrect` | `ChangeDash` | boolean | true |
| `/org.openoffice.Office.Common/Security/Scripting` | `MacroSecurityLevel` | int | 2 (no tocar) |
| `/org.openoffice.Office.Common/Appearance` | `LibreOfficeTheme` | short | (actual: 1) |
| `/org.openoffice.Office.Common/Appearance` | `ApplicationAppearance` | short | (actual: 2, oscuro) |
| `/org.openoffice.Office.Common/Appearance` | `UseOnlyWhiteDocBackground` | boolean | (actual: false) |
| `/org.openoffice.Office.UI/ColorScheme` | `CurrentColorScheme` | string | (actual: «Dark Castle») |
| `/org.openoffice.Office.UI/ColorScheme/ColorSchemes` | conjunto: cada esquema es un `<node oor:op="replace">` con un hijo por elemento y la propiedad `Color` (int, 0xRRGGBB) | — | — |
| `/org.openoffice.Office.Writer/Content/Display` | `TextBoundaries` | boolean | true |
| `/org.openoffice.Office.Writer/Content/Display` | `ShowOutlineContentVisibilityButton` | boolean | false |
| `/org.openoffice.Office.Writer/AutoFunction/Completion` | `Enable` / `MinWordLen` / `MaxListLen` / `AcceptKey` | boolean / int | true / 8 / 1000 / 1280 |
| `/org.openoffice.Office.Linguistic/SpellChecking` | `IsSpellAuto` | boolean | true |
| `/org.openoffice.Office.Linguistic/Hyphenation` | `IsHyphAuto` / `MinWordLength` | boolean / short | false / 5 |
| `/org.openoffice.Office.Linguistic/GrammarChecking/LanguageTool` | `BaseURL`, `IsEnabled`, `RestProtocol`, `SSLCertVerify`, `Username`, `ApiKey` | string / boolean | —, false, —, true |
| `/org.openoffice.Office.Linguistic/Translation/Deepl` | `ApiURL`, `AuthKey` | string | **NO TOCAR (R7)** |
| `/org.openoffice.Setup/Office/Factories/org.openoffice.Setup:Factory['com.sun.star.text.TextDocument']` | `ooSetupFactoryTemplateFile` | string | (actual: `file:///C:/Users/Joseph/AppData/Roaming/LibreOffice/4/user/template/Dark%20Castle.ott`) |
| `/org.openoffice.Office.Accelerators/PrimaryKeys/Modules/org.openoffice.Office.Accelerators:Module['com.sun.star.text.TextDocument']` | nodos `F_SHIFT_MOD1_MOD2`, `SUBTRACT_MOD1_MOD2`… con la propiedad `Command` | — | Escríbelos con la API de atajos (B4), no a mano |

Filtros: `Markdown` (importa y exporta), `writer8` (odt), `writer8_template` (ott), `writer_pdf_Export`, `MS Word 2007 XML` (docx) y `EPUB` (existe en `writer.xcd`).

Nombres internos de estilos (en inglés):
- **Párrafo:** `Standard`, `Text body`, `Heading`, `Heading 1`…`Heading 10`, `Title`, `Header`.
- **Carácter:** `Strong Emphasis`, `Emphasis`, `Internet link` (con **l minúscula**), `Visited Internet Link`.
- **Página:** `Standard`.

---

## Apéndice B — Recetas técnicas

### B1. Arrancar, conectar y cerrar
```powershell
# soffice sin ventana sobre el clon (nunca sobre el perfil real con la GUI abierta)
Start-Process "D:\LibreOffice\program\soffice.exe" -ArgumentList "-env:UserInstallation=file:///D:/temp/lo-pruebas/perfil","--headless","--invisible","--norestore","--accept=pipe,name=lopruebas;urp;"
```
```python
# herramientas/lo.py  (Python de LibreOffice)
import time, uno
from com.sun.star.beans import PropertyValue

def pv(nombre, valor):
    p = PropertyValue(); p.Name = nombre; p.Value = valor; return p

def conectar(pipe="lopruebas", segundos=60):
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
    for _ in range(segundos):
        try:
            return resolver.resolve(f"uno:pipe,name={pipe};urp;StarOffice.ComponentContext")
        except Exception:
            time.sleep(1)
    raise SystemExit(f"No conecté con soffice (pipe {pipe})")

def terminar(ctx):
    try:
        ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx).terminate()
    except Exception:
        pass  # al cerrarse se corta el puente: es normal
```
Después de `terminar`, espera hasta que `Get-Process soffice*` salga vacío antes del siguiente arranque.

### B2. Leer y escribir la configuración por UNO (método preferido)
```python
prov = ctx.ServiceManager.createInstanceWithContext("com.sun.star.configuration.ConfigurationProvider", ctx)

def config(ruta, escribir=False):
    svc = ("com.sun.star.configuration.ConfigurationUpdateAccess" if escribir
           else "com.sun.star.configuration.ConfigurationAccess")
    return prov.createInstanceWithArguments(svc, (pv("nodepath", ruta),))

n = config("/org.openoffice.Office.Recovery/AutoSave", escribir=True)
n.replaceByName("TimeIntervall", 2)
n.replaceByName("UserAutoSaveEnabled", True)
n.commitChanges()

# Propiedades short (p. ej. ApplicationAppearance): si da IllegalArgumentException,
# envuelve el valor con uno.Any:
# uno.invoke(n, "replaceByName", ("Prop", uno.Any("short", 2)))

# Hijos de un elemento de conjunto (esquema de colores):
esq = config("/org.openoffice.Office.UI/ColorScheme/ColorSchemes", escribir=True)
esq.getByName("Dark Castle").getByName("CalcGrid").replaceByName("Color", 0x5C5C5C)
esq.commitChanges()
```
La misma receta en Basic, para macros como `AlternarTema`:
```basic
Function ConfigEditable(sRuta As String) As Object
	Dim oProv As Object
	Dim aArgs(0) As New com.sun.star.beans.PropertyValue
	oProv = CreateUnoService("com.sun.star.configuration.ConfigurationProvider")
	aArgs(0).Name = "nodepath" : aArgs(0).Value = sRuta
	ConfigEditable = oProv.createInstanceWithArguments("com.sun.star.configuration.ConfigurationUpdateAccess", aArgs())
End Function
' Uso: oEsq = ConfigEditable("/org.openoffice.Office.UI/ColorScheme")
'      oEsq.CurrentColorScheme = "Dark Castle" : oEsq.commitChanges()
```

### B3. Plan B: editar `registrymodifications.xcu` a mano
- Solo con LO cerrado. Usa **un `<item>` por propiedad**, con `oor:op="fuse"`, igual que los escribe LO.
- Los **elementos de conjunto** (esquemas de colores, atajos) van como `<item oor:path="…/Conjunto"><node oor:name="X" oor:op="replace">…</node></item>`. Si escribes propiedades sueltas sobre un elemento que no existe, **LO las ignora y las borra al cerrar**. Ya pasó con el esquema.
- Valida el XML (`xml.dom.minidom.parse`) y haz siempre la prueba de persistencia (T1.2).

### B4. Atajos de teclado
```python
from com.sun.star.awt import KeyEvent
mgr = (ctx.ServiceManager.createInstanceWithContext("com.sun.star.ui.ModuleUIConfigurationManagerSupplier", ctx)
       .getUIConfigurationManager("com.sun.star.text.TextDocument"))
atajos = mgr.getShortCutManager()
glob = ctx.ServiceManager.createInstanceWithContext("com.sun.star.ui.GlobalAcceleratorConfiguration", ctx)
k = KeyEvent()
k.KeyCode = uno.getConstantByName("com.sun.star.awt.Key.P")   # SUBTRACT para la tecla "-"
k.Modifiers = 1 | 2 | 4                                       # SHIFT=1, MOD1(Ctrl)=2, MOD2(Alt)=4
# getCommandByKeyEvent lanza NoSuchElementException si la tecla está libre: atrápala
atajos.setKeyEvent(k, "vnd.sun.star.script:Escritura.Escritura.ExportarPDFParaImprimir?language=Basic&location=application")
atajos.store()
# Para quitarlo: atajos.removeKeyEvent(k); atajos.store()
```

### B5. Menú y barra
Patrón ya probado en `instalar_escritura.py`:
- `cfg.getSettings("private:resource/menubar/menubar", True)` y `barra.createInstanceWithContext(ctx)` para el submenú.
- Cada entrada es una tupla de PropertyValue: `CommandURL`, `Label`, `Type` (0 = entrada, 1 = separador), `Style`, `ItemDescriptorContainer` (este último solo en el submenú).
- **Trampa:** `insertByIndex` con `uno.Any` **exige** `uno.invoke(obj, "insertByIndex", (i, uno.Any("[]com.sun.star.beans.PropertyValue", tupla)))`.
- Termina con `cfg.replaceSettings` o `cfg.insertSettings`, y luego `cfg.store()`.
- **Barras:** misma API con la URL `private:resource/toolbar/custom_toolbar_escritura`. Agrega la propiedad `UIName` en el contenedor con `setPropertyValue("UIName", "Escritura")`.

### B6. Biblioteca Basic en «Mis macros»
```python
libs = ctx.ServiceManager.createInstanceWithContext("com.sun.star.script.ApplicationScriptLibraryContainer", ctx)
if libs.hasByName("Escritura"):
    libs.removeLibrary("Escritura")
lib = libs.createLibrary("Escritura")
lib.insertByName("Escritura", codigo_basic)
libs.storeLibraries()
```

### B7. Ejecutar una macro desde Python (pruebas)
```python
prov = (ctx.ServiceManager.createInstanceWithContext("com.sun.star.script.provider.MasterScriptProviderFactory", ctx)
        .createScriptProvider(""))
url = "vnd.sun.star.script:Escritura.Escritura.PalabrasDe?language=Basic&location=application"
resultado = prov.getScript(url).invoke((doc,), (), ())[0]
```
- **Ojo:** un error de Basic invocado así **no lanza excepción**: devuelve vacío. Comprueba siempre el valor esperado.
- No invoques así nada que abra `MsgBox` o `InputBox` en un soffice sin ventana: se queda colgado.

### B8. Plantillas
- Crea un documento oculto (`private:factory/swriter`, `Hidden=True`).
- Ajusta los estilos con `doc.StyleFamilies` y sus nombres internos del Apéndice A.
- Guarda con `storeToURL(url, (pv("FilterName", "writer8_template"),))` dentro de `…\user\template\`.
- **Marcadores:** `doc.createInstance("com.sun.star.text.TextField.JumpEdit")` con `PlaceHolder="Nombre del autor"`, `PlaceHolderType=0` y `Hint`.
- **Número de página:** `com.sun.star.text.TextField.PageNumber` con `NumberingType=4` y `SubType=CURRENT`, dentro de `HeaderText`. Ya está hecho en la APA.
- **Revisión:** convierte a PDF con el clon, `soffice -env:UserInstallation=… --headless --convert-to pdf --outdir <dir> <archivo>`. Esto requiere que no haya otra instancia del clon abierta.

### B9. Exportar
```python
doc.storeToURL(url, (pv("FilterName", "Markdown"),))           # o writer_pdf_Export, writer8, "MS Word 2007 XML"
doc2 = desktop.loadComponentFromURL(url_md, "_blank", 0, (pv("FilterName", "Markdown"), pv("Hidden", True)))
```

### B10. Ortografía, diccionario y autotexto
```python
from com.sun.star.lang import Locale
pe = Locale("es", "PE", "")
lsm = ctx.ServiceManager.createInstanceWithContext("com.sun.star.linguistic2.LinguServiceManager", ctx)
sp = lsm.getSpellChecker()
LANG_PE = 0x280A   # el corrector pide LANGID; con Locale da "Type 17 is not supported" (trampa 17)
sp.isValid("sótano", LANG_PE, ())                              # True
alts = sp.spell("sotano", LANG_PE, ())                         # None si la palabra es válida
list(alts.getAlternatives()) if alts else []                   # ['sótano', 'asotano', …]
lsm.getThesaurus().queryMeanings("casa", pe, ())               # el tesauro sí acepta Locale
# Diccionario propio (verificado: sigue activo tras reiniciar)
dl = ctx.ServiceManager.createInstanceWithContext("com.sun.star.linguistic2.DictionaryList", ctx)
url = uno.systemPathToFileUrl(os.path.join(carpeta_user, "wordbook", "escritura.dic"))
d = dl.createDictionary("escritura.dic", pe, uno.Enum("com.sun.star.linguistic2.DictionaryType", "POSITIVE"), url)
dl.addDictionary(d); d.setActive(True)
d.add("Belenger", False, ""); d.store()
nodo = config("/org.openoffice.Office.Linguistic/General/DictionaryList", escribir=True)
activos = [x.getName() for x in dl.getDictionaries() if x.isActive() and x.getName().endswith(".dic")]
uno.invoke(nodo, "replaceByName", ("ActiveDictionaries", uno.Any("[]string", tuple(activos))))
nodo.commitChanges()
atc = ctx.ServiceManager.createInstanceWithContext("com.sun.star.text.AutoTextContainer", ctx)
grupo = atc.getByName([n for n in atc.ElementNames if n.startswith("mytexts")][0])
# grupo.insertNewByName("op", "ocupante precario", rango)  # rango = texto de un documento oculto
```

### B11. Archivo de autocorrección (tildes)
- **Estructura verificada** de `D:\LibreOffice\share\autocorr\acor_es.dat`, que es un ZIP con 2.042 entradas:
  - `mimetype`: 0 bytes, **sin comprimir y en primer lugar**;
  - `DocumentList.xml`;
  - `META-INF/manifest.xml`;
  - `SentenceExceptList.xml`;
  - `WordExceptList.xml`.
- **Formato de cada entrada:** `<block-list:block block-list:abbreviated-name="sotano" block-list:name="sótano"/>`. Escapa los valores para XML.
- Ya trae `:---:` → «—» y `:--:` → «–». **No** trae ninguna corrección de tildes; se verificó con despues, tambien, asi, cancion, linea, sotano y otras.
- **Archivo del usuario:** lo esperado es `%APPDATA%\LibreOffice\4\user\autocorr\acor_es-PE.dat`; hoy esa carpeta está vacía. Para confirmar el nombre:
  1. En la GUI del clon, añade una entrada de prueba en Herramientas > Corrección automática > Reemplazar, con el idioma Español (Perú).
  2. Cierra LO y mira qué archivo se creó.
  3. Usa ese archivo y quita la entrada de prueba.
- **Escritura**, con LO cerrado: copia cada entrada del ZIP con `zout.writestr(zipinfo_original, datos)`, que conserva el orden y la compresión, y solo reescribe `DocumentList.xml`.

### B12. Pruebas con interfaz gráfica sin control del escritorio
```powershell
# GUI sobre el CLON, escuchando para poder consultarla por UNO. --minimized molesta menos si el usuario usa la PC.
Start-Process "D:\LibreOffice\program\soffice.exe" -ArgumentList "-env:UserInstallation=file:///D:/temp/lo-pruebas/perfil","--norestore","--accept=pipe,name=loguiprueba;urp;","D:\temp\lo-pruebas\docs\prueba.odt"

. D:\Claude\libreoffice-dark-castle\herramientas\ventana.ps1
Set-LOWindowSize "prueba" 1440 900                     # restaura y fija el tamaño SIN activar la ventana
Save-LOScreenshot D:\ruta\captura.png -titulo "prueba"  # PrintWindow: solo esa ventana, aunque otra la tape
if (Test-LOForeground) { Send-LOKeys "^%+f" }           # Send-LOKeys igual se niega si la activa no es LO
```
- Con dos instancias abiertas (el clon y el perfil real), elige la ventana por su título.
- **Nunca captures la pantalla ni una región de ella** (`CopyFromScreen`): si LO no está al frente, sale lo que el usuario tenga abierto (trampa 20).
- Plegar un título por UNO (`.uno:ToggleOutlineContentVisibility` con el cursor en el título) deja la flecha visible sin pasar el ratón, pero marca el documento como modificado: `doc.setModified(False)` antes de cerrarlo.
- Si el agente tiene control del escritorio (computer-use), tiene que pedir acceso a **`soffice.bin`**, además de a «LibreOffice». Los menús desplegables pueden no salir en las capturas: valida por UNO o con teclado.

### B13. Contraste WCAG
```python
def lum(h):
    r, g, b = [int(h[i:i+2], 16) / 255 for i in (1, 3, 5)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
def contraste(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True); return (x + 0.05) / (y + 0.05)
```

---

## Apéndice C — Comprobaciones de `verificar.py`

| ID | Comprobación |
|---|---|
| V01 | La versión de LO es 26.2.x (si no, aviso) |
| V02 | `registrymodifications.xcu` es XML válido |
| V03 | `CurrentColorScheme` = «Dark Castle»; `LibreOfficeTheme` = 1; `ApplicationAppearance` = 2; `UseOnlyWhiteDocBackground` = false; `SymbolStyle` = `colibre_dark` |
| V04 | La plantilla por defecto de Writer es `Dark Castle.ott` y el archivo existe |
| V10–V25 | Cada ajuste de la Fase 1 tiene el valor esperado según el Gate |
| V30 | La biblioteca `Escritura` existe en «Mis macros» |
| V31–V36 | Pruebas de lógica: `SanearNombre`, `SinExtension`, `PalabrasDe`, `ExportarMarkdown` (bóveda de prueba), `QuitarColoresTema` (sobre una copia), `MarcaDeTiempo` (formato) |
| V37–V44 | Cada atajo de la tabla de T4.8 apunta a su macro, y ninguno pisa otro comando |
| V45 | El menú «Escritura» existe con todas sus entradas; la barra también, si G8 |
| V50 | `Trabajo académico APA 7.ott` existe en `user\template` |
| V51 | `Dark Castle.ott` tiene el estilo «Separador de escena» (T3.2) |
| V52–V53 | Si G7: existen `Manuscrito literario.ott` y `Escrito judicial.ott` |
| V60 | Ortografía es-PE: `sótano` válida y `sotano` inválida; sinónimos con resultados |
| V61 | Si G4: cada nombre aprobado es válido |
| V62 | Si G3: cada tilde aprobada está en el archivo de autocorrección del usuario |
| V63 | Si G5: cada autotexto aprobado existe |
| V64 | Si G6b o G6c: la configuración de LanguageTool está como se pidió |
| V70 | `contraste.py` sin ningún «Bajo» (si G9) |
| V71 | Si G10: `UseSystemFileDialog` = false |
| V80 | `evidencias\fidelidad-obsidian.md` existe |

---

## Apéndice D — Trampas conocidas (ya pisadas)

1. **Un esquema de colores escrito como propiedades sueltas se ignora,** y LO lo borra al cerrar. Va como nodo `replace` de conjunto (B3), o mejor por UNO (B2).
2. **`InStrRev` sin `Option VBASupport 1`** falla en silencio y devuelve vacío. Pasa igual con otras funciones VBA, como `Round` o `StrReverse`: prueba los valores.
3. **Los errores de Basic invocados desde Python** no lanzan excepción (B7).
4. **`ThisComponent` desde fuera** no es tu documento: pasa `oDoc` como parámetro.
5. **Los nombres internos de estilos** van en inglés y distinguen mayúsculas: `Strong Emphasis` (no «Strong») e `Internet link`.
6. **`insertByIndex` con `uno.Any`** exige `uno.invoke` (B5).
7. **`tasklist`** devuelve texto en cp850: en Python usa `errors="ignore"`.
8. **Un perfil nuevo** muestra en el primer arranque el diálogo de bienvenida y el Consejo del día. El clon del perfil real no los muestra.
9. **La ventana de Writer** a veces abre minimizada o fuera de pantalla: usa `ShowWindow`/`SetForegroundWindow` (B12). Hacer doble clic en el título no la maximizó.
10. **Control del escritorio:** hay que conceder acceso a `soffice.bin`, y los menús desplegables pueden no salir en las capturas.
11. **Al segundo arranque tras instalar o actualizar,** LO puede lanzar `updater.exe`. Espera a que termine (R6). Tardó unos 50 segundos.
12. **`soffice --headless` con un perfil en uso** se va a la instancia abierta (R4).
13. **En PowerShell 5.1,** `Out-File -Encoding utf8` agrega BOM. El Python de LO lo tolera en los `.py`, pero evítalo en CSV y XML que lea LO.
14. **Al cerrarse, LO reescribe la configuración:** siempre haz la prueba de persistencia (T1.2).
15. **AltGr = Ctrl+Alt** en Windows: los atajos con Ctrl+Alt sin Shift pueden tragarse caracteres. Prueba según R13.
16. **LibreOffice en español tiene atajos propios** (verificado en Writer): Ctrl+N = negrita, Ctrl+K = cursiva, Ctrl+S = subrayado, Ctrl+G = guardar, Ctrl+U = documento nuevo, Ctrl+B = barra de búsqueda, Ctrl+E = seleccionar todo. En pruebas con SendKeys, `^n` **no** crea un documento: pone negrita. Ya pasó y ensució la muestra. Para un documento nuevo usa UNO (`loadComponentFromURL("private:factory/swriter", …)`) o `^u`.
17. **El corrector ortográfico por UNO pide el idioma como número (LANGID).** Usa `sp.isValid(palabra, 0x280A, ())`. Con un `Locale`, da `CannotConvertException: Type 17 is not supported`. El tesauro sí acepta `Locale` (B10).
18. **Un diccionario nuevo queda desactivado al reiniciar LO** si no está en `ActiveDictionaries` (`/org.openoffice.Office.Linguistic/General/DictionaryList`). Además, este perfil no tiene `standard.dic` (B10).
19. **En el clon, la plantilla por defecto de Writer apunta al archivo del perfil real**, porque `ooSetupFactoryTemplateFile` es una ruta absoluta. Desde el 2026-12-05, `lo.preparar_perfil` (trampa 23) cambia en el xcu del clon toda ruta al perfil real por la del clon antes de cada arranque. Un clon que se abre sin pasar por ahí sigue usando el archivo del perfil real: no regeneres la plantilla desde ese clon.
20. **El usuario puede estar usando la PC mientras corre el plan.** `SetForegroundWindow` falla en silencio cuando otra app tiene el foco. El 2026-12-05 una captura de pantalla tomó su navegador en vez de LO (se borró al momento), y unas teclas habrían ido a su ventana. Por eso `ventana.ps1` captura con `PrintWindow` solo la ventana de LO y `Send-LOKeys` se niega si la ventana activa no es de soffice.
21. **El Python de LibreOffice no puede relanzarse a sí mismo** con `subprocess` y `sys.executable`: da `PermissionError: [WinError 5] Acceso denegado`. Importa el módulo y llama a su función (así funciona `revertir_ajustes.py`).
22. **`DoubleQuoteAtStart` y `DoubleQuoteAtEnd` valen vacío (`None`) de fábrica, no `0`.** Para volver a fábrica, escribe `None`: queda `<value xsi:nil="true"/>`.
23. **Un clon puede actualizar LibreOffice y relanzarlo en el perfil real.**
    - **Qué pasó.** El 2026-12-05 a las 04:22, una GUI del clon bajó la 26.2.7.2, porque el perfil copiado traía `UpdateChannel=LOOnlineUpdater`. `updater.exe` parchó `D:\LibreOffice` y relanzó soffice **sin** `-env:UserInstallation`, porque los `-env:` no pasan al relanzamiento. Así abrió el perfil real, con la pipe y el documento de la prueba. Se cayó a las 04:23:15 y dejó `crash\dump.ini` en el perfil real. Los ajustes quedaron intactos: se comprobó leyendo el xcu.
    - **Modo seguro.** Tras varias caídas, el clon arrancó en **modo a prueba de errores**. En ese modo LO mueve todo `user\` a `user\SafeMode` y trabaja con un perfil vacío. Un segundo soffice sobre el mismo perfil devuelve los archivos, porque eso corre antes del control de instancia única. Al cerrar, la instancia en modo seguro escribió su registro vacío encima, y el clon hubo que rehacerlo.
    - **Caídas.** `desktop.terminate()` con una vista de Draw o Math abierta tumbó soffice dos veces. Cargar otra aplicación con `_self` en un marco de Calc con un comentario visible también lo tumbó.
    - **Reglas.**
      - `lo.arrancar` llama a `lo.preparar_perfil`. Este se niega si existe `user\SafeMode` o la marca `safemode`. En un clon además pone `/org.openoffice.Office.Update/Update/Enabled=false` en el xcu, cambia las rutas al perfil real por las del clon (trampa 19) y aparta `crash\dump.ini`. Ese ajuste va en el xcu con LO cerrado: por UNO llega tarde, porque la búsqueda de versiones corre al arrancar.
      - Antes de abrir una GUI desde PowerShell, corre `lo.py preparar <perfil>`.
      - `Sesion` comprueba con `$(user)` que la pipe la atiende el perfil pedido, y `cerrar_gui` no cierra una instancia del perfil real.
      - Cierra los documentos antes de terminar, y usa una instancia por aplicación (`herramientas\revision_visual.ps1`).
24. **Cerrar Personalizar tumba soffice 26.2.7.2.** Si el diálogo se abre con `.uno:ConfigureDialog` por UNO y se cierra con WM_CLOSE (= Cancelar), soffice se cae. Pasa igual con el perfil original del usuario, sin tema ni mejoras (2026-12-05, a las 05:02 y 05:03), así que no lo causan las mejoras. No se probó a mano, con el menú y el botón Cancelar. En las pruebas, captura Personalizar al final y por separado (`revision_visual.ps1 -Apps personalizar`). Tras una caída queda el bloqueo `.~lock.<doc>#` y el siguiente arranque muestra «Documento en uso»: `revision_visual.ps1` lo borra si no hay soffice abierto.

---

## Apéndice E — Riesgos y mitigación

| Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|
| Se pierde configuración del usuario | Baja | Alto | Respaldo por fase (R3) y prueba en el clon (R2) |
| La exportación a Obsidian degrada una nota | Media | Alto | Fase 2 primero, respaldo antes de reemplazar (T4.2) y aviso |
| El autoguardado reescribe un `.docx` con cambios de formato | Media | Medio | T1.3 y aviso en el Gate (G1) |
| Una tilde automática corrige mal | Baja | Medio | Filtro de validez y una sola alternativa; lista aprobada por el usuario; reversión parcial |
| Un atajo choca con AltGr | Baja | Medio | R13 y prueba de AltGr en T4.9 |
| Una actualización de LO cambia el esquema | Baja | Medio | V01, `esquema.py` y T7.3 |
| LanguageTool local consume RAM | Media | Medio | Arranque bajo demanda, no al iniciar Windows |
| Un agente con menos contexto se desvía del plan | Media | Medio | Ciclo con CA, BITACORA y revisión final de Claude |

---

## Apéndice F — Qué NO hacer (ideas descartadas)

- **Funciones de IA o traducción automática** (DeepL): el usuario no las quiere (R7).
- **Extensiones de terceros o fuentes descargadas** sin permiso (R8). Inter no está instalada; se queda Segoe UI.
- **Cambiar el formato de guardado por defecto a `.docx`.** ODF sigue por defecto; Word solo se usa para la tesis.
- **Inicio rápido (Quickstarter)** o servicios al iniciar Windows: hay antecedentes de presión de RAM.
- **Bajar la seguridad de macros** o activar `Option VBASupport` de forma global.
- **Editar `D:\LibreOffice`** (R5).
- **«Máquina de escribir» nativa:** LibreOffice no la tiene; solo vale como experimento S1.

---

## Definición de terminado (global)

1. Todas las tareas P0 en PASS, con evidencia en `BITACORA.md`.
2. Las P1 en PASS, o BLOQUEADAS con causa y reversión hecha.
3. `verificar.py --perfil real` sin FAIL injustificados.
4. `LEEME.md` para el usuario, `restaurar-mejoras.ps1` (total y parcial) probado en un clon, e informe final enviado.
5. Ningún archivo del usuario modificado fuera del perfil de LibreOffice, salvo lo que el usuario aprobó.
6. Revisión final de Claude Code o del usuario (T9.6).

---

## Prompt de arranque para el agente

Copia y pega esto en el agente que vaya a ejecutar el plan (DeepSeek Harness, OpenCode, Codex, otra sesión de Claude Code…):

```text
Eres el agente ejecutor del plan D:\Claude\libreoffice-dark-castle\PLAN-MEJORAS-LIBREOFFICE.md.
1) Lee el plan completo; las secciones 0 a 4 antes de hacer nada.
2) Ejecuta la Fase 0 (respaldo, clon, arnés de pruebas y listas candidatas).
3) Haz UNA sola consulta al usuario con el texto del Gate 0 y adjunta las tres listas. Anota las respuestas en BITACORA.md.
4) Ejecuta las fases 1 a 9 en orden, respetando prioridades (P0 > P1 > P2 > P3) y las reglas duras R1-R14.
   No vuelvas a preguntar salvo lo marcado "requiere permiso".
5) Cada tarea: hacer -> verificar su criterio de aceptación -> anotar en BITACORA.md con evidencia.
   Si un paso falla 2 veces: revierte esa tarea, márcala BLOQUEADA con el error exacto y sigue con otra.
6) Nunca declares algo terminado sin la evidencia que pide su criterio de aceptación.
7) Al final entrega el informe de la Fase 9 y deja todo listo para la revisión final de Claude Code.
Habla con el usuario en español sencillo y breve.
```
