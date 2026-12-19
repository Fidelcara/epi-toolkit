"""Análisis espacial de brotes: agregación por áreas, densidad, autocorrelación, clusters y mapas.

Las distancias se miden sobre la esfera; las áreas y densidades, en un CRS
métrico (`crs_metrico`). Por defecto se excluyen las localizaciones
aproximadas (centroides administrativos), salvo en `agregar_por_area`.
"""

from epitools.espacial.agregacion import agregar_por_area
from epitools.espacial.autocorrelacion import (
    autocorrelacion_global,
    autocorrelacion_local,
    pesos_espaciales,
)
from epitools.espacial.comun import RADIO_TIERRA_KM, crs_metrico, puntos_brote
from epitools.espacial.densidad import Superficie, densidad_nucleo, guardar_geotiff
from epitools.espacial.mapas import mapa_brotes
from epitools.espacial.patrones import clusters_dbscan, test_knox, vecino_mas_cercano

__all__ = [
    "RADIO_TIERRA_KM",
    "Superficie",
    "agregar_por_area",
    "autocorrelacion_global",
    "autocorrelacion_local",
    "clusters_dbscan",
    "crs_metrico",
    "densidad_nucleo",
    "guardar_geotiff",
    "mapa_brotes",
    "pesos_espaciales",
    "puntos_brote",
    "test_knox",
    "vecino_mas_cercano",
]
