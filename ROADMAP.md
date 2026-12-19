# Hoja de ruta de `epitools`: herramientas para datos WAHIS

Este documento es la especificación de trabajo para el agente que programa. Lee primero `AGENTS.md`, `LECCIONES.md` y `DICCIONARIO_DATOS.md`.

**Cómo trabajar con esta hoja de ruta**

- Las tareas se hacen en orden de identificador (la 4B va después de la 4 y antes de la 5). No empieces una tarea si sus dependencias no tienen los tests en verde.
- Cada tarea termina con: código en `src/epitools/`, tests en `tests/`, docstring completo y una línea en `CHANGELOG.md`.
- Usa siempre `tests/fixtures/infur_muestra.csv` (3.062 filas) para los tests. El archivo completo solo se usa en las pruebas de rendimiento marcadas con `@pytest.mark.lento`.
- Si una tarea exige una decisión que no está en este documento, no la inventes: añádela a la sección "Preguntas abiertas" y sigue con la siguiente tarea.

## Estado (19-12-2026)

Las tareas 0 a 7 están implementadas en la rama `implementacion-roadmap`, con una línea por tarea en `CHANGELOG.md`. Los tests con la muestra y las 6 pruebas de rendimiento con el archivo completo (`pytest -m lento`) están en verde.

- **Probado:** cada criterio de aceptación tiene su test; el servidor MCP se ha probado con el cliente MCP de Python, con `ToolCollection.from_mcp` de smolagents (mcp 1.x) y con OpenCode 1.19.6, que lista las 12 herramientas y ejecuta `recuentos` (con un modelo simulado).
- **Sin probar:** la evaluación con modelos reales (tarea 7.2), porque necesita Ollama y los modelos. El ejecutor se ha probado con modelos simulados.
- **Pendiente de tu revisión:** las preguntas abiertas y las decisiones tomadas durante la implementación, al final de este documento.

## Principios de diseño

1. **Funciones puras.** Cada herramienta recibe un DataFrame (o GeoDataFrame) y parámetros, y devuelve un objeto nuevo. Nada de estado global, nada de modificar la entrada.
2. **Un esquema común.** Todas las herramientas de análisis trabajan sobre el esquema validado de la tarea 1.2. Los adaptadores de otras fuentes convierten a ese esquema.
3. **Parámetros explícitos y tipados.** Usa `Literal[...]` para valores cerrados (campo de fecha, política de consolidación). El modelo que use las herramientas solo ve el nombre, la descripción y los tipos.
4. **Filtros serializables.** Todo filtro se puede expresar como un diccionario JSON. Ese JSON se guarda con los resultados y permite repetir el análisis sin el modelo.
5. **Transparencia sobre los datos que faltan.** Toda métrica devuelve también cuántas filas entraron en el cálculo y cuántas se excluyeron por valores vacíos.

## Estructura del paquete

```text
epi-toolkit/
├── AGENTS.md
├── LECCIONES.md
├── DICCIONARIO_DATOS.md
├── ROADMAP.md
├── CHANGELOG.md
├── pyproject.toml
├── src/epitools/
│   ├── io/            # lectura y adaptadores (tarea 1)
│   ├── esquema.py     # esquema pandera (tarea 1.2)
│   ├── limpieza.py    # normalización y consolidación (tareas 1.3 y 1.5)
│   ├── filtros/       # básicos, complejos, espaciales (tareas 2 y 3)
│   ├── metricas/      # descriptivas, tasas, tiempos (tarea 4)
│   ├── graficos/      # estilo, gráficos EDA e informe (tarea 4B)
│   ├── espacial/      # agregación, densidad, autocorrelación, clusters (tarea 5)
│   ├── salidas.py     # manifiesto de ejecución (tarea 6.1)
│   └── referencias/   # tablas de correspondencia (especies, motivos)
├── mcp_server/        # tarea 6.3
├── evals/             # tarea 7
└── tests/
    └── fixtures/infur_muestra.csv
```

Dependencias base: `pandas`, `pyarrow`, `openpyxl`, `pandera`, `geopandas`, `shapely`, `pyproj`, `scipy`, `scikit-learn`, `libpysal`, `esda`, `pointpats`, `matplotlib`, `seaborn`, `pytest`, `ruff`. Para la exposición: `mcp`, `smolagents`.

