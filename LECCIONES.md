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
