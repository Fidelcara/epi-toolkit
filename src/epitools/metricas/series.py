"""Series temporales de brotes y estacionalidad."""

from typing import Literal

import pandas as pd

from epitools.filtros.basicos import CampoFecha
from epitools.metricas.descriptivas import brotes_unicos, peso_brotes


def serie_temporal(
    df: pd.DataFrame,
    frecuencia: Literal["W", "M", "Y"] = "M",
    campo_fecha: CampoFecha = "outbreak_start_date",
    por: list[str] | None = None,
    ponderar_cluster: bool = True,
) -> pd.DataFrame:
    """Número de brotes por semana, mes o año, con 0 en los periodos sin brotes.

    Args:
        df: Datos de brotes.
        frecuencia: `"W"` (semana), `"M"` (mes) o `"Y"` (año).
        campo_fecha: Fecha que se usa (inicio del brote por defecto).
        por: Columnas de agrupación: una serie por grupo.
        ponderar_cluster: Contar las filas cluster como varios brotes.

    Returns:
        DataFrame con las columnas de `por`, `periodo` (fecha de inicio del
        periodo) y `brotes`. Cada brote cuenta una vez por grupo.
    """
    por = list(por or [])
    unicos = brotes_unicos(df, por).dropna(subset=[campo_fecha])
    if unicos.empty:  # ningún brote con fecha: tabla vacía con las mismas columnas
        vacia = unicos[por].assign(
            periodo=pd.Series(dtype="datetime64[ns]"), brotes=pd.Series(dtype="int64")
        )
        vacia.attrs = dict(df.attrs)
        return vacia
    periodo = unicos[campo_fecha].dt.to_period(frecuencia).rename("periodo")
    peso = peso_brotes(unicos, ponderar_cluster)
    tabla = peso.groupby([*[unicos[c] for c in por], periodo]).sum()

    # Rellenar con 0 los periodos sin brotes, entre el primero y el último
    todos = pd.period_range(periodo.min(), periodo.max(), freq=periodo.dt.freq)
    todos.name = "periodo"
    if por:
        tabla = tabla.unstack("periodo", fill_value=0).reindex(columns=todos, fill_value=0)
        tabla = tabla.stack()
    else:
        tabla = tabla.reindex(todos, fill_value=0)
    resultado = tabla.rename("brotes").reset_index()
    resultado["periodo"] = resultado["periodo"].dt.start_time
    resultado.attrs = dict(df.attrs)  # procedencia de los datos (unstack y stack la pierden)
    return resultado


def estacionalidad(
    df: pd.DataFrame,
    por: list[str] | None = None,
    ponderar_cluster: bool = True,
    campo_fecha: CampoFecha = "outbreak_start_date",
) -> pd.DataFrame:
    """Brotes por año y mes (para estudiar la estacionalidad).

    Args:
        df: Datos de brotes.
        por: Columnas de agrupación.
        ponderar_cluster: Contar las filas cluster como varios brotes.
        campo_fecha: Fecha que se usa (inicio del brote por defecto).

    Returns:
        DataFrame con las columnas de `por`, `anio`, `mes` (1-12) y `brotes`.
        Suma `brotes` por `mes` para obtener el perfil estacional.
    """
    por = list(por or [])
    serie = serie_temporal(df, "M", campo_fecha, por, ponderar_cluster)
    serie["anio"] = serie["periodo"].dt.year
    serie["mes"] = serie["periodo"].dt.month
    return serie[[*por, "anio", "mes", "brotes"]]
