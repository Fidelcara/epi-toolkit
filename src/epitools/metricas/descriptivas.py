"""Métricas descriptivas: resumen de campos, completitud, recuentos y tablas cruzadas.

Recuerda: una fila es brote × especie × informe. Las funciones que cuentan
brotes quitan antes las filas repetidas del mismo brote y ponderan por
`n_outbreaks_cluster` (una fila cluster representa varios brotes).
"""

import warnings
from typing import Literal

import pandas as pd

from epitools.io.wahis import RECUENTOS

# Nombre en español de cada recuento en las tablas de salida
NOMBRES_RECUENTO = {
    "susceptible": "susceptibles",
    "cases": "casos",
    "dead": "muertos",
    "killed_disposed": "sacrificados",
    "slaughtered": "sacrificados_consumo",
    "vaccinated": "vacunados",
}


def agrupar(df: pd.DataFrame, por: list[str]):
    """Agrupa por las columnas `por`, o en un único grupo "total" si la lista está vacía."""
    if por:
        return df.groupby(por, dropna=False, observed=True, sort=False)
    return df.groupby(lambda _: "total")


def finalizar(tabla: pd.DataFrame | pd.Series, por: list[str]) -> pd.DataFrame:
    """Pasa el índice de grupos a columnas (o lo elimina si no hay grupos)."""
    return tabla.reset_index() if por else tabla.reset_index(drop=True)


def brotes_unicos(df: pd.DataFrame, por: list[str]) -> pd.DataFrame:
    """Una fila por brote dentro de cada grupo de `por` (quita especies e informes repetidos)."""
    return df.drop_duplicates(["outbreak_id", *por])


def peso_brotes(df: pd.DataFrame, ponderar_cluster: bool) -> pd.Series:
    """Número de brotes que representa cada fila: `n_outbreaks_cluster` o 1."""
    if ponderar_cluster:
        return df["n_outbreaks_cluster"]
    return pd.Series(1, index=df.index)


def contar_brotes(
    df: pd.DataFrame, por: list[str] | None = None, ponderar_cluster: bool = True
) -> pd.Series:
    """Número de brotes por grupo: cada brote cuenta una vez y los clusters, varias.

    Args:
        df: Datos de brotes.
        por: Columnas de agrupación. Sin agrupación devuelve el total.
        ponderar_cluster: Contar las filas cluster como `n_outbreaks_cluster` brotes.

    Returns:
        Serie `brotes` con un valor por grupo (o con índice "total").
    """
    por = list(por or [])
    unicos = brotes_unicos(df, por)
    peso = peso_brotes(unicos, ponderar_cluster)
    if not por:
        return pd.Series({"total": peso.sum()}, name="brotes")
    return peso.groupby([unicos[c] for c in por], dropna=False).sum().rename("brotes")


def resumen_campo(df: pd.DataFrame, campo: str) -> pd.DataFrame:
    """Resume un campo según su tipo (numérico, fecha o categórico).

    Cuándo usarla: para explorar un campo y su calidad. Describe las filas tal
    como están (brote × especie × informe); para contar brotes usa `recuentos`.

    - Numérico: n, vacíos, media, desviación típica, mínimo, cuartiles, máximo y suma.
    - Fecha: n, vacíos, mínimo, máximo y número de filas por año.
    - Categórico (texto o lógico): frecuencia y porcentaje de los 20 valores
      más frecuentes, "otros" con el resto y "vacíos". El número de valores
      distintos va en `attrs["valores_distintos"]`.

    Args:
        df: Datos de brotes.
        campo: Nombre de la columna.

    Returns:
        DataFrame con columnas `campo`, `tipo`, `estadistico`, `valor` y
        `porcentaje` (este último solo en los categóricos).
    """
    serie = df[campo]
    vacios = int(serie.isna().sum())
    if pd.api.types.is_numeric_dtype(serie) and not pd.api.types.is_bool_dtype(serie):
        tipo = "numerico"
        filas = [
            ("n", int(serie.count())),
            ("vacios", vacios),
            ("media", serie.mean()),
            ("desviacion_tipica", serie.std()),
            ("minimo", serie.min()),
            ("q1", serie.quantile(0.25)),
            ("mediana", serie.median()),
            ("q3", serie.quantile(0.75)),
            ("maximo", serie.max()),
            ("suma", serie.sum()),
        ]
    elif pd.api.types.is_datetime64_any_dtype(serie):
        tipo = "fecha"
        por_anio = serie.dt.year.value_counts().sort_index()
        filas = [
            ("n", int(serie.count())),
            ("vacios", vacios),
            ("minimo", serie.min()),
            ("maximo", serie.max()),
        ] + [(f"año {int(anio)}", int(n)) for anio, n in por_anio.items()]
    else:
        tipo = "categorico"
        frecuencias = serie.value_counts()
        filas = [(str(valor), int(n)) for valor, n in frecuencias.head(20).items()]
        if len(frecuencias) > 20:
            filas.append(("otros", int(frecuencias.iloc[20:].sum())))
        filas.append(("vacios", vacios))
    resultado = pd.DataFrame(filas, columns=["estadistico", "valor"])
    resultado.insert(0, "tipo", tipo)
    resultado.insert(0, "campo", campo)
    resultado["porcentaje"] = (
        resultado["valor"].astype(float) / len(df) * 100 if tipo == "categorico" else float("nan")
    )
    if tipo == "categorico":
        resultado.attrs["valores_distintos"] = len(frecuencias)
    return resultado


