# Lecciones aprendidas

Registro de errores y trampas encontrados. Cada entrada: fecha, qué pasó y la regla para evitarlo. El agente que programa lo lee antes de empezar.

## 2026-12-19. Exploración inicial del archivo infur_20261012.xlsx
- **Leer el xlsx completo tarda minutos** (50 MB, 234.960 filas). Convertir a parquet una vez y trabajar con el parquet.
- **Una fila no es un brote.** Es brote × especie × informe. 28.122 filas repiten el par brote-especie en informes de seguimiento.
- **Las filas cluster representan varios brotes** (hasta 829). Contar filas infraestima.
- **El 23,6 % de las localizaciones son aproximadas** (centroides administrativos). Afecta a distancias y densidades.
- **`Swine` y `Sus scrofa` son poblaciones distintas** (cerdo doméstico frente a jabalí). No agrupar por nombre sin la tabla de especies.
- **Hay recuentos en colmenas, kilos y toneladas** además de animales.
- **`morbidity` y `mortality` están vacías en un 98 %.** Calcular las tasas desde los recuentos.
- **Los códigos administrativos de WAHIS (`IRL_Pro_9`) son propios** y no casan con GADM ni geoBoundaries.

## 2026-12-19. Tarea 1 (lectura, esquema y consolidación)
- **En pandas 3, `groupby(...).apply()` elimina la columna de agrupación del resultado.** La primera muestra de tests se generó así y perdió `region` en 2.502 filas. Para muestrear por grupos, usa `pd.concat([g.sample(...) for _, g in df.groupby(col)])`.
- **`outbreak_id` tiene dos formatos:** numérico en los brotes antiguos (`1000010258`) y `ob_86971` en los nuevos. Se trata siempre como texto.
- **Leer todo como texto y tipar después** (`dtype=str` en CSV y xlsx) garantiza que el CSV, el xlsx y el parquet producen exactamente los mismos tipos.
- **Los informes de seguimiento dejan vacíos los recuentos que no cambian.** Por eso la política `ultimo_informe` toma el último valor no vacío de cada recuento, no la última fila tal cual (que tendría casi todo vacío).
- **`location_approx`, `is_wild` e `is_cluster` llegan como texto "True"/"False" desde CSV:** se convierten a lógico en la lectura.

## 2026-12-19. Tareas 2 y 3 (filtros)
- **`event_confirmation_date` tiene 5 filas vacías en la extracción completa** aunque el porcentaje redondeado sea 0,0 %. Revisa recuentos exactos, no porcentajes, antes de declarar una columna obligatoria.
- **Unir textos por grupo con una función de Python es lento** (4 s para 194.000 brotes). Como la mayoría de brotes tiene una sola especie, basta con unir textos solo en los grupos con varios valores (`_unir_valores`).
- **Los modelos de lenguaje mandan a veces números como texto** (`"10"`). `aplicar_filtro` convierte los parámetros a su tipo con pydantic antes de llamar al filtro.

## 2026-12-19. Tarea 4B (gráficos e informe EDA)
- **`np.logspace` puede dejar fuera el valor máximo** por redondeo (10 ** log10(x) no siempre es x) y el histograma pierde una fila sin avisar. Usa `np.geomspace`, que conserva exactos los extremos. Lo detectó el test que compara la suma de las barras con el número de filas.
- **El pie de figura con la cita se solapaba con etiquetas largas o giradas.** Con `constrained_layout` todos los elementos quedan dentro del lienzo y el pie, colocado por debajo, ya no se solapa.
- **Un SVG de matplotlib cambia en cada guardado** (fecha e identificadores aleatorios). Con `metadata={"Date": None}` y `svg.hashsalt` fijo, el mismo gráfico da el mismo archivo byte a byte.
- **`tabla_cruzada` con casos o muertos sumaba unidades distintas** (animales, colmenas, kg) sin avisar. Ahora avisa, como `recuentos`.