---

## Tarea 0. Infraestructura

**0.1 Esqueleto del paquete.** Crear `pyproject.toml` (Python 3.11 o superior), la estructura anterior, configuración de `ruff` y `pytest`, y un `CHANGELOG.md` vacío.
*Aceptación:* `pip install -e .` funciona, `pytest` se ejecuta sin tests fallidos y `ruff check` no da errores.

---

## Tarea 1. Lectura, esquema y consolidación

**1.1 `leer_wahis(ruta: str | Path) -> pd.DataFrame`** (`io/wahis.py`)
- Lee `.xlsx` (la hoja cuyo nombre empieza por `infur_`), `.csv` o `.parquet`.
- Pasa los nombres de columna a minúsculas en snake_case (`Outbreak_id` → `outbreak_id`, `IN_FUR` → `in_fur`).
- Convierte las fechas a `datetime64` y los identificadores a enteros o texto, según el diccionario.
- Añade en `df.attrs` la ruta, el hash SHA-256 del archivo y la fecha de lectura.
- Función auxiliar `cachear_parquet(ruta_xlsx) -> Path`: el xlsx de 50 MB tarda minutos en leerse; el parquet, segundos.
*Aceptación:* leer la muestra devuelve 3.062 filas y 63 columnas con los tipos del diccionario; leer el mismo archivo dos veces da el mismo hash.

**1.2 `EsquemaWAHIS`** (`esquema.py`, pandera)
- Columnas obligatorias y tipos del diccionario.
- Comprobaciones: longitud entre −180 y 180, latitud entre −90 y 90, recuentos ≥ 0, `outbreak_end_date ≥ outbreak_start_date` si existe, categorías cerradas para `region`, `terra_aqua`, `in_fur`, `quantitative_unit`, `reporting_level`.
- Función `validar(df) -> pd.DataFrame` que lanza un error con un informe legible si algo falla.
*Aceptación:* la muestra valida; un DataFrame con una latitud de 95 falla con un mensaje que nombra la columna y la fila.

**1.3 `limpiar_wahis(df) -> pd.DataFrame`** (`limpieza.py`)
- `wild_type` en minúsculas.
- Columna nueva `motivo_normalizado` a partir de `reason_for_notification` con una tabla en `referencias/motivos.csv` (corrige "reccurence", "New strain in countr"...). Conserva la columna original.
- Columna nueva `grupo_especie` a partir de `referencias/especies.csv` (tabla especie → grupo: porcino doméstico, jabalí, aves de corral, aves silvestres, bovino, ovino-caprino, équidos, abejas, acuicultura, otros). Los valores sin correspondencia quedan como `sin_clasificar` y se listan en un aviso.
- Banderas lógicas: `flag_casos_mayor_susceptibles`, `flag_localizacion_aproximada` (copia de `location_approx`).
*Aceptación:* ninguna fila cambia de número; las columnas originales no cambian; la tabla de especies cubre al menos el 95 % de las filas de la muestra.

**1.4 `a_geodataframe(df, crs: str = "EPSG:4326") -> gpd.GeoDataFrame`** (`io/wahis.py`)
- Geometría de puntos desde `longitude` y `latitude`.
*Aceptación:* devuelve un GeoDataFrame con el mismo número de filas y CRS EPSG:4326.

**1.5 Consolidación a unidad de análisis** (`limpieza.py`)
- `consolidar_brote_especie(df, politica: Literal["suma", "ultimo_informe"]) -> pd.DataFrame`: una fila por `outbreak_id` × `species`. Con `suma`, los recuentos de todos los informes se suman; con `ultimo_informe`, se toma la fila con mayor `reporting_date`. Las fechas de fin toman el último valor no vacío.
- `consolidar_brote(df) -> pd.DataFrame`: una fila por `outbreak_id`, con recuentos sumados entre especies (solo si `quantitative_unit` es la misma), lista de especies y `n_brotes` = `n_outbreaks_cluster`.
- La política elegida se guarda en `df.attrs["consolidacion"]`.
*Aceptación:* tras `consolidar_brote_especie` no hay pares brote-especie repetidos; tras `consolidar_brote` no hay `outbreak_id` repetidos; un test con dos filas inventadas comprueba el resultado de cada política.

---

## Tarea 2. Filtros básicos

