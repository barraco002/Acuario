# LibreOffice AQUARIUS (Edición Escritor): qué trae y cómo usarlo

> Estado al 16/12/2026 (Aquarius polish: HUD adaptativo al margen, catálogo de temas agrupado, apariencia e iconos independientes, Google Docs con una operación a la vez) — **instalado y verificado en tu perfil real: `67 PASS, 0 FAIL, 2 OMITIDO, 0 AVISO`** en `verificar.py` (corrida fresca), suite `probar_avanzadas.py` **0 FAIL** (A01–A58), `probar_powerhouse.py` **0 FAIL** (PH01–PH21), `probar_overlay.py --visible` **0 FAIL, 0 OMITIDO**, `probar_ui_guard.py` **0 FAIL**, `verificar-ui` **0 derivas**, `0` pares bajos y `0` omitidos en `contraste.py`, `salud_perfil.py` **0 avisos**. Respaldos previos al despliegue: `%LOCALAPPDATA%\Aquarius\backups\20261216-193902-067093` (instalación) y `respaldos\perfil-20261216-193142-antes-hud-tclfix\user` (perfil, 118 archivos).

## Qué cambió y qué se corrigió

- **Tema AQUARIUS «Abismo mineral» con contraste WCAG 2.2 (`0` pares bajos / `0` omitidos, incluyendo overlay y tema claro):**
  - Paleta A única en `mejoras\aquarius_theme.json`: fondo `#0D141B`, texto `#D8E6E8`, enlaces `#8FD8B4`, acento `#175E68`, títulos `#7DD3C7`/`#8FB8D8`, énfasis `#79C7E3`. La selección en listas/pestañas (`#FFFFFF` sobre `#175E68`) da `7,40:1`. Los 9 colores de autor por comentario también cumplen `≥ 4,5:1` (el más justo: ancla del Autor 5, `4,52:1`).
  - La píldora flotante de conteo va en `fondo #111C24` con texto que da entre `6,77:1` y `13,50:1`; su borde de 1 px es decorativo y no lleva par de contraste a propósito (como los límites de documento desactivados).
  - Al cambiar entre **AQUARIUS** y **Tema claro** (`Ctrl+Alt+Shift+T`), los estilos del documento abierto adaptan sus colores a equivalentes validados sobre blanco (`#7DD3C7` ↔ `#0F766E`, `#8FB8D8` ↔ `#35618E`, `#79C7E3` ↔ `#0E6E8C`, enlaces `#137547`, texto `#2E4A54`). Limpiar colores de tema también reconoce la paleta heredada de Dark Castle.
  - **Dark Castle sigue disponible como reversión** (`aplicar_tema.py --tema dark-castle` y `restaurar-aquarius.ps1`); no se borró nada de lo anterior.