## 2026-12-19. Tarea 5 (análisis espacial)
- **La región "Europe" de WAHIS no cabe en EPSG:3035**: incluye Rusia hasta el Pacífico y Asia central. No asumas que "Europa" en WAHIS es la Europa de la proyección LAEA.
- **pytest recoge como test cualquier función importada cuyo nombre empiece por `test_`**, también `test_knox`. Se evita con `test_knox.__test__ = False` en el código.
- **esda va a cambiar la hipótesis alternativa de LISA** (aviso de obsolescencia). Se fija `alternative="two-sided"` para que los resultados no cambien al actualizar esda.
- **DBSCAN espacio-temporal sin métrica propia**: basta con pasar a `DBSCAN(metric="precomputed")` una matriz dispersa con un 1 en cada par de vecinos (cerca en espacio y en tiempo) y `eps=1`.
- **Con el archivo completo**, `vecino_mas_cercano` tarda 13 s (35 s con `solo_anteriores`) para 154.671 brotes con localización precisa; DBSCAN y Knox sobre los 75.548 brotes de PPA, 2 a 4 s (Knox con 99 permutaciones).

## 2026-12-19. Tarea 6 (reproducibilidad y agentes)
- **En mcp 2.x, `FastMCP` pasó a llamarse `MCPServer`** (`mcp.server.mcpserver`) y los atributos de los modelos de datos están en snake_case (`input_schema`, no `inputSchema`). Los ejemplos de internet con `from mcp.server.fastmcp import FastMCP` son de mcp 1.x.
- **El cliente MCP de smolagents (`ToolCollection.from_mcp`, vía mcpadapt 0.1.20) no funciona con mcp 2.x** (importa `streamablehttp_client`, que ya no existe) y con mcp 1.x necesita además `websockets`.
- **Para repetir un resultado byte a byte** hay que leer los datos por su ruta absoluta (la ruta aparece en el informe) y no escribir fechas de creación dentro del archivo de resultado.
- **Las sugerencias de los filtros llegan como avisos de Python**, que un agente no ve: las herramientas los recogen y los devuelven en el texto de la respuesta.
- **La herramienta `@tool` de smolagents necesita el código fuente de la función** (`inspect.getsource`): no funciona con funciones definidas en una consola interactiva.

## 2026-12-19. Tarea 7 (evaluación)
- **Haversine y la geodésica WGS84 no dan la misma distancia**: difieren hasta un 0,4 % en la muestra (0,9 km a menos de 300 km de Varsovia). Un brote a 99,8 km puede quedar dentro con un método y fuera con el otro. La pregunta del radio coincide porque no hay brotes entre 99 y 101 km; si cambia la muestra, revísala.
- **`recuentos` sin agrupación devuelve una fila por unidad** (animales, colmenas, kg) cuando hay varias. Para "¿cuántos brotes hay en total?" el agente tiene que sumar los brotes de esas filas o usar `filtrar_brotes`. Es un punto que la evaluación con modelos pequeños debe vigilar.
- **`resumen_campo` no daba el número de valores distintos** de un campo de texto, así que un agente no podía responder "¿cuántas especies distintas...?" sin contar filas de otra tabla. Ahora va en `attrs["valores_distintos"]`, que las herramientas devuelven como "Información adicional".
- **Las respuestas de referencia se calculan sin epitools** (pandas puro) y un test comprueba que las funciones de epitools llegan a los mismos 30 valores: si una diferencia aparece, es un error de una de las dos implementaciones, no del modelo.
- **`unstack` y `stack` pierden `attrs`**: `serie_temporal` con `por` devolvía la tabla sin la procedencia de los datos, y la figura salía con la cita de WOAH sin fecha ni autor y sin la fuente en su `.json`. Ahora copia los `attrs` de la entrada. Revisa los `attrs` en las funciones que remodelan tablas.
- **OpenCode arranca el servidor MCP con su propio entorno**: no activa entornos virtuales, así que el comando debe ser la ruta completa de `epitools-mcp` si no está en el PATH. El servidor ya no importa smolagents (solo necesita el paquete `mcp`), lo que acelera el arranque.
- **Una norma sin una llamada que la cumpla no se cumple**: `AGENTS.md` pedía validar el esquema en la entrada, pero ninguna función llamaba a `validar`. Ahora lo hace `leer_wahis` (0,13 s con el archivo completo). Lo detectó la revisión automática del PR, igual que los fallos con subconjuntos de 0 o 1 brotes, que un filtro de agente produce con facilidad.

