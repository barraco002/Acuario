# LibreOffice AQUARIUS (Edición Escritor): qué trae y cómo usarlo

> Estado al 13/12/2026 — **AQUARIUS instalada y verificada en tu perfil real: `64 PASS, 0 FAIL`** en `verificar.py` (corrida fresca tras la instalación), suite `probar_avanzadas.py` **0 FAIL** (A01–A49), `probar_ui_guard.py` **0 FAIL**, `verificar-ui` **0 derivas** con el guardián nuevo, `0` pares bajos y `0` omitidos en `contraste.py` (incluidos pares del overlay y equivalentes claros), `salud_perfil.py` **0 avisos**. Respaldo previo al despliegue: `D:\Claude\libreoffice-dark-castle\respaldos\perfil-20261213-014701-antes-aquarius-f34-deploy\user` (92 archivos; SHA-256 del XCU verificado origen = copia).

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
  - **UI des-saturada y a prueba de actualizaciones:** al abrir un documento solo ves **1 barra delgada** (Concentración · Sprint · Pulir diálogos · Prosa | Guardar · Deshacer · Rehacer · ¶ en iconos Sifr Dark), sin barra de formato, sin reglas y sin riel lateral (vuelven bajo demanda: `Ctrl+Shift+R` reglas, `Ctrl+F5` lateral). Todo lo demás vive en el menú **Escritura**, **agrupado en submenús** (F3.3): las 6 acciones diarias quedan directas y el resto vive en **Sprints**, **Revisión**, **Documento**, **Exportar**, **Plantillas** y **AQUARIUS**. Si una actualización de LibreOffice pisa tu UI: cierra LibreOffice y ejecuta **`reparar-aquarius.cmd`**: reaplica barra, menú, paleta y estados en segundos, con respaldo previo; `verificar-ui` solo audita (exit 2 si hay deriva). Desde Writer, **Escritura > AQUARIUS > Verificar / Reparar UI AQUARIUS…** solo diagnostica.
  - **Acceso directo «Escritura AQUARIUS» (Escritorio) y `Abrir-Escritura-Aquarius.vbs`:** al abrirlo comprueba si Writer ya corre; si corre, **no toca el perfil** y solo abre el documento; si no corre, verifica la UI en frío y repara solo si hay deriva antes de arrancar. Acepta `.odt`/`.docx` arrastrados o como argumento. Deja el registro de cada decisión en `datos\launcher.log`.
  - **Restablecer tinta automática (menú Escritura):** si pegaste texto de fuera y quedó negro sobre el fondo oscuro, devuelve el color directo a **Automático** (también el de los estilos oscuros heredados), sin tocar cursivas, negritas ni fuentes, y se deshace entero con un solo `Ctrl+Z`. Para pegar sin arrastrar colores: `Ctrl+Alt+Shift+V` (sin formato).
  - **Modo concentración seguro (`Ctrl+Alt+Shift+F`) y Lienzo continuo:** oculta también la barra estándar y la de estado (solo queda el lienzo y la **píldora flotante** de palabras abajo a la izquierda, `Ctrl+Alt+Shift+C` para alternarla), apaga las ondas rojas de ortografía solo durante la sesión y restaura todo al salir. Si alguna vez cierras LibreOffice en modo concentración, al pulsar `Ctrl+Alt+Shift+F` recupera todas tus barras (el estado queda guardado en `datos\concentracion_state.json`; recuperado y verificado barra por barra, incluida la barra estándar visible). Si la píldora no llega a funcionar, la barra de estado **queda visible** a propósito (nunca quedas sin salida).
  - **Sprints con avance en vivo, meta diaria, racha y panel en Calc (`Ctrl+Alt+Shift+S`):** muestra las palabras ganadas y el ritmo en vivo en la barra inferior mientras escribes, controla si cambiaste de ventana, mide tu meta diaria y racha de días (admite meta por palabras: escribe `1500w` en vez de minutos, con campanita al cumplirla), y genera `datos\Estadísticas de escritura.ods` con gráfico de palabras por día.
  - **Exportación limpia a PDF (`Ctrl+Alt+Shift+P`) y a EPUB:** quita colores del tema oscuro tanto en estilos como en formato directo para imprimir negro sobre blanco o generar un `.epub` limpio en `datos\exportaciones\` listo para **Lunaria** o **Calibre**. Y «PDF manuscrito para enviar» (menú Escritura) deja el `<nombre> (manuscrito).pdf` junto a tu documento.
  - **Revisor de Tesis UNFV (menú Escritura):** corre `verificar_tesis.py` sobre una copia temporal sin tocar tu `.docx` y te muestra los `OK / FALLO / AVISO` del asesor.
- **Idioma, tildes curadas y calidad de vida:**
  - Recuperación cada **2 minutos** y copia `.bak` al guardar (sobre el autoguardado del archivo, mira la advertencia en Limitaciones), **500 pasos de Deshacer**, desplazamiento suave (`SmoothScroll`), comillas latinas `« »` y exportación de resaltados de Writer como **resaltador real de Word** (`w:highlight`, como exige tu asesor UNFV).
  - **726 reglas nuevas de tildes automáticas** sin falsos positivos en la lista depurada (se depuraron `alien → alíen` y el apellido `Morales Hervias → hervías`, se corrigió `mostro → mostró` que de fábrica salía `monstruo`, y `Maria → María`).
  - **Diccionario personal (`escritura.dic`)** con 58 nombres propios de tus relatos y de tu tesis (`Josehp`, `Povis`, `Villarreal`, `Hervias`, `Gonzales`, `Haerin`, `Belenger`, `Astridia`, `Tifaret`, `alien`, etc.).
  - **30 autotextos legales** de tu tesis: escribe la abreviatura (por ejemplo `caf`, `a594cpc`, `cpcc`) y pulsa **`F3`**. Más tres de escritura en el mismo grupo: `finsep` (cierra la escena con `* * *`), `notasesc` (nota de escena) y `findoc` (FIN centrado).

## Atajos de teclado

| Atajo | Qué hace |
|---|---|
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
- **Píldora al cerrar su documento:** si cierras el documento desde el que encendiste la píldora (con otra ventana de Writer abierta), la píldora se apaga en vez de pasarse sola a la otra ventana. Vuelve a encenderla con `Ctrl+Alt+Shift+C` en la ventana que quede. (Causa: al cerrar el documento, el motor detiene el contador.)
- **Clic manual en la píldora y «otra app al frente»: pendientes de tu comprobación de 10 segundos.** La entrada sintética de mouse/teclas de la sesión de pruebas no llega a la píldora (el cursor ni se movió), así que el clic que abre el menú y el cambio de métrica al elegir fila quedaron **no demostrados** (el código y su registro existen; el foco sí se conserva en los intentos). Haz la prueba tú: con la píldora visible, clic en ella → debe abrir el menú sin quitarte el foco; clic en «caracteres» → la cifra cambia. Y cambia a otra app (p. ej. el navegador) y vuelve: la píldora debe ocultarse y reaparecer sola.
- **Ayuda «Acerca de» (`HelpAbout`): pendiente.** El comando no abrió ventana detectable en tres intentos por marco; sí funcionan «Elegir tipografía…» (diálogo Carácter capturado, no se corta) y el índice de ayuda.
- **Captura del menú abierto:** las capturas de verificación usan la ventana de Writer; el menú desplegable es una ventana aparte y no sale en la foto. El menú en sí funciona (se abrió con foco confirmado).
- **Puente con Obsidian (limitaciones del filtro de LibreOffice, sin pérdida de texto):** el título de un enlace `[texto](url "título")` se pierde al exportar; las listas ordenadas pierden su número inicial y su reinicio; la alineación izquierda de una tabla vuelve neutra. Hoy tu bóveda no tiene enlaces con título, así que el impacto es nulo; si aparecen, revísalo.
- **Contraste:** se mide con los pares modelados en `contraste.py`; las miniaturas del Centro de inicio no están incluidas.
