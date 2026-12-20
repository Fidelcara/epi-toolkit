"""Filtros temporales avanzados: brotes activos, ventanas móviles y temporadas."""

from datetime import date

import pandas as pd

from epitools.filtros.basicos import CampoFecha
from epitools.limpieza import MOTIVOS_INTRODUCCION


def activos_en_fecha(df: pd.DataFrame, fecha: date | str) -> pd.DataFrame:
    """Brotes activos en una fecha: empezaron ese día o antes y no habían terminado.

    Un brote sin fecha de fin se considera activo.

    Args:
        df: Datos de brotes.
        fecha: Fecha de referencia (`"2024-06-30"`).

    Returns:
        Filas con `outbreak_start_date` <= fecha y (`outbreak_end_date` >= fecha
        o fecha de fin vacía).
    """
    fecha = pd.Timestamp(fecha)
    fin = df["outbreak_end_date"]
    mascara = (df["outbreak_start_date"] <= fecha) & (fin.isna() | (fin >= fecha))
    return df[mascara]


def ventana_movil(
    df: pd.DataFrame,
    fecha_referencia: date | str,
    dias: int,
    campo: CampoFecha = "outbreak_start_date",
) -> pd.DataFrame:
    """Brotes de los últimos `dias` días hasta `fecha_referencia` (incluida).

    Con `dias=7` y referencia el día 10, incluye los días 4 a 10.

    Args:
        df: Datos de brotes.
        fecha_referencia: Último día de la ventana.
        dias: Longitud de la ventana en días.
        campo: Fecha que se usa (inicio del brote por defecto).

    Returns:
        Filas cuya fecha cae dentro de la ventana.
    """
    fin = pd.Timestamp(fecha_referencia)
    inicio = fin - pd.Timedelta(days=dias)
    fechas = df[campo]
    return df[(fechas > inicio) & (fechas <= fin)]


def por_temporada(
    df: pd.DataFrame, meses: list[int], campo: CampoFecha = "outbreak_start_date"
) -> pd.DataFrame:
    """Brotes de ciertos meses del año, de cualquier año (estacionalidad).

    Args:
        df: Datos de brotes.
        meses: Meses del 1 (enero) al 12 (diciembre). Ejemplo: `[12, 1, 2]` para el invierno.
        campo: Fecha que se usa (inicio del brote por defecto).

    Returns:
        Filas cuya fecha cae en esos meses.
    """
    return df[df[campo].dt.month.isin(meses)]


def primeras_apariciones(df: pd.DataFrame) -> pd.DataFrame:
    """Brotes notificados como introducción: primera aparición o cepa nueva en país o zona.

    Usa `motivo_normalizado` (requiere `limpiar_wahis`): primera_aparicion_pais,
    primera_aparicion_zona, nueva_cepa_pais y nueva_cepa_zona.

    Returns:
        Filas notificadas como introducción.

    No hace: no incluye enfermedades emergentes ni hospedadores nuevos.
    """
    if "motivo_normalizado" not in df:
        raise KeyError("Falta 'motivo_normalizado': aplica antes limpiar_wahis().")
    return df[df["motivo_normalizado"].isin(MOTIVOS_INTRODUCCION)]