def completitud(df: pd.DataFrame, por: str | None = None) -> pd.DataFrame:
    """Porcentaje de valores vacíos de cada columna, en total o por grupo.

    Args:
        df: Datos de brotes.
        por: Columna para separar por grupos (por ejemplo `"country"` o
            `"disease_eng"`). Si es None, se calcula sobre todas las filas.

    Returns:
        Sin `por`: columnas `columna`, `n_vacios` y `pct_vacio`, ordenadas de
        más a menos vacía. Con `por`: una fila por columna y una columna por
        grupo con el porcentaje de vacíos.
    """
    if por is None:
        resultado = pd.DataFrame({"n_vacios": df.isna().sum(), "pct_vacio": df.isna().mean() * 100})
        resultado.index.name = "columna"
        return resultado.sort_values("pct_vacio", ascending=False).reset_index()
    tabla = df.isna().groupby(df[por]).mean().T * 100
    tabla.index.name = "columna"
    return tabla.reset_index()


def recuentos(
    df: pd.DataFrame, por: list[str] | None = None, ponderar_cluster: bool = True
) -> pd.DataFrame:
    """Cuenta brotes, eventos y países, y suma casos, muertos, sacrificados y vacunados.

    Cuándo usarla: para cualquier pregunta de "cuántos brotes" o "cuántos casos".

    - `brotes`: cada brote cuenta una vez por grupo; con `ponderar_cluster`
      una fila cluster cuenta como `n_outbreaks_cluster` brotes.
    - Las sumas de recuentos usan todas las filas. Si los datos no están
      consolidados, equivale a la política "suma" de `consolidar_brote_especie`.
    - Nunca suma recuentos de unidades distintas (animales, colmenas, kg): si
      hay varias, separa los resultados por `quantitative_unit` y avisa.

    Args:
        df: Datos de brotes.
        por: Columnas de agrupación (`["country"]`, `["disease_eng", "region"]`...).
            Sin agrupación, devuelve una fila con los totales.
        ponderar_cluster: Contar las filas cluster como varios brotes.

    Returns:
        DataFrame con `brotes`, `eventos`, `paises`, `filas` y las sumas
        (`susceptibles`, `casos`, `muertos`, `sacrificados`,
        `sacrificados_consumo`, `vacunados`), ordenado por brotes.
        `attrs["vacios"]` indica cuántas filas no tenían cada recuento.
    """
    por = list(por or [])
    if df["quantitative_unit"].nunique() > 1 and "quantitative_unit" not in por:
        warnings.warn(
            "Hay recuentos en varias unidades (animales, colmenas, kg...): "
            "los resultados se separan por 'quantitative_unit'.",
            stacklevel=2,
        )
        por.append("quantitative_unit")

    grupos = agrupar(df, por)
    tabla = pd.DataFrame(
        {
            "brotes": contar_brotes(df, por, ponderar_cluster),
            "eventos": grupos["epi_event_id"].nunique(),
            "paises": grupos["iso_code"].nunique(),
            "filas": grupos.size(),
        }
    )
    for col in RECUENTOS:
        tabla[NOMBRES_RECUENTO[col]] = grupos[col].sum(min_count=1)
    resultado = finalizar(tabla.sort_values("brotes", ascending=False), por)
    resultado.attrs["vacios"] = {col: int(df[col].isna().sum()) for col in RECUENTOS}
    return resultado


def tabla_cruzada(
    df: pd.DataFrame,
    filas: str,
    columnas: str,
    valor: Literal["brotes", "casos", "muertos"] = "brotes",
    ponderar_cluster: bool = True,
) -> pd.DataFrame:
    """Tabla de doble entrada de brotes, casos o muertos.

    Args:
        df: Datos de brotes.
        filas: Columna para las filas (por ejemplo `"region"`).
        columnas: Columna para las columnas (por ejemplo `"epi_unit"`).
        valor: `"brotes"` (ponderados por cluster), `"casos"` o `"muertos"`.
        ponderar_cluster: Contar las filas cluster como varios brotes.

    Returns:
        DataFrame con una fila por valor de `filas` y una columna por valor de
        `columnas`; las combinaciones sin datos valen 0.
    """
    if valor == "brotes":
        serie = contar_brotes(df, [filas, columnas], ponderar_cluster)
    else:
        if df["quantitative_unit"].nunique() > 1:
            warnings.warn(
                "Se suman recuentos de varias unidades (animales, colmenas, kg...): "
                "filtra antes una sola 'quantitative_unit'.",
                stacklevel=2,
            )
        col = "cases" if valor == "casos" else "dead"
        serie = df.groupby([filas, columnas], dropna=False)[col].sum()
    return serie.unstack(columnas, fill_value=0)
