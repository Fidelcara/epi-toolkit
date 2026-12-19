# Cambios

Formato: una línea por tarea de `ROADMAP.md`, la más reciente arriba.

## 0.1.0 (sin publicar)
- Cierre: README con instalación, uso, agentes, OpenCode y evaluación; pruebas de rendimiento con el archivo completo (`pytest -m lento`); `serie_temporal` con `por` conserva la procedencia de los datos; el servidor MCP ya no importa smolagents. Correcciones de la revisión: `leer_wahis` valida el esquema, `repetir_ejecucion` comprueba el hash de los límites y usa su ruta absoluta, y `vecino_mas_cercano`, `test_knox` y `serie_temporal` tratan los subconjuntos con 0 o 1 brotes.
- Tarea 7: banco de 30 preguntas con respuestas calculadas con pandas (y contrastadas con epitools en los tests), ejecutor de la evaluación por modelo (acierto, pasos, tokens y tiempo), `resumen_campo` informa del número de valores distintos y `crear_agente` acepta `verbosidad`.
- Tarea 6: ejecuciones reproducibles con manifiesto y repetición byte a byte, 12 funciones para agentes con respuesta en texto, herramientas de smolagents con `crear_agente` y servidor MCP por stdio (`epitools-mcp`).
- Tarea 5: CRS métrico automático, agregación por áreas, vecino más cercano (también solo anteriores), densidad de núcleo con exportación a GeoTIFF, I de Moran global y LISA, DBSCAN espacial y espacio-temporal, test de Knox y mapa de brotes.
- Tarea 4B: gráficos con paleta Okabe-Ito (barras, histograma, completitud, serie temporal, estacionalidad, retrasos, mapa de calor y dispersión), `guardar_figura` con cita de WOAH y metadatos JSON, e informe EDA en HTML autocontenido.
- Tarea 4: resumen de campos, completitud, recuentos ponderados por cluster, tasas con IC de Wilson, duraciones y retrasos, series temporales, estacionalidad y tablas cruzadas.
- Tarea 3: especificaciones de filtro JSON con y/o/no y validación legible; filtros espaciales (caja, polígono, radio geodésico) y temporales (activos, ventana móvil, temporada, primeras apariciones).
- Tarea 2: diez filtros básicos sin distinción de mayúsculas ni tildes, con aviso y sugerencias para valores inexistentes.
- Tarea 1: lectura de WAHIS (xlsx, csv, parquet), esquema pandera, limpieza con tablas de especies y motivos, y consolidación por brote-especie y por brote.
- Tarea 0: esqueleto del paquete, configuración de pytest y ruff.
