# Normas para agentes que programan en epitools

## Contexto
`epitools` es una librería Python de análisis epidemiológico y espacial de enfermedades animales a partir de datos WAHIS (WOAH). Los resultados se publican en artículos científicos: la corrección y la reproducibilidad importan más que la velocidad.

## Antes de empezar una tarea
1. Lee `ROADMAP.md` (la tarea y sus criterios de aceptación), `DICCIONARIO_DATOS.md` y `LECCIONES.md`.
2. Comprueba que las tareas de las que depende tienen los tests en verde.

## Estilo de código
- Python 3.11 o superior, formateado y revisado con `ruff`.
- Nombres de funciones y variables en español, en snake_case, sin tildes (`consolidar_brote`, `tasas`).
- Comentarios claros y sencillos en español. Evita la complejidad innecesaria y las comprobaciones defensivas excesivas: valida en la entrada (esquema pandera) y confía en ella después.
- Funciones puras: no modifiques el DataFrame de entrada; devuelve uno nuevo.
- Tipos en todas las firmas. Usa `Literal[...]` para valores cerrados.
- Docstring en formato Google con: qué hace, cuándo usarla, `Args`, `Returns` y qué NO hace. Los modelos que usarán la herramienta solo leen esto.

## Datos
- Nunca contar filas como brotes: una fila es brote × especie × informe (ver diccionario).
- Pondera por `n_outbreaks_cluster` al contar brotes.
- No sumes recuentos con `quantitative_unit` distinta.
- Las tasas solo se calculan con denominador presente; informa siempre de las filas usadas y excluidas en `attrs`.
- Reproyecta a un CRS métrico antes de medir distancias o áreas.
- Cualquier salida publicada lleva la cita obligatoria de WOAH (ver diccionario).

## Tests
- `pytest`, con `tests/fixtures/infur_muestra.csv` como datos.
- Cada función tiene al menos un test con un resultado calculado a mano o con una librería de referencia, y un test de caso límite.
- Los tests que usan el archivo completo llevan `@pytest.mark.lento`.

## Al terminar una tarea
- Tests y `ruff check` en verde.
- Una línea en `CHANGELOG.md`.
- Si has encontrado un error o una trampa en los datos, añádelo a `LECCIONES.md`.
- Si necesitabas una decisión que no está en la hoja de ruta, añádela a "Preguntas abiertas" de `ROADMAP.md` en lugar de inventarla.
