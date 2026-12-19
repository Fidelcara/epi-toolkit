"""Agregación de brotes por áreas (polígonos administrativos, celdas de una malla...)."""

import warnings
from typing import Literal

import geopandas as gpd
import pandas as pd

from epitools.espacial.comun import puntos_brote
from epitools.io.wahis import a_geodataframe
from epitools.metricas.descriptivas import peso_brotes


def agregar_por_area(
    df: pd.DataFrame,
    limites: gpd.GeoDataFrame,
    campo_id: str,
    valor: Literal["brotes", "casos", "muertos"] = "brotes",
    ponderar_cluster: bool = True,
    excluir_aproximadas: bool = False,
) -> gpd.GeoDataFrame:
    """Cuenta brotes (o suma casos o muertos) dentro de cada polígono de `limites`.

    Cuándo usarla: para mapas de coropletas y como entrada de
    `autocorrelacion_global` y `autocorrelacion_local`.

    - "brotes": cada brote cuenta una vez y los clusters, como
      `n_outbreaks_cluster` brotes. "casos" y "muertos": suma de todas las filas.
    - Cada punto se asigna a un solo polígono (si cae en el borde entre dos, al primero).
    - Los polígonos sin brotes aparecen con 0.
    - Los puntos fuera de todos los polígonos se cuentan en
      `attrs["fuera_de_limites"]` y se avisa.
    - Por defecto incluye las localizaciones aproximadas: son centroides de
      divisiones administrativas y caen en el polígono correcto si los límites
      son de ese nivel o de uno superior. Exclúyelas si los límites son más finos.

    Args:
        df: Datos de brotes con `longitude` y `latitude`.
        limites: Polígonos con CRS (se reproyectan a EPSG:4326 para la unión).
        campo_id: Columna de `limites` que identifica cada polígono.
        valor: "brotes", "casos" o "muertos".
        ponderar_cluster: Contar las filas cluster como varios brotes (solo "brotes").
        excluir_aproximadas: Quitar los brotes con `location_approx`.

    Returns:
        Copia de `limites`, en su CRS original, con la columna `valor`.
        `attrs` guarda `fuera_de_limites` (puntos) y `valor_fuera_de_limites`.

    No hace: no calcula tasas por población ni por superficie, y no separa
    casos de unidades distintas (avisa si hay varias).
    """
    if valor == "brotes":
        puntos = puntos_brote(df, excluir_aproximadas)
        pesos = peso_brotes(puntos, ponderar_cluster)
    else:
        if df["quantitative_unit"].nunique() > 1:
            warnings.warn(
                "Se suman recuentos de varias unidades (animales, colmenas, kg...): "
                "filtra antes una sola 'quantitative_unit'.",
                stacklevel=2,
            )
        puntos = df.reset_index(drop=True)
        if excluir_aproximadas:
            puntos = puntos[~puntos["location_approx"].fillna(False).astype(bool)]
        pesos = puntos["cases" if valor == "casos" else "dead"].fillna(0)

    # Unión espacial: cada punto con el polígono que lo contiene (el primero si toca dos)
    poligonos = limites[[campo_id, "geometry"]].to_crs("EPSG:4326")
    union = gpd.sjoin(a_geodataframe(puntos)[["geometry"]], poligonos, how="left")
    union = union[~union.index.duplicated(keep="first")]
    fuera = union[campo_id].isna()
    if fuera.any():
        warnings.warn(f"{int(fuera.sum())} puntos quedan fuera de los límites.", stacklevel=2)

    suma = pesos.groupby(union[campo_id]).sum()
    resultado = limites.copy()
    resultado[valor] = resultado[campo_id].map(suma).fillna(0)
    resultado.attrs = {
        "fuera_de_limites": int(fuera.sum()),
        "valor_fuera_de_limites": float(pesos[fuera].sum()),
    }
    return resultado