- **Puente Obsidian ⇄ LibreOffice de alta fidelidad (`motor_escritura.py`):**
  - Conserva **los 24 rasgos evaluados** (0 pérdidas en tus 7 notas, y 0 líneas degradadas en segundas vueltas — incluidas las tareas `- [ ]` desde v3.2): propiedades YAML (`---`), `[[wikienlaces]]`, `[[nota|alias]]`, incrustados `![[incrustados]]`, `#etiquetas`, callouts `> [!nota]`, citas multilínea, notas al pie `[^1]`, separadores `---`, lenguajes de bloques ```` ```python ```` y saltos de renglón simples en diálogos.
  - Antes de reemplazar una nota existente en `D:\OBsid\Boveda\Escritura`, guarda siempre una copia con fecha y hora en `datos\respaldos-notas\` (conserva como máximo los 50 respaldos más recientes).
- **Herramientas para narrativa y tesis (100 % locales, sin IA ni procesos en segundo plano):**
  - **Normalizador de diálogos y tipografía RAE (`Ctrl+Alt+Shift+D`):** convierte guiones iniciales `-Hola` en raya `—Hola`, corrige el espaciado de incisos (`—¿Estás bien?—Sara` → `—¿Estás bien? —Sara` y `—dijo él—`.), arregla `!SARA!` → `¡SARA!`, limpia puntos tras `?`/`!`, espacios dobles, `...` → `…` y `N.°` con espacio duro. Conserva cursivas, negritas y enlaces, y **se deshace entero con un solo `Ctrl+Z`**. También corrige **tablas y notas al pie**; no toca listas, código, URLs ni rangos numéricos (`pp. 23–25`); y convierte comillas rectas balanceadas a «» (las pulgadas quedan intactas).
  - **Radiografía y auditoría de prosa (`Ctrl+Alt+Shift+A`):** mide volumen, tiempo de lectura, **% diálogo vs. narración**, largo de oraciones (> 45 palabras), tamaño de cada escena, **ecos léxicos** (palabras repetidas a ≤ 25 palabras), densidad de adverbios en `-mente` / muletillas, **legibilidad INFLESZ (Flesch-Szigriszt)** y **palabras de contenido más usadas**. El conteo de diálogo distingue la voz de la narración tras un inciso, y el INFLESZ no se deja engañar por abreviaturas legales («Sr.», «N.° 30201»). Además detecta **anáforas involuntarias** (arranques repetidos 3+ veces seguidas), lista los **nombres propios frecuentes** como borrador de personajes, y admite tus muletillas propias en `datos\muletillas.txt` (una por línea, `#` para comentarios). Guarda el informe completo en `datos\ultimo-analisis-prosa.md` y una versión **HTML** (`ultimo-analisis-prosa.html`) con ecos léxicos en ventana de 50 palabras, ritmo sintáctico y todo el detalle con contexto. Es de solo lectura: no toca tu texto ni el formato, ni ensucia Deshacer.
  - **Tipografía del documento (menú Escritura > Elegir tipografía…):** cambia la fuente de los estilos que usan la fuente del cuerpo (texto, títulos, diálogo, separador de escena, notas al pie, tablas y estilos propios que heredan del cuerpo), no el formato directo que hayas aplicado a mano ni los estilos con tipografía propia, como código. Ofrece solo las fuentes literarias **instaladas en tu PC**, cada una con una línea de descripción para elegir. El documento queda marcado como modificado para que puedas guardar el cambio; si no te gusta, vuelve a elegir la fuente anterior. (El diálogo «Carácter» se abrió y capturó en la verificación visual: no se corta.)
  - **Leer en voz alta (menú Escritura):** lee tu selección —o el párrafo del cursor si no hay— con la voz en español de Windows (Sabina, local, sin red), para corregir de oído. Sirve para párrafos y fragmentos (recorta a 2000 caracteres por lectura).
  - **Columna centrada (menú Escritura):** alterna un estilo de página con ancho útil de 15 cm (cómodo en pantallas anchas) y vuelve al estilo original del documento. Ojo: mientras está activa, el PDF sale con esos márgenes; no la uses para la tesis.
  - **Inmersivo (menú Escritura):** concentración + lienzo continuo en una pulsación; la misma lo deshace. La pantalla completa sigue siendo la nativa (`Ctrl+Shift+J`).
  - **Separador de escena instantáneo (`Ctrl+Alt+Shift+E`):** inserta `* * *` con el estilo `Separador de escena` y deja el cursor listo debajo en `Cuerpo de texto`.
  - **Espacios de trabajo flexibles (Cinta estilo Word por defecto + guardián anti-actualizaciones):** puedes trabajar con la **Cinta estilo Word** (`notebookbar.ui`, tema `Aquarius Word Gris Oscuro` con hoja crema y escritorio oscuro) o cambiar desde `Aquarius ▾` / **Estudio visual** (`Ctrl+Alt+A`) a **Word compacto**, **Clásico** o **Aquarius minimalista** (1 barra delgada). En el Estudio, el **catálogo de temas** va agrupado (**Incluidos / Mis presets / Rescatados**) con un filtro por nombre, y los temas rescatados se aplican con su paleta real. La **apariencia de la aplicación (claro/oscuro)** y el **pack de iconos** son ajustes independientes: cambiarlos no crea ni modifica ningún preset ni toca los colores del documento; al elegir otro tema se respetan, y «restablecer» vuelve a lo que recomienda el tema. Si una actualización de LibreOffice pisa tu UI: cierra LibreOffice y ejecuta **`reparar-aquarius.cmd`**: reaplica paleta, menús, estados y ganchos de inicio/guardado (`ApplicationEvents`) en segundos, con respaldo previo; `verificar-ui` solo audita (exit 2 si hay deriva).
  - **Cápsula flotante estilo Google Docs (`Ctrl+Alt+Shift+C`, auto-arranque inteligente):** se abre sola al iniciar cualquier ventana visible de Writer y pasa automáticamente a otra ventana de Writer si cierras el documento actual. Muestra el conteo en grande (`Segoe UI 12` en negrita) junto a tu avance diario (`+hoy`), y al hacer clic despliega la tarjeta con **Páginas**, **Palabras**, **Caracteres**, **Caracteres sin espacios**, **Selección actual**, **Tiempo de lectura** (`~200 ppm`) y **Hoy / Meta diaria (%)** — haz clic en cualquier métrica para fijarla en la barra sin perder el foco del texto. La cápsula se ancla abajo a la izquierda sobre el margen oscuro, fuera de la hoja (selector Centro/Izquierda/Derecha en la tarjeta); el botón `–` la oculta al instante y `Ctrl+Alt+Shift+C` la vuelve a mostrar. **Se adapta al margen disponible:** mide dónde está la hoja visible (también con la página desplazada o la ventana estrecha) y se encoge para no taparla — completa si hay sitio, reducida si el margen es justo (primero se oculta `☁ Docs` y, en la versión más compacta, también el `✕` del Sprint, que sigue disponible al hacer clic en el chip del Sprint), y como borde mínimo de 44 px si no hay margen; con un Sprint activo el chip se abrevia y la cápsula se ensancha lo necesario. Menús y tarjeta nunca se salen de la pantalla: si no caben, tienen desplazamiento interno y siguen abriéndose hacia arriba.
  - **Sprints en vivo con pausa, presets y diálogo oscuro (`⏱ Sprint` y `Ctrl+Alt+Shift+S`):** chip vivo en la píldora con cuenta regresiva segundo a segundo o avance por palabras (`⏱ 24:12 · +85 pal. · 28 ppm`) y barra de progreso inferior de 4 px. Incluye presets de 1 clic (`10/15/25/45 min` y `250/500/1000 pal.`), diálogo oscuro integrado para metas personalizadas (sin `InputBox` clásico), botón de **Pausar / Reanudar** también en la propia cápsula (`⏸`/`▶`) con `✕` para cancelar en un clic, campanita suave al cumplir la meta, cierre automático en `registro-sprints.csv` + `sprints.jsonl` y panel `datos\Estadísticas de escritura.ods` en Calc.
  - **Sincronización automática bidireccional con Google Docs (`☁ Docs` y `Ctrl+Alt+Shift+G`):** conecta tu cuenta mediante OAuth 2.0 local con PKCE + Google Drive v3 API (sin paquetes externos; auto-detecta `client_secret_*.json` en `Descargas` o acepta pegar el JSON directo). Pide solo el permiso limitado **`drive.file`**: Aquarius ve únicamente los Google Docs que crea o que abres con él, nunca el resto de tu Drive. Al vincular un documento (incluso desde `Sin título`, migrando el vínculo automáticamente cuando lo guardas como `.odt`), sube una versión `.docx` limpia (sin colores del tema oscuro) cada vez que guardas con `Ctrl+G` y revisa cambios remotos cada 60 s. Si editaste en Google Docs, el sondeo **no reemplaza tu archivo por su cuenta**: el chip pasa a `↓ Docs` (bajada pendiente) y, cuando pulses «Sincronizar ahora», te avisa que Google Docs no conserva tus estilos propios y solo aplica la versión si aceptas, con respaldo local previo en `%LOCALAPPDATA%\Aquarius\gdocs\backups\`; si hubo cambios en ambos lados a la vez, abre el selector de conflictos sin sobrescribir nada. Si Google deja de aceptar el acceso guardado (lo revocaste o caducó), la sincronización se pausa sin reintentos, el chip muestra `! Reconectar` y el gestor ofrece el botón **Reconectar**. Para traer un Google Doc a Writer, pega su enlace en **«Abrir por enlace»** (con `drive.file` no hay lista de todo tu Drive). Cambiar de versión no se nota en tus vínculos, pero el primer guardado tras actualizar sube una vez cada documento vinculado (o abre el selector de conflictos si también cambió en Google), porque la huella ahora también cubre notas al pie, alineación, estilos y párrafos vacíos. En la ventana de Docs solo corre **una operación a la vez** (conectar, crear, subir, bajar o resolver): los botones se desactivan mientras trabaja y el estado muestra el resultado real o el error (no un temporizador fijo); si cierras la ventana a mitad, la operación termina sin errores. También accesible desde **Escritura > Exportar** y **Estudio visual**.
  - **Acceso directo «Escritura AQUARIUS» (Escritorio) y `Abrir-Escritura-Aquarius.vbs`:** al abrirlo comprueba si Writer ya corre; si corre, **no toca el perfil** y solo abre el documento; si no corre, verifica la UI en frío y repara solo si hay deriva antes de arrancar. Acepta `.odt`/`.docx` arrastrados o como argumento. Deja el registro de cada decisión en `datos\launcher.log`.
  - **Restablecer tinta automática (menú Escritura):** si pegaste texto de fuera y quedó negro sobre el fondo oscuro, devuelve el color directo a **Automático** (también el de los estilos oscuros heredados), sin tocar cursivas, negritas ni fuentes, y se deshace entero con un solo `Ctrl+Z`. Para pegar sin arrastrar colores: `Ctrl+Alt+Shift+V` (sin formato).
  - **Modo concentración seguro (`Ctrl+Alt+Shift+F`) y Lienzo continuo:** oculta también las barras y la barra de estado (solo queda el lienzo y la **cápsula flotante** abajo, `Ctrl+Alt+Shift+C` para alternarla), apaga las ondas rojas de ortografía solo durante la sesión y restaura todo al salir. Si alguna vez cierras LibreOffice en modo concentración, al pulsar `Ctrl+Alt+Shift+F` recupera todas tus barras (el estado queda guardado en `datos\concentracion_state.json`). Si la píldora no llega a funcionar, la barra de estado **queda visible** a propósito (nunca quedas sin salida).
  - **Exportación limpia a PDF (`Ctrl+Alt+Shift+P`), AO3/MD/DOCX y EPUB:** quita colores del tema oscuro tanto en estilos como en formato directo para imprimir negro sobre blanco, copiar HTML limpio para AO3 o generar un `.epub` limpio en `datos\exportaciones\` listo para **Lunaria** o **Calibre**. Y «PDF manuscrito para enviar» (menú Escritura) deja el `<nombre> (manuscrito).pdf` junto a tu documento.
  - **Revisor de Tesis UNFV (menú Escritura):** corre `verificar_tesis.py` sobre una copia temporal sin tocar tu `.docx` y te muestra los `OK / FALLO / AVISO` del asesor.
- **Idioma, tildes curadas y calidad de vida:**
  - Recuperación cada **2 minutos** y copia `.bak` al guardar (sobre el autoguardado del archivo, mira la advertencia en Limitaciones), **500 pasos de Deshacer**, desplazamiento suave (`SmoothScroll`), comillas latinas `« »` y exportación de resaltados de Writer como **resaltador real de Word** (`w:highlight`, como exige tu asesor UNFV).
  - **726 reglas nuevas de tildes automáticas** sin falsos positivos en la lista depurada (se depuraron `alien → alíen` y el apellido `Morales Hervias → hervías`, se corrigió `mostro → mostró` que de fábrica salía `monstruo`, y `Maria → María`).
  - **Diccionario personal (`escritura.dic`)** con 58 nombres propios de tus relatos y de tu tesis (`Josehp`, `Povis`, `Villarreal`, `Hervias`, `Gonzales`, `Haerin`, `Belenger`, `Astridia`, `Tifaret`, `alien`, etc.).
  - **30 autotextos legales** de tu tesis: escribe la abreviatura (por ejemplo `caf`, `a594cpc`, `cpcc`) y pulsa **`F3`**. Más tres de escritura en el mismo grupo: `finsep` (cierra la escena con `* * *`), `notasesc` (nota de escena) y `findoc` (FIN centrado).

## Configurar Google Docs una sola vez (proyecto «En producción»)

Así el acceso no caduca cada 7 días (eso pasa si el proyecto queda «En prueba»):

1. Entra a Google Cloud Console (`console.cloud.google.com`) con tu cuenta y crea un proyecto (por ejemplo «Aquarius»).
2. En **APIs y servicios > Biblioteca**, habilita **Google Drive API** (no hace falta Google Docs API).
3. En **Pantalla de consentimiento OAuth** (Google Auth Platform): tipo de usuario **Externo**; pon nombre de la app y tu correo de soporte.
4. En **Acceso a datos / Alcances**, agrega solo `.../auth/drive.file` (y `userinfo.email`). Son alcances no sensibles: no piden la verificación de Google.
5. En **Público**, pulsa **Publicar app** para pasarla de «En prueba» a **«En producción»**.
6. En **Clientes / Credenciales > Crear ID de cliente OAuth**, elige **App de escritorio** y descarga el JSON.
7. En Writer abre la ventana de Docs (`☁ Docs`), pulsa **Importar JSON…** (o **Auto-detectar** si quedó en `Descargas`) y luego **Conectar cuenta**.
8. Google mostrará «Google no verificó esta app»: es tu propia app. Pulsa **Configuración avanzada > Ir a Aquarius (no seguro)** y acepta.

Si alguna vez ves `! Reconectar` en la cápsula, abre la ventana de Docs y pulsa **Reconectar**: vuelve a autorizar y tus vínculos siguen intactos.

## Atajos de teclado

| Atajo | Qué hace |
|---|---|
| `Ctrl+Alt+A` | Abre la Paleta de comandos difusa (fuzzy) de Aquarius |
| `Ctrl+Alt+Shift+C` | Muestra u oculta la cápsula flotante estilo Google Docs (contador + Sprint + Docs) |
| `Ctrl+Alt+Shift+G` | Sincroniza el documento actual con Google Docs (o lo crea y vincula) |
| `Ctrl+Alt+Shift+F` | Modo concentración + lienzo continuo (otra vez, devuelve todo) |
| `Ctrl+Alt+Shift+S` | Inicia o termina un sprint con progreso en vivo, meta diaria y racha |
| `Ctrl+Alt+Shift+D` | Normaliza diálogos y tipografía RAE (reversible con un solo `Ctrl+Z`) |
| `Ctrl+Alt+Shift+A` | Radiografía de prosa, ritmo, % diálogo, repeticiones cercanas e INFLESZ |
| `Ctrl+Alt+Shift+E` | Inserta separador de escena `* * *` y baja al siguiente párrafo |
| `Ctrl+Alt+Shift+M` | Exporta a tu bóveda de Obsidian conservando todos sus rasgos |
| `Ctrl+Alt+Shift+O` | Abre una nota `.md` de tu bóveda de Obsidian con fidelidad completa |
| `Ctrl+Alt+Shift+P` | Crea un PDF limpio para imprimir (texto negro sobre blanco) |
| `Ctrl+Alt+Shift+T` | Alterna entre AQUARIUS y tema claro adaptando colores (las barras y el panel lateral se actualizan al reiniciar LibreOffice) |
| `Ctrl+Alt+Shift+H` | Muestra esta tabla de ayuda dentro de LibreOffice |
| `Ctrl+Alt+-` | Inserta raya de diálogo `—` |
| `F3` / `F5` | Expande autotexto legal / Abre el Navegador de capítulos |
| `Ctrl+N` / `Ctrl+K` / `Ctrl+S` | Negrita / Cursiva / Subrayado (atajos en español) |
| `Ctrl+G` / `Ctrl+B` | Guardar / Buscar |
| `Ctrl+Alt+Shift+V` / `Ctrl+M` | Pegar sin formato / Quitar formato directo |
| `Ctrl+F7` / `Ctrl+F10` | Sinónimos / Mostrar u ocultar marcas de formato |

La tipografía se elige en **Escritura > Elegir tipografía…** (sin atajo, para no chocar con el teclado latinoamericano): cambia cuerpo y títulos de todo el documento sin tocar el formato directo.

Compatibilidad verificada con teclado Latinoamericano en ventana real: `AltGr` escribe `@`, `~`, `\`, `¬`, `` ` `` y `^` exactos, y `Ctrl+Alt+-` inserta la raya `—`. Ojo: tras una tecla muerta (`AltGr+}` o `AltGr+{`), la tecla de espacio que sigue se consume en la composición — obtienes el acento solo, sin espacio final.

