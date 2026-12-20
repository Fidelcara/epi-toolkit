"""Ejecuciones reproducibles: datos + consolidación + filtro + función + parámetros.

Un análisis queda descrito por completo en un `manifiesto.json`:

    {"epitools": "0.1.0", "fecha": "...",
     "datos": {"ruta": ".../infur_20261012.parquet", "sha256": "..."},
     "consolidacion": null, "filtro": {...},
     "funcion": "metricas.recuentos", "parametros": {"por": ["country"]},
     "archivos_extra": {}, "resultado": {"archivo": "resultado.csv", "sha256": "..."},
     "avisos": [...]}

`ejecutar_analisis` hace el recorrido completo (leer → limpiar → consolidar →
filtrar → función) y guarda el resultado con su manifiesto.
`repetir_ejecucion` vuelve a ejecutar un manifiesto sin necesidad de un modelo
de lenguaje y comprueba que el resultado es idéntico byte a byte.
"""

import json
import tempfile
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd

import epitools
from epitools import espacial, graficos, metricas
from epitools.filtros import aplicar_filtro
from epitools.filtros.basicos import CampoFecha
from epitools.io.wahis import hash_archivo, leer_wahis
from epitools.limpieza import consolidar_brote_especie, limpiar_wahis


def autocorrelacion_por_area(
    df: pd.DataFrame,
    limites: gpd.GeoDataFrame,
    campo_id: str,
    valor: Literal["brotes", "casos", "muertos"] = "brotes",
    pesos: espacial.autocorrelacion.Pesos = "queen",
    k: int = 8,
    permutaciones: int = 999,
    semilla: int = 12345,
) -> dict:
    """Agrega los brotes por área (`agregar_por_area`) y calcula su I de Moran global.

    Returns:
        El diccionario de `autocorrelacion_global`.
    """
    areas = espacial.agregar_por_area(df, limites, campo_id, valor)
    return espacial.autocorrelacion_global(areas, valor, pesos, k, permutaciones, semilla)


def grafico_serie_temporal(
    df: pd.DataFrame,
    frecuencia: Literal["W", "M", "Y"] = "M",
    por: str | None = None,
    campo_fecha: CampoFecha = "outbreak_start_date",
    escala_log: bool = False,
    idioma: graficos.estilo.Idioma = "es",
):
    """Calcula `metricas.serie_temporal` y la dibuja con `graficos.serie_temporal`.

    Returns:
        `(fig, ax)` de matplotlib.
    """
    serie = metricas.serie_temporal(df, frecuencia, campo_fecha, [por] if por else None)
    return graficos.serie_temporal(serie, por=por, escala_log=escala_log, idioma=idioma)


# Funciones que se pueden ejecutar y repetir desde un manifiesto. Todas reciben
# la tabla de brotes como primer argumento y parámetros que caben en un JSON.
FUNCIONES: dict[str, Callable] = {
    "metricas.resumen_campo": metricas.resumen_campo,
    "metricas.completitud": metricas.completitud,
    "metricas.recuentos": metricas.recuentos,
    "metricas.tabla_cruzada": metricas.tabla_cruzada,
    "metricas.tasas": metricas.tasas,
    "metricas.tiempos": metricas.tiempos,
    "metricas.serie_temporal": metricas.serie_temporal,
    "metricas.estacionalidad": metricas.estacionalidad,
    "espacial.agregar_por_area": espacial.agregar_por_area,
    "espacial.autocorrelacion_por_area": autocorrelacion_por_area,
    "espacial.vecino_mas_cercano": espacial.vecino_mas_cercano,
    "espacial.clusters_dbscan": espacial.clusters_dbscan,
    "espacial.test_knox": espacial.test_knox,
    "espacial.densidad_nucleo": espacial.densidad_nucleo,
    "espacial.mapa_brotes": espacial.mapa_brotes,
    "graficos.barras_categoria": graficos.barras_categoria,
    "graficos.histograma": graficos.histograma,
    "graficos.completitud_campos": graficos.completitud_campos,
    "graficos.serie_temporal": grafico_serie_temporal,
    "graficos.estacionalidad": graficos.estacionalidad,
    "graficos.retrasos": graficos.retrasos,
    "graficos.mapa_calor_cruzado": graficos.mapa_calor_cruzado,
    "graficos.dispersion": graficos.dispersion,
    "graficos.informe_eda": graficos.informe_eda,
}