Todos en `filtros/basicos.py`. Cada uno recibe `df` y devuelve un DataFrame filtrado. Ninguno modifica la entrada.

| Id | Función | Parámetros | Notas |
| --- | --- | --- | --- |
| 2.1 | `por_enfermedad` | `enfermedad: str \| int`, `coincidencia: Literal["exacta", "contiene"] = "contiene"` | Busca en `disease_id` o en los nombres en inglés, francés y español, sin distinguir mayúsculas ni tildes |
| 2.2 | `por_serotipo` | `serotipos: list[str]` | Sobre `sero_sub_genotype_eng` |
| 2.3 | `por_territorio` | `iso: list[str] \| None`, `region: list[str] \| None`, `nivel1: list[str] \| None` | Al menos uno obligatorio |
| 2.4 | `por_fechas` | `desde`, `hasta`, `campo: Literal["outbreak_start_date", "reporting_date", "event_start_date", "event_confirmation_date"] = "outbreak_start_date"` | Intervalo cerrado; filas sin fecha en ese campo se excluyen y se informa |
| 2.5 | `por_especie` | `especies: list[str] \| None`, `grupos: list[str] \| None` | `grupos` usa `grupo_especie` de 1.3 |
| 2.6 | `por_silvestre` | `silvestre: bool`, `tipo: list[str] \| None` | Sobre `is_wild` y `wild_type` |
| 2.7 | `por_unidad_epi` | `unidades: list[str]` | Sobre `epi_unit` |
| 2.8 | `por_tipo_informe` | `terra_aqua`, `in_fur`, `motivos: list[str] \| None` | `motivos` usa `motivo_normalizado` |
| 2.9 | `por_umbral` | `campo: Literal["susceptible", "cases", "dead", "killed_disposed", "slaughtered", "vaccinated"]`, `minimo`, `maximo` | Excluye vacíos e informa |
| 2.10 | `excluir_localizacion_aproximada` | sin parámetros | Para análisis espaciales finos |

*Aceptación común:* cada filtro tiene un test con resultado conocido calculado a mano sobre la muestra; un valor que no existe devuelve un DataFrame vacío y un aviso con los valores parecidos (por ejemplo, "¿quisiste decir 'African swine fever'?").

---

## Tarea 3. Filtros complejos

**3.1 Especificación de filtro serializable** (`filtros/especificacion.py`)
- Un filtro se describe con un diccionario JSON que combina filtros básicos con `y`, `o` y `no`, anidables:

```json
{"y": [
  {"filtro": "por_enfermedad", "enfermedad": "African swine fever"},
  {"o": [
    {"filtro": "por_territorio", "iso": ["ESP", "PRT"]},
    {"filtro": "por_territorio", "region": ["Africa"]}
  ]},
  {"no": {"filtro": "por_silvestre", "silvestre": true}}
]}
```

- `aplicar_filtro(df, especificacion: dict) -> pd.DataFrame` y `validar_especificacion(especificacion) -> list[str]` (devuelve errores legibles: filtro inexistente, parámetro desconocido, tipo incorrecto).
*Aceptación:* el resultado de la especificación anterior coincide con encadenar los filtros a mano; una especificación con un filtro inexistente devuelve un error que lo nombra.

**3.2 Filtros espaciales** (`filtros/espaciales.py`, sobre GeoDataFrame)
- `por_caja(gdf, oeste, sur, este, norte)`.
- `por_poligono(gdf, poligono: gpd.GeoDataFrame | str)`: acepta un GeoDataFrame o una ruta a GeoPackage/GeoJSON; reproyecta si los CRS difieren.
- `por_radio(gdf, lon, lat, radio_km)`: distancia geodésica, no euclídea en grados.
*Aceptación:* un punto a 9,9 km entra en un radio de 10 km y uno a 10,1 km no (test con coordenadas calculadas con `pyproj.Geod`).

**3.3 Filtros temporales avanzados** (`filtros/temporales.py`)
- `activos_en_fecha(df, fecha)`: brotes con inicio ≤ fecha y (fin ≥ fecha o fin vacío).
- `ventana_movil(df, fecha_referencia, dias, campo=...)`: últimos N días.
- `por_temporada(df, meses: list[int])`.
- `primeras_apariciones(df)`: filas cuyo `motivo_normalizado` es una primera aparición en país o zona, o una cepa nueva.
*Aceptación:* tests con fechas límite (el mismo día de inicio y de fin, fin vacío).