## Plantillas disponibles

Están en **Archivo > Nuevo > Plantillas > Mis plantillas** y también directo en el menú **Escritura**:

- **AQUARIUS** *(por defecto al abrir Writer)*: Segoe UI 12, interlineado 1,5, control de viudas/huérfanas y títulos unidos al párrafo siguiente, más estilos `Separador de escena`, `Diálogo` y `Nota de escena`, con la paleta AQUARIUS.
- **Dark Castle** (legada, para reversión): misma estructura con la paleta anterior.
- **Manuscrito literario:** formato estándar editorial (Times New Roman 12, doble espacio, sangría de 1,27 cm, contacto y conteo de palabras en portada, encabezado `Apellido / TÍTULO / N.°` desde la pág. 2, separador `#` y cierre `FIN`).
- **Trabajo académico APA 7:** portada de estudiante UNFV con campos clicables, niveles de título APA 7, doble espacio y `Referencias APA` con sangría francesa. Desvío menor: los niveles 4 y 5 van en bloque (con sangría), no «run-in» como pide APA 7.
- **Escrito judicial:** estructura forense peruana (CPC art. 130 / Casilla Electrónica SINOE, sumilla, destinatario, petitorio, fundamentos de hecho y derecho, medios probatorios, anexos `1-A…`, `POR TANTO`, `OTROSÍ DIGO` y firmas con CAL). Revísala según las reglas específicas del juzgado.

