# Auditoría y depuración v3.6 — 2026-12-10

Plan: `PLAN-AUDITORIA-2026-12-10.md`. Rama git `auditoria-v36`. Evidencia: `evidencias\auditoria-v36\`.

## Resultado

| Dónde | verificar.py | Suite avanzadas | ui_guard | verificar-ui |
|---|---|---|---|---|
| Real, antes (línea base) | 60 PASS, 0 FAIL | — | — | 0 derivas |
| Clon, antes de arreglar | — | **5 FAIL** (A44–A48 nuevas) | — | — |
| Clon, después | 60 PASS, 0 FAIL | A01–A48, 0 FAIL | 0 FAIL | — |
| Real, después | 60 PASS, 0 FAIL | A01–A48, 0 FAIL | — | 0 derivas |

Respaldo del perfil real antes del despliegue: `respaldos\perfil-20261210-222415-antes-v36` (91 archivos).
El AVISO V01 (versión 26.8.3.1) y los 2 OMITIDO (G6 LanguageTool, G10 diálogos oscuros) son los de siempre.

## Hallazgos nuevos (encontrados en esta auditoría)

1. **Grave — las referencias a notas al pie se perdían en cada exportación a Obsidian.** Con LibreOffice 26.8, el importador Markdown convierte `[^1](https://obsidian.local/fr/…)` en un enlace a `https://es.wikipedia.org/wiki/1`; al volver a Obsidian, `nota[^1]` salía como `nota[1](https://es.wikipedia.org/wiki/1)`. A01 pasaba en falso porque solo buscaba `[^1]`, que también está en la definición. Sonda: `herramientas\sonda_notas_ref.py`. Arreglo: el circunflejo va escapado (`[\^1](…)`), que llega intacto. A01 ahora exige la referencia en el texto. La bóveda está sana: 0 enlaces a Wikipedia y hoy ninguna nota usa notas al pie (búsqueda solo lectura).
2. **El informe HTML de la radiografía nunca se abría.** Se guardaba como `ultimo-analisis-prosahtml` (sin punto: `ruta[:-3] + "html"`) y Basic busca `ultimo-analisis-prosa.html`. A26 repetía el mismo cálculo y pasaba en falso. Arreglo con `os.path.splitext`; A26 corregida.
3. **El informe HTML perdía títulos y escenas.** Rehacía el análisis sobre el texto plano: decía «0 título(s) · 1 escena(s)». Ahora reutiliza el resumen ya calculado (A46).
4. **Concentración con dos ventanas:** entrar en la 2.ª ventana con otra activa tomaba el JSON de la primera por «sesión huérfana» y no entraba; y según el orden de salida el corrector automático quedaba **apagado para siempre**. Ahora el JSON es de la primera ventana y se conserva mientras quede alguna; cada ventana se restaura con su foto en memoria; el corrector y el JSON se reponen al salir la última; la píldora pasa a la ventana que sigue concentrada (A48).

## Hallazgos abiertos de la auditoría v35, re-verificados

| Id | Estado | Detalle |
|---|---|---|
| H2 notas al pie multilínea | **Arreglado** (A44) | Sangría de 4 espacios/tab, segundo párrafo y línea perezosa se agrupan con marcadores invisibles y vuelven exactos. Confirmado antes: la sangría se volvía bloque de código. El ZWJ lo descarta LO; se usa U+2064. |
| H8 radiografía lenta | **Rendimiento no confirmado**; corrección sí (hallazgo 3) | Medido: 0,29 s para 70 588 palabras de prosa real, 0,72 s para 84 000 sintéticas. No congela. |
| H10 lenguajes de bloques por orden | **Arreglado** (A45) | Cada lenguaje se ancla a la primera línea del bloque (`ObsidianLangsFirmas`); por posición solo si el número de bloques no cambió. El paso de etiquetas usa la regla CommonMark para cerrar cercas. |
| H13 «sin espacios» copia todo el texto | **Mejorado** | Era ~29 ms por emisión en 650 KB, no grave; `split/join` lo baja a ~6 ms. |
| H14 píldora huérfana | **Arreglado** (por lectura; sin prueba automática) | Si soffice sigue vivo sin ventana de Writer, la píldora se oculta y sigue buscando ventana. |
| E-03 inmersivo global | **Arreglado** (A47) | Sin bandera global: el inmersivo de una ventana es su concentración. Además, se incluye el hallazgo 4. |
| E-04 recuperación tras error | **Arreglado** (por lectura) | El manejador devuelve la ventana a modo Normal, la saca del registro y, si no queda ninguna, repone corrector/lateral y para la píldora. La barra de estado visible al salir es diseño de v3.4 (Modo Normal). |
| E-07 desinstalar deja barras ocultas | **Arreglado** (sandbox) | Repone los valores de fábrica medidos en el respaldo original. Los nodos no admiten «volver a fábrica» (sonda `herramientas\sonda_estado_defecto.py`). Probado en `D:\temp\lo-pruebas\sandbox-v40`: Formato visible y contextual, lateral visible. |
| E-08 duplicados en XCU | **No se reproduce** | 0 claves duplicadas en el XCU real (681 ítems) y en el clon (730). |
| E-09 sprint sin monitor | **a) Arreglado**; b) se mantiene | a) Si el monitor no arranca, avisa (el sprint sigue valiendo). b) Con el documento de origen cerrado, la pulsación cancela y no abre otro sprint: quien pulsa quiere cerrar el activo. |

## Sin cambios, y por qué
- Falta probar en ventana visible (se necesita el usuario ausente): H14 y E-04. La lógica es corta y está revisada.
- Límites del filtro Markdown de LO que siguen igual: títulos de enlace, reinicio de listas numeradas, alineación de tablas.