---

## Tarea 4. Métricas estadísticas

Todas en `metricas/`. Cada función devuelve un DataFrame ordenado y en `attrs` el número de filas usadas y excluidas.

**4.1 `resumen_campo(df, campo: str) -> pd.DataFrame`**
- Detecta el tipo de campo:
  - Numérico: n, vacíos, media, desviación típica, mínimo, cuartiles, máximo, suma.
  - Categórico: frecuencia y porcentaje de cada valor (los 20 primeros más "otros"), vacíos.
  - Fecha: mínimo, máximo, vacíos, recuento por año.
*Aceptación:* coincide con `describe()` y `value_counts()` de pandas en la muestra.

**4.2 `completitud(df) -> pd.DataFrame`**: porcentaje de vacíos por columna, agrupable por país o enfermedad (`por: str | None`).

**4.3 `recuentos(df, por: list[str], ponderar_cluster: bool = True) -> pd.DataFrame`**
- Número de brotes (ponderado por `n_outbreaks_cluster` si se pide), eventos distintos, países distintos y suma de casos, muertos, sacrificados y vacunados.
- Nunca suma recuentos con `quantitative_unit` distinta: si hay mezcla, separa por unidad.
*Aceptación:* con `ponderar_cluster=True` el total de brotes de la muestra es igual a la suma de `n_outbreaks_cluster` de las filas únicas por brote.

**4.4 `tasas(df, por: list[str] | None, confianza: float = 0.95) -> pd.DataFrame`**
- Morbilidad aparente (casos / susceptibles), mortalidad aparente (muertos / susceptibles) y letalidad (muertos / casos).
- Intervalos de confianza de Wilson (`statsmodels.stats.proportion.proportion_confint` con `method="wilson"`).
- Solo filas con denominador > 0; excluye filas con `flag_casos_mayor_susceptibles` e informa de cuántas.
*Aceptación:* para 12 casos de 340 susceptibles la morbilidad es 0,0353 con el intervalo de Wilson del 95 % que da statsmodels.

**4.5 `tiempos(df, por: list[str] | None) -> pd.DataFrame`**
- Duración del brote (`outbreak_end_date − outbreak_start_date`).
- Retraso de notificación (`reporting_date − outbreak_start_date`) usando solo el primer informe de cada brote.
- Retraso de confirmación del evento (`event_confirmation_date − event_start_date`).
- Para cada uno: n, mediana, rango intercuartílico, percentil 90.
*Aceptación:* valores negativos se cuentan y se excluyen con aviso, no se eliminan en silencio.

**4.6 `serie_temporal(df, frecuencia: Literal["W", "M", "Y"], campo_fecha=..., por: list[str] | None, ponderar_cluster=True) -> pd.DataFrame`**
- Brotes por periodo, rellenando con 0 los periodos sin brotes.
- `estacionalidad(df, por)`: brotes por mes del año.
*Aceptación:* la suma de la serie es igual al total de `recuentos` con los mismos filtros.

**4.7 `tabla_cruzada(df, filas: str, columnas: str, valor: Literal["brotes", "casos", "muertos"] = "brotes")`.**

---

## Tarea 4B. Análisis exploratorio (EDA) y gráficos

Depende de las tareas 1 y 4. Módulo `graficos/`. Los gráficos se construyen sobre las métricas de la tarea 4: una función de gráfico nunca recalcula por su cuenta lo que ya calcula una métrica, para que tabla y figura no puedan discrepar.

**Reglas comunes a todos los gráficos**
- Cada función devuelve `(fig, ax)` y no llama a `plt.show()`. Así sirve en scripts, cuadernos y agentes.
- Solo matplotlib (y seaborn si simplifica mucho un tipo de gráfico). Nada interactivo en esta tarea.
- Paleta apta para daltonismo (Okabe-Ito) y estilo común definido en un único sitio.
- Títulos y etiquetas en el idioma elegido (`idioma: Literal["es", "en"] = "es"`), con unidades en los ejes.
- Los recuentos de brotes muy sesgados admiten `escala_log: bool`.

