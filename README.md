# epi-toolkit

`epitools` es una librería Python para el análisis epidemiológico y espacial de brotes de enfermedades animales a partir de las extracciones de WAHIS (WOAH). Incluye lectura y limpieza de los datos, filtros, métricas, gráficos, análisis espacial, ejecuciones reproducibles y herramientas para agentes de IA (smolagents y MCP).

Los resultados están pensados para publicarse: cada análisis puede guardarse con un manifiesto que permite repetirlo byte a byte, y cada figura lleva la cita obligatoria de WOAH.

## Instalación

Requiere Python 3.11 o superior.

```bash
git clone https://github.com/Fidelcara/epi-toolkit.git
cd epi-toolkit
pip install -e ".[dev]"            # librería, pytest y ruff
pip install -e ".[dev,raster]"     # + exportación de superficies a GeoTIFF (rasterio)
pip install -e ".[dev,agentes]"    # + smolagents y servidor MCP
```

## Datos

La extracción completa de WAHIS no se sube al repositorio (la carpeta `datos/` está en `.gitignore`). Los tests usan la muestra `tests/fixtures/infur_muestra.csv` (3.062 filas).

El xlsx de 50 MB tarda minutos en leerse. Conviértelo una vez a parquet:

```python
from epitools.io import cachear_parquet

ruta = cachear_parquet("datos/infur_20261012.xlsx")  # crea datos/infur_20261012.parquet
```

Antes de analizar, lee `DICCIONARIO_DATOS.md`: una fila de WAHIS es brote × especie × informe, no un brote.

## Uso rápido

```python
from epitools import graficos, metricas
from epitools.filtros import aplicar_filtro
from epitools.io import leer_wahis
from epitools.limpieza import consolidar_brote_especie, limpiar_wahis

df = limpiar_wahis(leer_wahis("tests/fixtures/infur_muestra.csv"))

# Filtro como especificación JSON: se guarda con los resultados y permite repetirlos
filtro = {
    "y": [
        {"filtro": "por_enfermedad", "enfermedad": "African swine fever"},
        {"filtro": "por_territorio", "region": "Europe"},
        {"filtro": "por_fechas", "desde": "2024-01-01", "hasta": "2025-12-31"},
    ]
}
ppa = aplicar_filtro(df, filtro)

metricas.recuentos(ppa, por=["iso_code"])  # brotes (ponderados por cluster), casos, muertos...
metricas.tasas(consolidar_brote_especie(ppa), por=["species"])  # con IC de Wilson al 95 %
metricas.tiempos(ppa, medidas=["retraso_notificacion", "duracion"])

serie = metricas.serie_temporal(ppa, frecuencia="M", por=["iso_code"])
fig, ax = graficos.serie_temporal(serie, por="iso_code")  # devuelven (fig, ax)
graficos.guardar_figura(fig, "salidas/ppa_europa")  # png, svg y json, con la cita de WOAH
```

Módulos principales:

| Módulo | Qué contiene |
| --- | --- |
| `epitools.io` | `leer_wahis` (xlsx, csv, parquet), `cachear_parquet`, `a_geodataframe` |
| `epitools.limpieza` | `limpiar_wahis`, `consolidar_brote_especie`, `consolidar_brote` (políticas `suma` y `ultimo_informe`) |
| `epitools.filtros` | 10 filtros básicos, espaciales (caja, polígono, radio) y temporales, combinables con `y`/`o`/`no` en `aplicar_filtro` |
| `epitools.metricas` | `resumen_campo`, `completitud`, `recuentos`, `tasas`, `tiempos`, `serie_temporal`, `estacionalidad`, `tabla_cruzada` |
| `epitools.graficos` | barras, histograma, completitud, serie temporal, estacionalidad, retrasos, mapa de calor, dispersión e `informe_eda` (HTML autocontenido) |
| `epitools.espacial` | CRS métrico, agregación por áreas, vecino más cercano, densidad de núcleo, I de Moran y LISA, DBSCAN espacial y espacio-temporal, test de Knox y mapa de brotes |
| `epitools.salidas` | `ejecutar_analisis` y `repetir_ejecucion` (manifiesto reproducible) |
| `epitools.agentes` | 12 funciones para agentes, `crear_agente` (smolagents) y el servidor MCP |

Cada función documenta en su docstring qué hace, cuándo usarla y qué no hace.

## Análisis reproducibles

`ejecutar_analisis` lee los datos, los limpia, aplica el filtro, ejecuta la función y guarda el resultado junto a un `manifiesto.json` (hash de los datos, filtro, parámetros, versión de la librería, hash del resultado y avisos):

```python
from epitools.salidas import ejecutar_analisis, repetir_ejecucion

ejecucion = ejecutar_analisis(
    "tests/fixtures/infur_muestra.csv",
    "metricas.recuentos",
    parametros={"por": ["region"]},
    especificacion_filtro={"filtro": "por_enfermedad", "enfermedad": "African swine fever"},
    carpeta="salidas/ppa_por_region",
)
repetir_ejecucion("salidas/ppa_por_region/manifiesto.json")  # {"identico": True, ...}
```