@dataclass
class Ejecucion:
    """Resultado de `ejecutar_analisis`.

    Attributes:
        resultado: Lo que devuelve la función (tabla, figura, diccionario...).
        manifiesto: Descripción completa de la ejecución (ver el docstring del módulo).
        archivo: Archivo principal guardado, o None si no se indicó carpeta.
    """

    resultado: Any
    manifiesto: dict
    archivo: Path | None


def guardar_resultado(resultado: Any, carpeta: Path) -> Path:
    """Escribe el resultado en el formato que le corresponde y devuelve el archivo principal.

    - Tabla: `resultado.csv`. GeoDataFrame: `resultado.geojson`.
    - Figura: `resultado.png` y `resultado.svg` (con la cita de WOAH).
    - Superficie de densidad: `resultado.tif` (necesita `rasterio`).
    - Diccionario: `resultado.json`.
    - Ruta (el informe EDA, que ya se escribe en la carpeta): la propia ruta.
    """
    if isinstance(resultado, tuple):  # los gráficos devuelven (fig, ax)
        resultado = resultado[0]
    if isinstance(resultado, plt.Figure):
        return graficos.guardar_figura(resultado, carpeta / "resultado")[0]
    if isinstance(resultado, gpd.GeoDataFrame):
        ruta = carpeta / "resultado.geojson"
        resultado.to_file(ruta, driver="GeoJSON")
        return ruta
    if isinstance(resultado, pd.Series):
        resultado = resultado.reset_index()
    if isinstance(resultado, pd.DataFrame):
        ruta = carpeta / "resultado.csv"
        resultado.to_csv(ruta, index=False, lineterminator="\n")
        return ruta
    if isinstance(resultado, espacial.Superficie):
        return espacial.guardar_geotiff(resultado, carpeta / "resultado.tif")
    if isinstance(resultado, Path):
        return resultado
    ruta = carpeta / "resultado.json"
    ruta.write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    return ruta