**4B.1 Estilo y guardado** (`graficos/estilo.py`)
- `aplicar_estilo()`: fija tipografía, tamaños, rejilla y paleta.
- `guardar_figura(fig, ruta, formatos=("png", "svg"), dpi=300, metadatos: dict | None = None) -> list[Path]`: guarda en cada formato, añade al pie la cita obligatoria de WOAH, escribe al lado un `.json` con los metadatos (función, parámetros, especificación de filtro, versión de `epitools`, hash de los datos) y cierra la figura para no acumular memoria.
*Aceptación:* se crean los archivos pedidos, no están vacíos y el `.json` contiene la especificación de filtro.

**4B.2 Gráficos univariantes** (`graficos/univariantes.py`)
- `barras_categoria(df, campo, top=15, ponderar_cluster=True)`: frecuencias de un campo categórico (enfermedad, especie, unidad epidemiológica...), con "otros" agrupados.
- `histograma(df, campo, bins="auto", escala_log=False)`: distribución de un campo numérico (casos, susceptibles, retrasos).
- `completitud_campos(df, por: str | None = None)`: barras de % vacío por columna, o mapa de calor columna × grupo si se indica `por`.
*Aceptación:* las alturas de las barras coinciden con `recuentos` y `completitud` de la tarea 4.

**4B.3 Gráficos temporales** (`graficos/temporales.py`)
- `serie_temporal(serie, por: str | None = None)`: recibe la salida de `metricas.serie_temporal`. Con más de 5 grupos dibuja paneles pequeños (uno por grupo, mismo eje Y) en lugar de muchas líneas superpuestas.
- `estacionalidad(df, por=None)`: mapa de calor año × mes de brotes.
- `retrasos(df, por: str)`: diagramas de caja del retraso de notificación por grupo, con el número de brotes en cada grupo.
*Aceptación:* la suma de los valores dibujados es igual al total de la métrica de origen.

**4B.4 Gráficos bivariantes** (`graficos/bivariantes.py`)
- `mapa_calor_cruzado(df, filas, columnas, valor="brotes")`: sobre `metricas.tabla_cruzada`.
- `dispersion(df, x, y, color_por=None, escala_log=True)`: por ejemplo, susceptibles frente a casos.

**4B.5 Informe EDA automático** (`graficos/informe.py`)
- `informe_eda(df, carpeta_salida, campos: list[str] | None = None, especificacion_filtro: dict | None = None) -> Path`
- Genera una carpeta con: `resumen.csv` (salida de `resumen_campo` para cada campo), `completitud.csv`, las figuras de 4B.2 y 4B.3 en PNG y un `informe.html` autocontenido (imágenes incrustadas en base64) con la especificación de filtro y la cita de WOAH al principio.
- Por defecto analiza los campos clave: enfermedad, país, región, especie, grupo de especie, unidad epidemiológica, motivo, fechas, recuentos y retrasos.
*Aceptación:* sobre la muestra genera el informe en menos de 30 segundos y el HTML abre sin archivos externos.

**Valoración frente a librerías de EDA genéricas.** ydata-profiling o sweetviz generan informes completos con una línea, pero no saben que una fila es brote × especie × informe ni que los clusters cuentan varios brotes, así que sus recuentos serían engañosos con estos datos. Pueden usarse como complemento para revisar la calidad de los datos crudos, no como informe de resultados.

---

## Tarea 5. Análisis espacial

Todas en `espacial/`. Reproyecta siempre a un CRS métrico antes de medir: EPSG:3035 para Europa o el UTM correspondiente a la zona de estudio (función `crs_metrico(gdf) -> str` que elige UTM a partir del centroide). Por defecto excluyen las localizaciones aproximadas e informan de cuántas.

**5.1 `agregar_por_area(gdf, limites: gpd.GeoDataFrame, campo_id: str, valor=...) -> gpd.GeoDataFrame`**
- Une puntos a polígonos y cuenta brotes (ponderados) o suma casos por polígono.
- Polígonos sin brotes aparecen con 0.
*Aceptación:* la suma por polígonos es igual al total de puntos dentro de los límites.

**5.2 `vecino_mas_cercano(gdf) -> pd.Series`**: distancia en km de cada brote al brote más cercano (opcionalmente solo anteriores en el tiempo: `solo_anteriores: bool`).

