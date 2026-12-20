"""Lectura de las extracciones de brotes de WAHIS (WOAH).

Una fila de la extracción es brote × especie × informe, no un brote
(ver DICCIONARIO_DATOS.md).
"""

import hashlib
import re
from datetime import datetime
from pathlib import Path

import geopandas as gpd
import pandas as pd

from epitools.esquema import validar

# Tipos de las columnas (nombres ya en minúsculas), según DICCIONARIO_DATOS.md
COLUMNAS_FECHA = [
    "event_start_date",
    "event_confirmation_date",
    "event_closing_date",
    "date_last_occurrence",
    "reporting_date",
    "outbreak_start_date",
    "outbreak_end_date",
]
COLUMNAS_ENTERAS = [
    "epi_event_id",
    "disease_id",
    "report_id",
    "report_number",
    "n_outbreaks_cluster",
    "ob_area_id",
    "level1_area_id",
    "country_area_id",
]
COLUMNAS_ENTERAS_CON_VACIOS = ["level2_area_id", "level3_area_id"]
COLUMNAS_LOGICAS = ["is_cluster", "location_approx", "is_wild"]
RECUENTOS = ["susceptible", "cases", "dead", "killed_disposed", "slaughtered", "vaccinated"]
COLUMNAS_DECIMALES = ["longitude", "latitude", *RECUENTOS, "morbidity", "mortality"]


def hash_archivo(ruta: str | Path) -> str:
    """Calcula el hash SHA-256 de un archivo (identifica la versión exacta de los datos)."""
    sha = hashlib.sha256()
    with open(ruta, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(1 << 20), b""):
            sha.update(bloque)
    return sha.hexdigest()


def _normalizar_nombres(df: pd.DataFrame) -> pd.DataFrame:
    """Pasa los nombres de columna a minúsculas en snake_case (`IN_FUR` -> `in_fur`)."""
    nombres = [re.sub(r"\W+", "_", str(c).strip()).strip("_").lower() for c in df.columns]
    return df.set_axis(nombres, axis=1)


def _tipar(df: pd.DataFrame) -> pd.DataFrame:
    """Convierte cada columna al tipo del diccionario de datos.

    Funciona igual si la entrada viene como texto (CSV, xlsx leído con dtype=str)
    o ya tipada (parquet). Las columnas que no aparecen en las listas se dejan
    como texto.
    """
    df = df.copy()
    for col in df.columns:
        if col in COLUMNAS_FECHA:
            df[col] = pd.to_datetime(df[col], format="ISO8601")
        elif col in COLUMNAS_ENTERAS:
            df[col] = pd.to_numeric(df[col]).astype("int64")
        elif col in COLUMNAS_ENTERAS_CON_VACIOS:
            df[col] = pd.to_numeric(df[col]).astype("Int64")
        elif col in COLUMNAS_DECIMALES:
            df[col] = pd.to_numeric(df[col]).astype("float64")
        elif col in COLUMNAS_LOGICAS:
            df[col] = df[col].astype(str).str.strip().str.lower().eq("true")
    # El identificador de brote es un código: se trata como texto
    if "outbreak_id" in df.columns:
        df["outbreak_id"] = df["outbreak_id"].astype(str)
    return df


def leer_wahis(ruta: str | Path) -> pd.DataFrame:
    """Lee una extracción de brotes de WAHIS y devuelve un DataFrame tipado.

    Cuándo usarla: siempre como primer paso, antes de limpiar, filtrar o analizar.
    Acepta el `.xlsx` original (usa la hoja cuyo nombre empieza por `infur`),
    un `.csv` con las mismas columnas o un `.parquet` creado con `cachear_parquet`.

    Args:
        ruta: Ruta al archivo de datos.

    Returns:
        DataFrame con nombres de columna en minúsculas y tipos del diccionario,
        validado con el esquema común (`esquema.validar`). En
        `df.attrs["fuente"]` quedan la ruta, el hash SHA-256 del archivo y la
        fecha de lectura (necesarios para la reproducibilidad).

    Raises:
        ValueError: si los datos no cumplen el esquema; el mensaje nombra la
            columna, la comprobación y la fila de cada error.

    No hace: no limpia ni consolida los datos. Una fila sigue siendo
    brote × especie × informe.
    """
    ruta = Path(ruta)
    if ruta.suffix == ".parquet":
        df = pd.read_parquet(ruta)
    elif ruta.suffix == ".csv":
        df = pd.read_csv(ruta, dtype=str)
    else:
        hojas = pd.ExcelFile(ruta).sheet_names
        hoja = next(h for h in hojas if h.lower().startswith("infur"))
        df = pd.read_excel(ruta, sheet_name=hoja, dtype=str)

    origen = df.attrs.get("fuente")  # un parquet propio guarda la fuente original
    df = _tipar(_normalizar_nombres(df))
    df.attrs["fuente"] = {
        "ruta": str(ruta),
        "sha256": hash_archivo(ruta),
        "leido": datetime.now().isoformat(timespec="seconds"),
    }
    if origen:
        df.attrs["fuente"]["origen"] = origen
    return validar(df)  # se valida en la entrada; el resto del paquete confía en el esquema


def cachear_parquet(ruta_xlsx: str | Path, ruta_parquet: str | Path | None = None) -> Path:
    """Convierte la extracción a parquet para leerla en segundos en lugar de minutos.

    Si el parquet ya existe y es más reciente que el original, no hace nada.

    Args:
        ruta_xlsx: Ruta al archivo original (xlsx o csv).
        ruta_parquet: Ruta de salida. Por defecto, la misma con extensión `.parquet`.

    Returns:
        Ruta del archivo parquet.
    """
    ruta_xlsx = Path(ruta_xlsx)
    ruta_parquet = Path(ruta_parquet) if ruta_parquet else ruta_xlsx.with_suffix(".parquet")
    if not ruta_parquet.exists() or ruta_parquet.stat().st_mtime < ruta_xlsx.stat().st_mtime:
        leer_wahis(ruta_xlsx).to_parquet(ruta_parquet, index=False)
    return ruta_parquet


def a_geodataframe(df: pd.DataFrame, crs: str = "EPSG:4326") -> gpd.GeoDataFrame:
    """Convierte la tabla de brotes en un GeoDataFrame de puntos.

    Args:
        df: Datos con las columnas `longitude` y `latitude` (WGS84).
        crs: Sistema de referencia de salida. Por defecto, WGS84 (EPSG:4326).

    Returns:
        GeoDataFrame con el mismo número de filas y una geometría de punto por fila.

    No hace: no elimina las localizaciones aproximadas (`location_approx`).
    """
    puntos = gpd.points_from_xy(df["longitude"], df["latitude"])
    gdf = gpd.GeoDataFrame(df.copy(), geometry=puntos, crs="EPSG:4326")
    if crs != "EPSG:4326":
        gdf = gdf.to_crs(crs)
    gdf.attrs = dict(df.attrs)
    return gdf
