"""Autocorrelación espacial por áreas: I de Moran global y local (LISA) con esda.

Entrada típica: la salida de `agregar_por_area` (un polígono por área con el
número de brotes). Referencias: Moran (1950); Anselin (1995) para LISA.
"""

from typing import Literal

import esda
import geopandas as gpd
import numpy as np
from libpysal.weights import KNN, Queen, Rook, W

from epitools.espacial.comun import crs_metrico

Pesos = Literal["queen", "rook", "knn"]

# Cuadrantes del diagrama de Moran en esda (1 a 4)
CUADRANTES = {1: "alto-alto", 2: "bajo-alto", 3: "bajo-bajo", 4: "alto-bajo"}


def pesos_espaciales(gdf_areas: gpd.GeoDataFrame, pesos: Pesos = "queen", k: int = 8) -> W:
    """Matriz de pesos espaciales estandarizada por filas.

    - "queen": vecinos los polígonos que comparten un borde o un vértice.
    - "rook": vecinos solo los que comparten un borde.
    - "knn": los `k` polígonos con el centroide más cercano (útil si hay islas).

    Args:
        gdf_areas: Polígonos con CRS.
        pesos: Tipo de vecindad.
        k: Número de vecinos para "knn".

    Returns:
        Objeto `W` de libpysal con `transform = "r"`.
    """
    if pesos == "knn":
        centroides = gdf_areas.to_crs(crs_metrico(gdf_areas)).centroid
        w = KNN.from_dataframe(gpd.GeoDataFrame(geometry=centroides), k=k)
    else:
        w = (Queen if pesos == "queen" else Rook).from_dataframe(gdf_areas, use_index=False)
    w.transform = "r"
    return w


def autocorrelacion_global(
    gdf_areas: gpd.GeoDataFrame,
    campo: str,
    pesos: Pesos = "queen",
    k: int = 8,
    permutaciones: int = 999,
    semilla: int = 12345,
) -> dict:
    """I de Moran global: ¿las áreas vecinas tienen valores parecidos?

    Cuándo usarla: para saber si los brotes (o una tasa) se agrupan en el
    espacio más de lo esperable por azar. I > 0: áreas con valores parecidos
    juntas; I < 0: valores alternos (como un damero); I ≈ esperado: sin patrón.

    Args:
        gdf_areas: Polígonos con el campo que se analiza (por ejemplo, la
            salida de `agregar_por_area`).
        campo: Columna numérica.
        pesos: Vecindad: "queen", "rook" o "knn".
        k: Vecinos para "knn".
        permutaciones: Permutaciones para el valor p.
        semilla: Semilla para que el valor p sea reproducible.

    Returns:
        Diccionario con `I`, `esperado` (−1/(n−1)), `z` y `p` (de las
        permutaciones, unilateral en la dirección observada), `n`, `pesos` y
        `permutaciones`.

    No hace: no corrige por el distinto tamaño de población de las áreas (para
    tasas con poblaciones muy distintas, considera la I de Moran empírica bayesiana).
    """
    w = pesos_espaciales(gdf_areas, pesos, k)
    np.random.seed(semilla)  # esda.Moran usa el generador global de numpy
    moran = esda.Moran(gdf_areas[campo].to_numpy(dtype=float), w, permutations=permutaciones)
    return {
        "I": float(moran.I),
        "esperado": float(moran.EI),
        "z": float(moran.z_sim),
        "p": float(moran.p_sim),
        "n": int(moran.n),
        "pesos": pesos,
        "permutaciones": permutaciones,
    }


def autocorrelacion_local(
    gdf_areas: gpd.GeoDataFrame,
    campo: str,
    pesos: Pesos = "queen",
    k: int = 8,
    permutaciones: int = 999,
    alfa: float = 0.05,
    semilla: int = 12345,
) -> gpd.GeoDataFrame:
    """LISA (I de Moran local): qué áreas forman agrupaciones de valores altos o bajos.

    Cuándo usarla: después de un I de Moran global significativo, para
    localizar las agrupaciones (alto-alto, bajo-bajo) y las áreas atípicas
    (alto-bajo, bajo-alto).

    Args:
        gdf_areas: Polígonos con el campo que se analiza.
        campo: Columna numérica.
        pesos: Vecindad: "queen", "rook" o "knn".
        k: Vecinos para "knn".
        permutaciones: Permutaciones condicionales para los valores p (bilaterales).
        alfa: Nivel de significación.
        semilla: Semilla para que los valores p sean reproducibles.

    Returns:
        Copia de `gdf_areas` con `lisa_i`, `lisa_p`, `lisa_cuadrante`,
        `lisa_significativo` y `lisa_clase` (el cuadrante si es significativo
        o "no significativo").

    No hace: no corrige por comparaciones múltiples: con muchas áreas, algunas
    salen significativas por azar (considera un `alfa` menor o la corrección FDR).
    """
    w = pesos_espaciales(gdf_areas, pesos, k)
    lisa = esda.Moran_Local(
        gdf_areas[campo].to_numpy(dtype=float),
        w,
        permutations=permutaciones,
        seed=semilla,
        alternative="two-sided",  # bilateral, como recomienda esda (más conservador)
    )
    resultado = gdf_areas.copy()
    resultado["lisa_i"] = lisa.Is
    resultado["lisa_p"] = lisa.p_sim
    resultado["lisa_cuadrante"] = [CUADRANTES[q] for q in lisa.q]
    resultado["lisa_significativo"] = lisa.p_sim < alfa
    resultado["lisa_clase"] = resultado["lisa_cuadrante"].where(
        resultado["lisa_significativo"], "no significativo"
    )
    return resultado