`epitools.salidas.FUNCIONES` lista las 24 funciones disponibles por nombre.

## Agentes de IA

Las 12 funciones de `epitools.agentes.funciones` tienen parámetros sencillos y devuelven texto (el resultado, los avisos y la carpeta con el resultado completo y su manifiesto). Se configuran con variables de entorno:

| Variable | Para qué |
| --- | --- |
| `EPITOOLS_DATOS` | Ruta de los datos (parquet recomendado). Obligatoria. |
| `EPITOOLS_SALIDAS` | Carpeta de resultados (por defecto `./resultados`). |
| `EPITOOLS_AUTOR` | Nombre u organización para la cita de WOAH en las figuras. |

### smolagents con un modelo local (Ollama)

```python
import os

from epitools.agentes.herramientas import crear_agente

os.environ["EPITOOLS_DATOS"] = "datos/infur_20261012.parquet"
agente = crear_agente("ollama_chat/qwen2.5-coder:14b")  # CodeAgent por defecto
agente.run("¿Cuántos brotes de peste porcina africana en jabalíes notificó Polonia en 2024?")
```

`crear_agente(tipo="herramientas")` crea un `ToolCallingAgent` (llamadas JSON) en lugar de un `CodeAgent`. El `CodeAgent` ejecuta en tu equipo el código que escribe el modelo: con modelos que no controles, usa el ejecutor en Docker de smolagents.

### Servidor MCP (OpenCode, Claude Desktop y otros clientes)

El paquete instala el comando `epitools-mcp`, un servidor MCP por stdio con las 12 herramientas. Para OpenCode 1.x, en el `opencode.json` del proyecto:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "epitools": {
      "type": "local",
      "command": ["epitools-mcp"],
      "environment": {
        "EPITOOLS_DATOS": "/ruta/absoluta/datos/infur_20261012.parquet",
        "EPITOOLS_SALIDAS": "/ruta/absoluta/resultados"
      },
      "enabled": true
    }
  }
}
```

Las herramientas aparecen en OpenCode como `epitools_recuentos`, `epitools_tasas`... (comprobado con OpenCode 1.19.6). La documentación de OpenCode 2 pone los servidores dentro de `"mcp": {"servers": {...}}`: revisa la versión que tengas instalada.

Si instalaste epitools en un entorno virtual o de conda, OpenCode no lo activa: pon en `command` la ruta completa del ejecutable (por ejemplo `/ruta/.venv/bin/epitools-mcp`). `opencode mcp list` muestra si el servidor arranca.

Si usas el servidor desde smolagents (`ToolCollection.from_mcp`), necesitas mcp<2: el extra `agentes` ya lo fija. Con smolagents es más sencillo usar directamente `crear_agente`.

## Evaluación de modelos

`evals/preguntas.yaml` tiene 30 preguntas sobre la muestra con su respuesta, calculada con pandas sin usar epitools (`evals/generar_preguntas.py`). Para comparar modelos servidos por Ollama:

```bash
python evals/ejecutar.py --modelos ollama_chat/qwen2.5-coder:7b ollama_chat/qwen2.5-coder:14b
```

Guarda en `evals/resultados/` una fila por modelo y pregunta (acierto, respuesta, pasos, tokens y tiempo) y muestra la tasa de acierto de cada modelo. `--ids P01 P18` limita las preguntas y `--tolerancia-rel 0.01` acepta un 1 % de error relativo.

## Tests y estilo

```bash
pytest                    # tests con la muestra (unos 20 s)
ruff format . && ruff check .
```

Las pruebas de rendimiento con el archivo completo están marcadas como lentas y no se ejecutan por defecto:

```bash
EPITOOLS_DATOS_COMPLETOS=datos/infur_20261012.parquet pytest -m lento
```

## Documentación del proyecto

- `ROADMAP.md`: hoja de ruta tarea a tarea, criterios de aceptación, preguntas abiertas y decisiones tomadas durante la implementación.
- `DICCIONARIO_DATOS.md`: las 63 columnas de la extracción WAHIS y sus problemas de calidad.
- `AGENTS.md`: normas para los agentes que programan en el repositorio.
- `LECCIONES.md`: errores y trampas encontrados en los datos y las librerías.
- `CHANGELOG.md`: cambios por tarea.

## Cita obligatoria de los datos

Toda salida publicada con datos de WAHIS debe llevar esta cita (las figuras la añaden automáticamente con `guardar_figura`, tomando la fecha del nombre del archivo `infur_AAAAMMDD` y el autor de `EPITOOLS_AUTOR`):

> World Organisation for Animal Health (WOAH) (2026) – WAHIS periodical extraction of early warning outbreak data. Retrieved on 2026-10-12. Data extracted by [NOMBRE/ORGANIZACIÓN]. WOAH bears no responsibility for the integrity or accuracy of the data contained herein, not limited to: any deletion, manipulation, or reformatting of data that may have occurred beyond its control.