## Uso con Obsidian

- Usa siempre **`Ctrl+Alt+Shift+O`** (*Escritura > Abrir nota de Obsidian…*) y **`Ctrl+Alt+Shift+M`** (*Escritura > Exportar a Obsidian*) en lugar de *Archivo > Abrir/Guardar* directo: así actúa el pre/postprocesador que protege YAML, `[[wikienlaces]]`, `![[incrustados]]`, `#etiquetas`, callouts, notas al pie y saltos simples.

## Diagnóstico y reversión

**Cómo arranca el motor (desde dic/2026):** al abrir Writer, LibreOffice solo carga `Scripts\python\aquarius_eventos.py` (menos de 100 líneas). Ese módulo no hace nada en ventanas ocultas o que no son de Writer y, en una ventana de Writer visible, carga el motor desde `Scripts\python\pythonpath\motor_escritura.py` con su `.pyc` ya compilado por el instalador (el Python de LibreOffice no lo crea solo). `Scripts\python\motor_escritura.py` es un puente pequeño para que menús, atajos y macros sigan funcionando igual. Si `verificar.py` marca **V95** (caché `.pyc` vieja), basta con volver a instalar; sin `.pyc` todo funciona igual, solo arranca más lento.

Con LibreOffice cerrado, para comprobar la salud del perfil o limpiar un `.lock` huérfano tras un apagón:

```powershell
python "D:\Claude\libreoffice-dark-castle\herramientas\salud_perfil.py" --perfil real --limpiar
D:\LibreOffice\program\python.exe "D:\Claude\libreoffice-dark-castle\herramientas\verificar.py" --perfil real
```

Para quitar solo las mejoras dejando el tema Dark Castle original:

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Claude\libreoffice-dark-castle\restaurar-mejoras.ps1" -Parcial
```

Para volver del tema AQUARIUS al respaldo pre-F3 (Dark Castle): `restaurar-aquarius.ps1` repone también el guardián *instalado* (`Scripts\python\ui_guard.py` + `ui_manifest.json`) y el menú/barra (`menubar.xml`/`standardbar.xml` y sus `.pack`) desde ese respaldo, así que el guardián instalado vuelve a esperar Dark Castle, el menú agrupado deja de estar y reparar con ese guardián ya no voltea el esquema a AQUARIUS. Después de restaurar no ejecutes `reparar-aquarius.cmd` del repo si quieres quedarte en Dark Castle: ese usa el guardián del repo (AQUARIUS) y lo repondría:

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Claude\libreoffice-dark-castle\restaurar-aquarius.ps1"
```

Para devolver todo el perfil al estado de antes de las mejoras (respaldo del 05/12/2026 03:21; sin tocar `user\backup`; pide escribir SI):