def ejecutar_analisis(
    datos: str | Path | pd.DataFrame,
    funcion: str,
    parametros: dict | None = None,
    especificacion_filtro: dict | None = None,
    consolidacion: Literal["suma", "ultimo_informe"] | None = None,
    carpeta: str | Path | None = None,
) -> Ejecucion:
    """Ejecuta un análisis completo y, si se indica `carpeta`, lo guarda con su manifiesto.

    Cuándo usarla: para cualquier resultado que vaya a publicarse o compartirse,
    porque deja escrito todo lo necesario para repetirlo exactamente.

    Pasos: leer los datos (si se da una ruta) → `limpiar_wahis` →
    `consolidar_brote_especie` (si se pide) → `aplicar_filtro` (si se da) →
    función. Los avisos se guardan en el manifiesto y se vuelven a emitir.

    Args:
        datos: Ruta del archivo WAHIS, o la tabla tal como la devuelve
            `leer_wahis` (sin limpiar ni filtrar: el recorrido lo hace esta función).
        funcion: Nombre de la función en `FUNCIONES`, por ejemplo "metricas.recuentos".
        parametros: Parámetros de la función (sin la tabla), que quepan en un JSON.
            Un parámetro `limites` con una ruta se lee como capa vectorial.
        especificacion_filtro: Filtro de `aplicar_filtro`.
        consolidacion: Política de `consolidar_brote_especie`, o None para no consolidar.
        carpeta: Carpeta donde guardar el resultado y `manifiesto.json`.

    Returns:
        `Ejecucion` con el resultado, el manifiesto y el archivo principal.

    Raises:
        ValueError: si la función no existe, si el filtro no es válido o si no
            selecciona ninguna fila.

    No hace: no guarda copia de los datos de entrada; el manifiesto guarda su
    ruta y su hash SHA-256 para comprobar que son los mismos al repetir.
    """
    if funcion not in FUNCIONES:
        raise ValueError(f"Función desconocida: '{funcion}'. Disponibles: {', '.join(FUNCIONES)}")
    parametros = dict(parametros or {})
    carpeta = Path(carpeta) if carpeta else None

    with warnings.catch_warnings(record=True) as avisos:
        warnings.simplefilter("always")
        tabla = leer_wahis(Path(datos).resolve()) if isinstance(datos, str | Path) else datos
        fuente = tabla.attrs["fuente"]
        tabla = limpiar_wahis(tabla)
        if consolidacion:
            tabla = consolidar_brote_especie(tabla, consolidacion)
        if especificacion_filtro:
            tabla = aplicar_filtro(tabla, especificacion_filtro)
            if tabla.empty:  # casi siempre es un error del filtro: mejor pararse que dar 0
                motivos = "; ".join(str(a.message) for a in avisos)
                raise ValueError(
                    "El filtro no selecciona ninguna fila. Corrígelo antes de analizar."
                    + (f" Avisos: {motivos}" if motivos else "")
                )

        # Parámetros que son archivos: se leen y se guarda su hash
        argumentos, archivos_extra = dict(parametros), {}
        if isinstance(argumentos.get("limites"), str):
            ruta_limites = Path(argumentos["limites"]).resolve()
            argumentos["limites"] = gpd.read_file(ruta_limites)
            archivos_extra["limites"] = {
                "ruta": str(ruta_limites),
                "sha256": hash_archivo(ruta_limites),
            }
        if funcion == "graficos.informe_eda":  # el informe se escribe en la carpeta
            argumentos["carpeta_salida"] = carpeta or Path(tempfile.mkdtemp(prefix="epitools_"))

        resultado = FUNCIONES[funcion](tabla, **argumentos)
        archivo = None
        if carpeta:
            carpeta.mkdir(parents=True, exist_ok=True)
            archivo = guardar_resultado(resultado, carpeta)

    mensajes = list(
        dict.fromkeys(str(a.message) for a in avisos if issubclass(a.category, UserWarning))
    )
    for mensaje in mensajes:
        warnings.warn(mensaje, stacklevel=2)

    manifiesto = {
        "epitools": epitools.__version__,
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "datos": {"ruta": str(Path(fuente["ruta"]).resolve()), "sha256": fuente["sha256"]},
        "consolidacion": consolidacion,
        "filtro": especificacion_filtro,
        "funcion": funcion,
        "parametros": parametros,
        "archivos_extra": archivos_extra,
        "resultado": None,
        "avisos": mensajes,
    }
    if archivo:
        manifiesto["resultado"] = {"archivo": archivo.name, "sha256": hash_archivo(archivo)}
        (carpeta / "manifiesto.json").write_text(
            json.dumps(manifiesto, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
    return Ejecucion(resultado, manifiesto, archivo)


def repetir_ejecucion(
    ruta_manifiesto: str | Path,
    carpeta: str | Path | None = None,
    ruta_datos: str | Path | None = None,
) -> dict:
    """Repite una ejecución a partir de su manifiesto y compara los resultados byte a byte.

    Cuándo usarla: para comprobar que un resultado publicado se puede
    reproducir, o para regenerarlo con otra versión de epitools y ver si cambia.

    Args:
        ruta_manifiesto: Ruta de `manifiesto.json`.
        carpeta: Dónde guardar la repetición. Por defecto, `repeticion/` junto
            al manifiesto.
        ruta_datos: Ruta de los datos si el archivo se ha movido (debe tener el
            mismo hash que el original).

    Returns:
        Diccionario con `identico` (True si el archivo es igual byte a byte),
        `sha256_original`, `sha256_nuevo` y `archivo` (el resultado repetido).

    Raises:
        ValueError: si el archivo de datos o un archivo extra (como `limites`)
            no tiene el hash del manifiesto.
    """
    ruta_manifiesto = Path(ruta_manifiesto)
    manifiesto = json.loads(ruta_manifiesto.read_text(encoding="utf-8"))
    ruta_datos = Path(ruta_datos or manifiesto["datos"]["ruta"])
    if hash_archivo(ruta_datos) != manifiesto["datos"]["sha256"]:
        raise ValueError(
            f"El archivo de datos {ruta_datos} no es el del manifiesto (hash SHA-256 distinto)."
        )
    # Archivos extra: mismo hash y la ruta absoluta registrada (no la relativa original)
    parametros = dict(manifiesto["parametros"])
    for nombre, extra in manifiesto["archivos_extra"].items():
        if hash_archivo(extra["ruta"]) != extra["sha256"]:
            raise ValueError(
                f"El archivo '{nombre}' ({extra['ruta']}) no es el del manifiesto "
                "(hash SHA-256 distinto)."
            )
        parametros[nombre] = extra["ruta"]
    carpeta = Path(carpeta) if carpeta else ruta_manifiesto.parent / "repeticion"
    nueva = ejecutar_analisis(
        ruta_datos,
        manifiesto["funcion"],
        parametros,
        manifiesto["filtro"],
        manifiesto["consolidacion"],
        carpeta,
    )
    original, repetido = manifiesto["resultado"]["sha256"], nueva.manifiesto["resultado"]["sha256"]
    return {
        "identico": original == repetido,
        "sha256_original": original,
        "sha256_nuevo": repetido,
        "archivo": str(nueva.archivo),
    }
