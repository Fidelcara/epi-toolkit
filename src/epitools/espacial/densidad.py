"""Densidad de núcleo (kernel density) de brotes sobre una malla regular."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter

from epitools.espacial.comun import crs_metrico, puntos_brote
from epitools.io.wahis import a_geodataframe
from epitools.metricas.descriptivas import peso_brotes


@dataclass
class Superficie:
    """Superficie de densidad en una malla regular (filas de norte a sur, como un ráster).

    Attributes:
        densidad: Brotes por km² en cada celda.
        x_min: Borde oeste de la malla, en metros del `crs`.
        y_max: Borde norte de la malla, en metros del `crs`.
        resolucion_m: Lado de cada celda en metros.
        crs: Sistema de referencia de la malla.
        ancho_banda_km: Desviación típica del núcleo gaussiano.
        n_brotes: Brotes (ponderados) usados en la estimación.
    """

    densidad: np.ndarray
    x_min: float
    y_max: float
    resolucion_m: float
    crs: str
    ancho_banda_km: float
    n_brotes: float

    @property
    def transform(self) -> tuple[float, ...]:
        """Transformación afín (a, b, c, d, e, f) de rasterio: x = c + a·col, y = f + e·fila."""
        return (self.resolucion_m, 0.0, self.x_min, 0.0, -self.resolucion_m, self.y_max)

    @property
    def extension(self) -> tuple[float, float, float, float]:
        """(x_min, x_max, y_min, y_max), lista para `imshow(extent=...)`."""
        filas, columnas = self.densidad.shape
        return (
            self.x_min,
            self.x_min + columnas * self.resolucion_m,
            self.y_max - filas * self.resolucion_m,
            self.y_max,
        )

    def integral(self) -> float:
        """Brotes que suma la superficie: densidad × área de cada celda."""
        return float(self.densidad.sum() * (self.resolucion_m / 1000) ** 2)


def densidad_nucleo(
    df: pd.DataFrame,
    ancho_banda_km: float,
    resolucion_km: float,
    ponderar_cluster: bool = True,
    crs: str | None = None,
    excluir_aproximadas: bool = True,
    max_celdas: int = 25_000_000,
) -> Superficie:
    """Estima la densidad de brotes (brotes por km²) con un núcleo gaussiano.

    Cuándo usarla: para mapas de "zonas calientes" que no dependen de los
    límites administrativos.

    Usa la aproximación por malla (Wand 1994): suma los brotes de cada celda y
    suaviza la malla con un filtro gaussiano. Es casi idéntica a la estimación
    exacta si `resolucion_km` es como mucho la mitad de `ancho_banda_km`, y
    mucho más rápida con cientos de miles de puntos. La malla se extiende 4
    anchos de banda alrededor de los puntos, así que la integral de la
    superficie es igual al número de brotes.

    Args:
        df: Datos de brotes.
        ancho_banda_km: Desviación típica del núcleo gaussiano en km. Controla
            el suavizado: valores grandes dan manchas amplias.
        resolucion_km: Lado de cada celda de la malla en km.
        ponderar_cluster: Una fila cluster pesa `n_outbreaks_cluster` brotes.
        crs: CRS métrico de la malla. Por defecto, el de `crs_metrico`.
        excluir_aproximadas: Quitar los brotes con `location_approx` (avisa de cuántos).
        max_celdas: Tamaño máximo de la malla, para no agotar la memoria.

    Returns:
        `Superficie` con la malla, su georreferenciación y los parámetros.
        Guárdala como GeoTIFF con `guardar_geotiff`.

    Raises:
        ValueError: si la malla supera `max_celdas` (aumenta `resolucion_km`
            o filtra una zona más pequeña).

    No hace: no elige el ancho de banda (pruébalo con varios valores o con un
    criterio publicado, como el de Silverman) ni corrige por la población en riesgo.
    """
    puntos = puntos_brote(df, excluir_aproximadas)
    crs = crs or crs_metrico(puntos)
    xy = a_geodataframe(puntos, crs).geometry.get_coordinates().to_numpy()
    pesos = peso_brotes(puntos, ponderar_cluster).to_numpy(dtype=float)

    # Malla alineada a múltiplos de la resolución, con 4 anchos de banda de margen
    sigma, lado = ancho_banda_km * 1000, resolucion_km * 1000
    x_min = np.floor((xy[:, 0].min() - 4 * sigma) / lado) * lado
    y_min = np.floor((xy[:, 1].min() - 4 * sigma) / lado) * lado
    columnas = int(np.ceil((xy[:, 0].max() + 4 * sigma - x_min) / lado))
    filas = int(np.ceil((xy[:, 1].max() + 4 * sigma - y_min) / lado))
    if filas * columnas > max_celdas:
        raise ValueError(
            f"La malla tendría {filas * columnas:,} celdas (máximo {max_celdas:,}): "
            "aumenta resolucion_km o filtra una zona más pequeña."
        )

    # Brotes por celda (filas = y, de sur a norte) y suavizado gaussiano
    conteo, _, _ = np.histogram2d(
        xy[:, 1],
        xy[:, 0],
        bins=[filas, columnas],
        range=[[y_min, y_min + filas * lado], [x_min, x_min + columnas * lado]],
        weights=pesos,
    )
    suave = gaussian_filter(conteo, sigma=sigma / lado, mode="constant", truncate=4.0)
    return Superficie(
        densidad=np.flipud(suave) / resolucion_km**2,  # de norte a sur, en brotes/km²
        x_min=float(x_min),
        y_max=float(y_min + filas * lado),
        resolucion_m=lado,
        crs=crs,
        ancho_banda_km=ancho_banda_km,
        n_brotes=float(pesos.sum()),
    )


def guardar_geotiff(superficie: Superficie, ruta: str | Path) -> Path:
    """Guarda la superficie como GeoTIFF de una banda (float32), lista para QGIS.

    Necesita la dependencia opcional `rasterio`: `pip install "epitools[raster]"`.

    Args:
        superficie: Resultado de `densidad_nucleo`.
        ruta: Ruta del archivo `.tif`.

    Returns:
        Ruta del archivo creado.
    """
    import rasterio  # dependencia opcional
    from affine import Affine

    ruta = Path(ruta)
    filas, columnas = superficie.densidad.shape
    with rasterio.open(
        ruta,
        "w",
        driver="GTiff",
        height=filas,
        width=columnas,
        count=1,
        dtype="float32",
        crs=superficie.crs,
        transform=Affine(*superficie.transform),
    ) as destino:
        destino.write(superficie.densidad.astype("float32"), 1)
        destino.update_tags(
            unidades="brotes/km2",
            ancho_banda_km=superficie.ancho_banda_km,
            n_brotes=superficie.n_brotes,
        )
    return ruta