**5.3 `densidad_nucleo(gdf, ancho_banda_km, resolucion_km) -> (np.ndarray, transform)`**
- Estimación de densidad de núcleo gaussiano sobre una malla; guarda GeoTIFF opcionalmente (`rasterio`).
*Aceptación:* la integral de la superficie es aproximadamente igual al número de puntos (error < 5 %).

**5.4 `autocorrelacion_global(gdf_areas, campo, pesos: Literal["queen", "knn"] = "queen", k=8)`**
- I de Moran global con `esda.Moran` y 999 permutaciones; devuelve I, valor esperado, z y p.
**5.5 `autocorrelacion_local(gdf_areas, campo, ...)`**
- LISA con `esda.Moran_Local`; añade al GeoDataFrame el cuadrante (alto-alto, bajo-bajo, alto-bajo, bajo-alto) y la significación.
*Aceptación:* con un patrón inventado en damero, la I de Moran es negativa y significativa.

**5.6 `clusters_dbscan(gdf, distancia_km, min_brotes) -> gpd.GeoDataFrame`**
- DBSCAN de `scikit-learn` con métrica haversine (coordenadas en radianes, `algorithm="ball_tree"`).
- Opción espacio-temporal: `dias: int | None` para exigir también cercanía en el tiempo.
*Aceptación:* tres grupos de puntos inventados separados 100 km se detectan como tres clusters con `distancia_km=10`.

**5.7 `test_knox(gdf, distancia_km, dias, permutaciones=999)`**
- Interacción espacio-tiempo con `pointpats` (módulo `spacetime`) o implementación propia equivalente; devuelve el estadístico y el valor p.

**5.8 `mapa_brotes(gdf, color_por: str | None, limites: gpd.GeoDataFrame | None)`** (usa el estilo y `guardar_figura` de 4B.1)
- Mapa estático con matplotlib; leyenda, escala y la cita obligatoria de WOAH al pie.

---

## Tarea 6. Exposición para agentes

**6.1 Manifiesto de ejecución** (`salidas.py`): `guardar_ejecucion(resultado, especificacion_filtro, carpeta)` escribe el resultado (CSV, GeoJSON o PNG) y un `manifiesto.json` con hash del archivo de entrada, versión de `epitools`, política de consolidación, especificación de filtros, función y parámetros llamados, y fecha.
*Aceptación:* `repetir_ejecucion(manifiesto.json)` reproduce el mismo resultado byte a byte con el mismo archivo de entrada.

**6.2 Herramientas para smolagents** (`agentes/herramientas.py`): envolver con `@tool` un conjunto pequeño (no más de 12): `filtrar_brotes` (recibe la especificación JSON de 3.1), `resumen_campo`, `recuentos`, `tasas`, `tiempos`, `serie_temporal`, `agregar_por_area`, `autocorrelacion_global`, `clusters_dbscan`, `mapa_brotes`, `grafico_serie_temporal`, `informe_eda`. Las docstrings explican cuándo usar cada una y qué no hace.

**6.3 Servidor MCP** (`mcp_server/servidor.py`, FastMCP): expone las mismas herramientas que 6.2, leyendo el archivo de datos desde una ruta configurada por variable de entorno.
*Aceptación:* un `CodeAgent` y OpenCode pueden listar y ejecutar las herramientas.

---

## Tarea 7. Evaluación

**7.1 Banco de preguntas** (`evals/preguntas.yaml`): 30 preguntas sobre la muestra con su respuesta calculada directamente con pandas (no con `epitools`), por ejemplo: "¿Cuántos brotes de peste porcina africana en jabalíes notificó Polonia en 2024?", "¿Cuál es la mediana del retraso de notificación de la IAAP en aves de corral en Europa?".
**7.2 Ejecutor** (`evals/ejecutar.py`): lanza el agente con cada modelo, compara con la respuesta esperada (tolerancia numérica configurable) y guarda tasa de acierto, número de pasos y tiempo.

---

## Datos externos necesarios

