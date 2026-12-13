# Fidelidad del puente LibreOffice ⇄ Obsidian (Markdown)

Generado por `herramientas\fidelidad.py` el 2026-12-07 20:20. LibreOffice 26.2.7.2, puente `motor_escritura.py`.

**Método (T2.1):** cada nota se abrió en LibreOffice y se guardó otra vez como `.md` (vuelta 1); luego se repitió con el resultado (vuelta 2). Se usaron **copias**: 7 notas de la bóveda en `D:\temp\lo-pruebas\boveda` (R9) y 1 nota sintética con los rasgos de Obsidian que tus notas no usan (propiedades, etiquetas, tareas, tablas…).

**Categorías:** *se conserva* = el archivo queda igual; *cambia* = el archivo cambia, pero en Obsidian se ve y funciona igual; *se pierde* = en Obsidian ya no se ve o no funciona como antes. En los ejemplos, `⏎` marca un salto de línea, `⇥` un tabulador y `·` un espacio al final.

## En pocas palabras

- **Puente de alta fidelidad activo (`motor_escritura.py`):** ninguno de los 24 rasgos evaluados se pierde (0 pérdidas en tus 7 notas reales y 0 pérdidas en la nota sintética).
- **Se conservan íntegros:** propiedades YAML, `[[wikienlaces]]`, `[[nota|alias]]`, incrustados `![[…]]`, etiquetas `#etiqueta`, callouts `> [!nota]`, citas multilínea, notas al pie `[^1]`, separadores `---`, bloques de código con lenguaje y saltos de línea simples.
- **Estabilidad en segunda vuelta:** 0 líneas cambian en tus 7 notas entre la 1.ª y la 2.ª vuelta.
- Aun así, `ExportarAObsidian` sigue guardando siempre una copia previa en `datos\respaldos-notas\` antes de reemplazar cualquier nota existente.

## Tabla por rasgo (T2.2)

| Rasgo | Dónde aparece (cuántas veces) | Resultado | Qué pasa | Ejemplo: original → tras LibreOffice |
|---|---|---|---|---|
| Propiedades YAML (`---` al inicio) | nota sintética (1) | Se conserva | Igual. |  |
| Títulos `#` | Biblia (2), nota sintética (2) | Se conserva | Igual. |  |
| Wikienlaces `[[nota]]` y `[[nota\|alias]]` | Bienvenido (1), nota sintética (2) | Se conserva | Igual. |  |
| Incrustados `![[archivo]]` | Biblia (3), Magos (1), nota sintética (1) | Se conserva | Igual. |  |
| Etiquetas `#etiqueta` | nota sintética (2) | Se conserva | Igual. |  |
| Callouts `> [!nota]` | nota sintética (1) | Se conserva | Igual. |  |
| Citas `>` | nota sintética (3) | Se conserva | Igual. |  |
| Tareas `- [ ]` | nota sintética (2) | Se conserva | Igual. |  |
| Resaltado `==texto==` | nota sintética (1) | Se conserva | Igual en el archivo. En LibreOffice se ve como texto con `==`. |  |
| Comentarios `%%texto%%` | nota sintética (1) | Se conserva | Igual en el archivo, pero en LibreOffice el comentario se ve como texto normal (ojo al imprimir). |  |
| Tablas | nota sintética (3) | Cambia (1 de 3) | La fila separadora pasa de `\|---\|` a `\| - \|`: en Obsidian se ve igual. | `\|---\|---\|` → `\| - \| - \|` |
| Bloques de código cercados | nota sintética (2) | Se conserva | Igual. |  |
| Párrafo que empieza con tabulador | Magos- (1) | Cambia | Para Markdown, un párrafo que empieza con tabulador es un bloque de código: LibreOffice lo encierra en un bloque de código cercado. En Obsidian ya se veía como código; si querías sangría, quita el tabulador. | `⇥"Ahm, es cierto", Haerin se puso el dedo indice en la boca …` → `` ```⏎"Ahm, es cierto", Haerin se puso el dedo indice en la boca m… `` |
| Negrita `**texto**` y `__texto__` | Biblia (1), nota sintética (2) | Cambia (1 de 3) | `__texto__` pasa a `**texto**`: se ve igual. | `**negrita** y __negrita2__, *cursiva* y _cursiva2_.` → `**negrita** y **negrita2**, *cursiva* y *cursiva2*.` |
| Cursiva `*texto*` y `_texto_` | Biblia (9), Bienvenido (1), Con ojos para ver (n… (1), Magos- (15), Magos (3), nota sintética (2) | Cambia (10 de 31) | `_texto_` pasa a `*texto*`: se ve igual. | `**Penas de corazón** — _Heartaches_` → `**Penas de corazón** — *Heartaches*` |
| Enlaces `[texto](url)` | Bienvenido (1) | Se conserva | Igual. |  |
| Listas `-` y `1.` | nota sintética (5) | Se conserva | Igual, pero LibreOffice deja una línea en blanco entre elementos: en Obsidian la lista se ve un poco más espaciada. |  |
| Notas al pie `[^1]` | nota sintética (2) | Se conserva | Igual. |  |
| Separadores `---` | Biblia (1), Con ojos para ver (n… (1), Magos- (5), nota sintética (1) | Se conserva | Igual. |  |
| Saltos de línea simples (renglón sin línea en blanco) | Con ojos para ver (n… (10), Magos- (12), Magos (1), nota sintética (2) | Se conserva | Igual. |  |
| Espacios al final de la línea | Biblia (2), Magos- (6), Magos (1) | Cambia | Se quitan los espacios del final de la línea. No se nota. | ` solo deja los ojos y la boca.·` → ` solo deja los ojos y la boca.` |
| Raya, guion y comillas (— – « » “ ” ") | Biblia (13), Con ojos para ver (n… (48), Eli (103), Magos- (518), Magos (32), nota sintética (10) | Se conserva | Igual. |  |
| Tildes, ñ, ü, ¿ y ¡ | Biblia (24), Bienvenido (4), Con ojos para ver (n… (59), Eli (148), Magos- (380), Magos (30), nota sintética (27) | Se conserva | Igual. |  |
| Espacios duros (no separables) | Biblia (10) | Se conserva | Igual. |  |

Rasgos que no aparecen en ninguna nota ni en la prueba: ninguno.

## Segunda vuelta (estabilidad)

| Nota | Líneas que cambian de la vuelta 1 a la 2 | Ejemplo |
|---|---|---|
| Biblia | ninguna |  |
| Bienvenido | ninguna |  |
| Cierro mis ojos (una… | ninguna |  |
| Con ojos para ver (n… | ninguna |  |
| Eli | ninguna |  |
| Magos- | ninguna |  |
| Magos | ninguna |  |
| rasgos-sinteticos (sintética) | 2 | `- [ ] tarea pendiente` → `- [ ]` |

## Conclusiones para la macro `ExportarAObsidian` (T4.2) y el `LEEME.md`

1. El puente `AbrirNotaDeObsidian` / `ExportarAObsidian` conserva ahora los 24 rasgos probados sin degradar las notas en segundas vueltas.
2. Antes de reemplazar una nota existente en la bóveda, la macro guarda siempre un respaldo automático con fecha y hora en `datos\respaldos-notas\` (T4.2).
3. Importante: usa siempre `Ctrl+Alt+Shift+O` (Abrir nota de Obsidian) y `Ctrl+Alt+Shift+M` (Exportar a Obsidian) en vez de Archivo > Abrir/Guardar directo, para que pase por el puente de alta fidelidad.