```powershell
powershell -ExecutionPolicy Bypass -File "D:\Claude\libreoffice-dark-castle\restaurar-mejoras.ps1" -Total
```

## Limitaciones conocidas (verificadas en ventana, 2026-12-13)

- **Autoguardado del propio archivo: NO guarda en el archivo (medido).** Con tecleo real en copias ODT+DOCX (marca única en ambos), a los 3 minutos ningún archivo cambió (mismo mtime y hash) y no apareció ningún artefacto de recuperación nuevo. La configuración de recuperación (cada 2 minutos) es solo eso — recuperación — y en esta prueba ni siquiera dejó copia nueva. **Guarda tú con `Ctrl+G`** y no des por hecho el autoguardado de tus `.docx`.
- **Relevo de la cápsula entre ventanas (resuelto en dic/2026):** al cerrar el documento vigilado quedando otra ventana de Writer abierta, el motor releva automáticamente el HUD a la ventana restante en ~0,35 s (y al cambiar de foco con `OnFocus` actualiza al instante el conteo y el estado de Google Docs de cada ventana). Si la ocultaste a mano con `Ctrl+Alt+Shift+C`, respeta tu decisión hasta que vuelvas a activarla.
- **Clic manual en la píldora y «otra app al frente»: pendientes de tu comprobación de 10 segundos.** La entrada sintética de mouse/teclas de la sesión de pruebas no llega a la píldora (el cursor ni se movió), así que el clic que abre el menú y el cambio de métrica al elegir fila quedaron **no demostrados** (el código y su registro existen; el foco sí se conserva en los intentos). Haz la prueba tú: con la píldora visible, clic en ella → debe abrir el menú sin quitarte el foco; clic en «caracteres» → la cifra cambia. Y cambia a otra app (p. ej. el navegador) y vuelve: la píldora debe ocultarse y reaparecer sola.
- **Ayuda «Acerca de» (`HelpAbout`): pendiente.** El comando no abrió ventana detectable en tres intentos por marco; sí funcionan «Elegir tipografía…» (diálogo Carácter capturado, no se corta) y el índice de ayuda.
- **Captura del menú abierto:** las capturas de verificación usan la ventana de Writer; el menú desplegable es una ventana aparte y no sale en la foto. El menú en sí funciona (se abrió con foco confirmado).
- **Puente con Obsidian (limitaciones del filtro de LibreOffice, sin pérdida de texto):** el título de un enlace `[texto](url "título")` se pierde al exportar; las listas ordenadas pierden su número inicial y su reinicio; la alineación izquierda de una tabla vuelve neutra. Hoy tu bóveda no tiene enlaces con título, así que el impacto es nulo; si aparecen, revísalo.
- **Contraste:** se mide con los pares modelados en `contraste.py`; las miniaturas del Centro de inicio no están incluidas.