| Dato | Para qué tareas | Fuente abierta | Licencia | Notas |
| --- | --- | --- | --- | --- |
| Extracción WAHIS de brotes | Todas | WOAH (tu archivo infur) | Cita obligatoria de WOAH | Ya disponible |
| Límites de países | 5.1, 5.8 | Natural Earth | Dominio público | Escala 1:10 m |
| Límites administrativos (nivel 1 y 2) | 5.1, 5.4, 5.5 | geoBoundaries | CC BY 4.0 | GADM es más completo pero no permite redistribución ni uso comercial |
| Tabla de cruce códigos WAHIS ↔ límites | 5.1 | Se construye (tarea nueva cuando haya límites) | Propia | Los códigos `level1_unique_code` de WAHIS no coinciden con otras fuentes |
| Densidad de ganado | Futuras tasas por población | FAO Gridded Livestock of the World (GLW4) | CC BY 4.0 | Denominador para riesgo por área |
| Tabla especie → grupo | 1.3, 2.5 | Se construye a partir de los 977 valores | Propia | Revisión experta necesaria |

## Preguntas abiertas para el usuario

1. Consolidación de informes de seguimiento: ¿los recuentos de un informe posterior para el mismo brote y especie son incrementales (se suman) o sustituyen a los anteriores? La política por defecto será `suma` hasta que se confirme.
2. Agrupación de especies: ¿qué grupos necesitas para tus proyectos (por ejemplo, distinguir aves de corral de traspatio)?
3. Límites administrativos: ¿usas ya alguna capa de límites o se empieza con geoBoundaries?
4. Política `ultimo_informe`: toma el último valor **no vacío** de cada recuento, porque los informes de seguimiento dejan vacíos los recuentos que no cambian. ¿Es la interpretación correcta?

### Decisiones tomadas durante la implementación (revísalas)

5. **CRS para zonas grandes.** La hoja de ruta solo preveía EPSG:3035 y UTM. La región "Europe" de WAHIS incluye Rusia y Asia central, fuera de la zona de uso de EPSG:3035, así que `crs_metrico` usa Mollweide (ESRI:54009, de igual área) para zonas de más de 12° de longitud fuera de Europa. Las distancias se miden siempre sobre la esfera (haversine), así que no dependen de esta elección.
6. **`agregar_por_area` incluye por defecto las localizaciones aproximadas** (el resto de funciones espaciales las excluye). Son centroides administrativos y caen en el polígono correcto si los límites son de ese nivel o de uno superior.
7. **`densidad_nucleo` devuelve un objeto `Superficie`** (malla, CRS, transformación, parámetros) en lugar de la tupla `(np.ndarray, transform)`: sin el CRS, la malla no se puede georreferenciar. El ancho de banda es la desviación típica del núcleo gaussiano.
8. **Autocorrelación:** se añaden los pesos `rook` (los necesita el test del damero) y los valores p de LISA son bilaterales, como recomienda esda.
9. **`estacionalidad` con `por`** dibuja el perfil mensual (% de brotes de cada grupo por mes) en lugar de un mapa de calor por grupo, que no permitiría comparar grupos de distinto tamaño.
10. **Servidor MCP dentro del paquete** (`epitools.agentes.servidor_mcp`, comando `epitools-mcp`), con `mcp_server/servidor.py` como lanzador. Así funciona en cualquier carpeta una vez instalado el paquete.
11. **mcp<2 en el extra `agentes`.** El servidor funciona con mcp 1.x (FastMCP) y 2.x (MCPServer), pero el cliente MCP de smolagents (mcpadapt 0.1.20) solo funciona con mcp 1.x. Cuando mcpadapt se actualice, se puede quitar el límite. Con smolagents no hace falta MCP: `herramientas()` da las mismas funciones.
12. **Las herramientas de agente reciben el filtro como parámetro** en lugar de encadenar un `filtrar_brotes` previo: cada llamada es independiente y su manifiesto basta para repetirla. `filtrar_brotes` sirve para comprobar el filtro.
13. **El informe HTML no lleva fecha de creación**, para que se pueda repetir byte a byte; la fecha está en el manifiesto.
14. **Criterio de acierto de la evaluación.** Se añade a cada pregunta que responda con `final_answer` y solo el número. Se toma el último número de la respuesta (acepta "8,994" y "0,89"); los recuentos deben ser exactos, las proporciones admiten ±0,005 y las medianas y porcentajes ±0,5. `--tolerancia-rel` añade un margen relativo. Los códigos (ISO3) se buscan como palabra completa.
15. **Un agente nuevo por pregunta** (sin memoria de las anteriores) y siempre con la muestra de los tests, porque las respuestas esperadas solo valen para ella.
