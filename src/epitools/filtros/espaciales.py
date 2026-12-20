"""Filtros espaciales: caja geográfica, polígono y radio alrededor de un punto.

Funcionan con un DataFrame normal (usan `longitude` y `latitude`, WGS84) o con
un GeoDataFrame, y devuelven el mismo tipo que reciben.
"""

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from pyproj import Geod

_GEOD = Geod(ellps="WGS84")


def por_caja(df: pd.DataFrame, oeste: float, sur: float, este: float, norte: float) -> pd.DataFrame:
    """Brotes dentro de una caja de longitudes y latitudes (grados WGS84).

    Si `oeste` es mayor que `este`, la caja cruza el antimeridiano (180°).

    Args:
        df: Datos de brotes.
        oeste, sur, este, norte: Límites de la caja en grados.

    Returns:
        Filas dentro de la caja (límites incluidos).
    """
    lon, lat = df["longitude"], df["latitude"]
    en_lon = (lon >= oeste) & (lon <= este) if oeste <= este else (lon >= oeste) | (lon <= este)
    return df[en_lon & (lat >= sur) & (lat <= norte)]


def por_poligono(df: pd.DataFrame, poligono: gpd.GeoDataFrame | str) -> pd.DataFrame:
    """Brotes dentro de un polígono (o de la unión de varios).

    Args:
        df: Datos de brotes.
        poligono: GeoDataFrame con polígonos o ruta a un GeoPackage, GeoJSON o
            shapefile. Se reproyecta a WGS84 si hace falta.

    Returns:
        Filas cuyo punto está dentro o en el borde del polígono.
    """
    if isinstance(poligono, str):
        poligono = gpd.read_file(poligono)
    zona = poligono.to_crs("EPSG:4326").union_all()
    shapely.prepare(zona)  # acelera la consulta con muchos puntos
    dentro = shapely.intersects_xy(zona, df["longitude"].to_numpy(), df["latitude"].to_numpy())
    return df[dentro]


def distancia_km(df: pd.DataFrame, lon: float, lat: float) -> pd.Series:
    """Distancia geodésica (elipsoide WGS84) de cada brote a un punto, en km."""
    n = len(df)
    _, _, metros = _GEOD.inv(
        np.full(n, lon), np.full(n, lat), df["longitude"].to_numpy(), df["latitude"].to_numpy()
    )
    return pd.Series(metros / 1000, index=df.index, name="distancia_km")


def por_radio(df: pd.DataFrame, lon: float, lat: float, radio_km: float) -> pd.DataFrame:
    """Brotes a una distancia geodésica menor o igual que `radio_km` de un punto.

    La distancia se mide sobre el elipsoide WGS84, no en grados.

    Args:
        df: Datos de brotes.
        lon, lat: Coordenadas del centro (grados WGS84).
        radio_km: Radio en kilómetros.

    Returns:
        Filas dentro del radio.
    """
    return df[distancia_km(df, lon, lat) <= radio_km]
