"""Piezas comunes del análisis espacial: CRS métrico y un punto por brote."""

import warnings

import geopandas as gpd
import numpy as np
import pandas as pd

RADIO_TIERRA_KM = 6371.0088  # radio medio de la Tierra (IUGG), para distancias sobre la esfera

# Zona de uso aproximada de EPSG:3035 (ETRS89 / LAEA Europa)
_EUROPA_LON = (-35.0, 45.0)
_EUROPA_LAT = (25.0, 85.0)


def limites_geograficos(datos: pd.DataFrame) -> tuple[float, float, float, float]:
    """(lon_min, lat_min, lon_max, lat_max) de una tabla de brotes o de un GeoDataFrame."""
    if isinstance(datos, gpd.GeoDataFrame):
        return tuple(datos.to_crs("EPSG:4326").total_bounds)
    lon, lat = datos["longitude"], datos["latitude"]
    return (lon.min(), lat.min(), lon.max(), lat.max())


def crs_metrico(datos: pd.DataFrame) -> str:
    """Elige un sistema de referencia proyectado (en metros) para la zona de los datos.

    Cuándo usarla: antes de medir áreas o densidades. Las funciones de este
    módulo la llaman solas si no se indica un CRS.

    - Todos los puntos en Europa: EPSG:3035 (LAEA Europa, de igual área).
    - Zona pequeña (hasta 12° de longitud): UTM de la zona del centro
      (EPSG:326xx al norte del ecuador y EPSG:327xx al sur).
    - Zona mayor (un continente o el mundo): ESRI:54009 (Mollweide, de igual
      área). Conserva las áreas, pero deforma las distancias: las distancias
      de `patrones` se miden sobre la esfera y no dependen de esta elección.

    Args:
        datos: Tabla de brotes (`longitude`, `latitude`) o GeoDataFrame con CRS.

    Returns:
        Código del CRS, por ejemplo "EPSG:3035" o "EPSG:32737".

    No hace: no trata datos que cruzan el antimeridiano (longitud ±180°).
    """
    lon_min, lat_min, lon_max, lat_max = limites_geograficos(datos)
    en_europa = (
        _EUROPA_LON[0] <= lon_min
        and lon_max <= _EUROPA_LON[1]
        and _EUROPA_LAT[0] <= lat_min
        and lat_max <= _EUROPA_LAT[1]
    )
    if en_europa:
        return "EPSG:3035"
    if lon_max - lon_min <= 12:
        zona = min(int(((lon_min + lon_max) / 2 + 180) // 6) + 1, 60)
        return f"EPSG:{(32600 if (lat_min + lat_max) / 2 >= 0 else 32700) + zona}"
    return "ESRI:54009"


def puntos_brote(df: pd.DataFrame, excluir_aproximadas: bool = True) -> pd.DataFrame:
    """Una fila por brote (su ubicación es la misma en todas sus filas de especies e informes).

    Args:
        df: Datos de brotes.
        excluir_aproximadas: Quitar los brotes con `location_approx` (sus
            coordenadas son centroides de divisiones administrativas) y avisar
            de cuántos son.

    Returns:
        Tabla con un brote por fila e índice 0..n-1.
    """
    puntos = df.drop_duplicates("outbreak_id").reset_index(drop=True)
    if excluir_aproximadas:
        aproximadas = puntos["location_approx"].fillna(False).astype(bool)
        if aproximadas.any():
            warnings.warn(
                f"Se excluyen {int(aproximadas.sum())} brotes con localización aproximada "
                "(location_approx): sus coordenadas son centroides administrativos.",
                stacklevel=3,
            )
        puntos = puntos[~aproximadas].reset_index(drop=True)
    return puntos


def radianes(puntos: pd.DataFrame) -> np.ndarray:
    """Coordenadas (latitud, longitud) en radianes, como pide la métrica haversine de sklearn."""
    return np.radians(puntos[["latitude", "longitude"]].to_numpy(dtype=float))


def fechas_en_dias(fechas: pd.Series) -> np.ndarray:
    """Fechas como días (decimales) desde 1970, para restarlas rápido con numpy."""
    return fechas.to_numpy("datetime64[ns]").astype("int64") / 86_400e9
