"""Normalización de los datos y consolidación a la unidad de análisis.

Recuerda: una fila de WAHIS es brote × especie × informe. Las funciones de
consolidación reducen los datos a una fila por brote y especie, o por brote.
"""

import warnings
from functools import cache
from importlib.resources import files
from typing import Literal

import pandas as pd

from epitools.io.wahis import RECUENTOS

# Motivos que indican una introducción (primera aparición o cepa nueva)
MOTIVOS_INTRODUCCION = [
    "primera_aparicion_pais",
    "primera_aparicion_zona",
    "nueva_cepa_pais",
    "nueva_cepa_zona",
]

# Columnas que dependen de la especie (no del brote)
COLUMNAS_ESPECIE = [
    "species",
    "grupo_especie",
    "is_wild",
    "wild_type",
    "water_type",
    "morbidity",
    "mortality",
    "flag_casos_mayor_susceptibles",
    *RECUENTOS,
]


@cache
def cargar_referencia(nombre: str) -> dict[str, str]:
    """Lee una tabla de correspondencia de `epitools/referencias` como diccionario.

    Args:
        nombre: `"especies"` o `"motivos"`.

    Returns:
        Diccionario valor original -> valor normalizado.
    """
    tabla = pd.read_csv(files("epitools.referencias") / f"{nombre}.csv", dtype=str)
    return dict(zip(tabla.iloc[:, 0], tabla.iloc[:, 1], strict=True))


def limpiar_wahis(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza etiquetas y añade columnas de ayuda, sin quitar ni cambiar filas.

    Cuándo usarla: después de `leer_wahis` y antes de filtrar por grupo de
    especie o por motivo de notificación.

    Añade:
        - `motivo_normalizado`: motivo de notificación sin erratas
          (`reccurence disease` -> `recurrencia_enfermedad`).
        - `grupo_especie`: porcino_domestico, jabali, aves_corral,
          aves_silvestres, bovino, ovino_caprino... (`referencias/especies.csv`).
        - `flag_casos_mayor_susceptibles`: casos > susceptibles (no se corrige).
        - `flag_localizacion_aproximada`: copia de `location_approx`.
    Además pasa `wild_type` a minúsculas ("Wild" y "wild" son lo mismo).

    Args:
        df: Datos leídos con `leer_wahis`.

    Returns:
        Copia de los datos con las columnas nuevas. Las columnas originales no
        cambian, salvo `wild_type`.

    No hace: no elimina filas, no consolida informes ni corrige recuentos.
    """
    df = df.copy()
    df["wild_type"] = df["wild_type"].str.lower()

    motivos = df["reason_for_notification"].map(cargar_referencia("motivos"))
    grupos = df["species"].map(cargar_referencia("especies"))
    for nombre, serie, original in [
        ("motivos", motivos, "reason_for_notification"),
        ("especies", grupos, "species"),
    ]:
        desconocidos = sorted(df.loc[serie.isna(), original].dropna().unique())
        if desconocidos:
            warnings.warn(
                f"{len(desconocidos)} valores sin correspondencia en la tabla de {nombre} "
                f"(quedan como 'sin_clasificar'): {desconocidos[:10]}",
                stacklevel=2,
            )
    df["motivo_normalizado"] = motivos.fillna("sin_clasificar")
    df["grupo_especie"] = grupos.fillna("sin_clasificar")
    df["flag_casos_mayor_susceptibles"] = df["cases"] > df["susceptible"]
    df["flag_localizacion_aproximada"] = df["location_approx"]
    return df


def consolidar_brote_especie(
    df: pd.DataFrame, politica: Literal["suma", "ultimo_informe"] = "suma"
) -> pd.DataFrame:
    """Reduce los datos a una fila por brote y especie, juntando sus informes.

    El mismo brote y especie puede aparecer en varios informes de seguimiento.
    Cuándo usarla: antes de sumar casos o calcular tasas, para no mezclar
    informes. Aplícala antes de convertir a GeoDataFrame.

    Políticas para los recuentos (susceptibles, casos, muertos...):
        - `"suma"`: suma los recuentos de todos los informes (supone que cada
          seguimiento añade animales nuevos). Es la opción por defecto hasta
          confirmar cómo notifica WAHIS los seguimientos.
        - `"ultimo_informe"`: toma, para cada recuento, el último valor no
          vacío por fecha de informe (supone que cada seguimiento sustituye al
          anterior; los seguimientos suelen dejar vacío lo que no cambia).

    El resto de columnas toma el último valor no vacío (fecha de fin del brote,
    datos del último informe). Se añaden `n_informes` y
    `primera_fecha_informe` (para medir el retraso de notificación).

    Args:
        df: Datos de `leer_wahis` (con o sin `limpiar_wahis`).
        politica: `"suma"` o `"ultimo_informe"`.

    Returns:
        DataFrame con una fila por `outbreak_id` × `species`. La política usada
        queda en `attrs["consolidacion"]`.
    """
    nuevas = ["n_informes", "primera_fecha_informe"]
    orden = df.sort_values(["reporting_date", "report_number"], kind="stable")
    grupos = orden.groupby(["outbreak_id", "species"], sort=False)

    resultado = grupos.last()  # último valor no vacío de cada columna
    if politica == "suma":
        resultado[RECUENTOS] = grupos[RECUENTOS].sum(min_count=1)
    # Si los datos ya estaban consolidados, se acumulan los valores previos
    resultado["n_informes"] = grupos["n_informes"].sum() if "n_informes" in df else grupos.size()
    col_fecha = "primera_fecha_informe" if "primera_fecha_informe" in df else "reporting_date"
    resultado["primera_fecha_informe"] = grupos[col_fecha].min()

    columnas = [c for c in df.columns if c not in nuevas] + nuevas
    resultado = resultado.reset_index()[columnas]
    if "flag_casos_mayor_susceptibles" in resultado:
        resultado["flag_casos_mayor_susceptibles"] = resultado["cases"] > resultado["susceptible"]
    resultado.attrs = {**df.attrs, "consolidacion": politica}
    return resultado


def _unir_valores(df: pd.DataFrame, columna: str) -> pd.Series:
    """Valores distintos de `columna` en cada brote, ordenados y separados por "; "."""
    unicos = df[["outbreak_id", columna]].drop_duplicates().sort_values(columna)
    grupos = unicos.groupby("outbreak_id", sort=False)[columna]
    resultado = grupos.first()
    # Solo los brotes con varios valores necesitan unir textos (la mayoría tiene uno)
    varios = grupos.size() > 1
    multiples = unicos[unicos["outbreak_id"].isin(varios.index[varios])]
    resultado[varios] = multiples.groupby("outbreak_id")[columna].agg("; ".join)
    return resultado


def consolidar_brote(
    df: pd.DataFrame, politica: Literal["suma", "ultimo_informe"] = "suma"
) -> pd.DataFrame:
    """Reduce los datos a una fila por brote, juntando especies e informes.

    Cuándo usarla: para análisis por brote (duraciones, mapas, clusters),
    donde cada brote debe contar una sola vez.

    Si hay brotes repetidos por informe, primero aplica
    `consolidar_brote_especie` con la política indicada. Después suma los
    recuentos de todas las especies del brote (en la extracción de referencia
    ningún brote mezcla unidades de recuento).

    Args:
        df: Datos de `leer_wahis` (con o sin `limpiar_wahis`).
        politica: Política para los informes repetidos (ver
            `consolidar_brote_especie`).

    Returns:
        DataFrame con una fila por `outbreak_id` y las columnas del brote, más:
        `especies` y `grupos_especie` (listas separadas por "; "),
        `n_especies`, `is_wild` (True si alguna especie es silvestre) y
        `n_brotes` (= `n_outbreaks_cluster`, brotes que representa la fila).

    No hace: no conserva columnas propias de cada especie (`wild_type`,
    `morbidity`...). Filtra por especie o silvestre antes de consolidar.
    """
    if df.duplicated(["outbreak_id", "species"]).any():
        df = consolidar_brote_especie(df, politica)
    grupos = df.groupby("outbreak_id", sort=False)

    columnas_brote = [c for c in df.columns if c not in [*COLUMNAS_ESPECIE, "outbreak_id"]]
    resultado = grupos[columnas_brote].first()
    resultado[RECUENTOS] = grupos[RECUENTOS].sum(min_count=1)
    resultado["especies"] = _unir_valores(df, "species")
    if "grupo_especie" in df:
        resultado["grupos_especie"] = _unir_valores(df, "grupo_especie")
    resultado["n_especies"] = grupos.size()
    resultado["is_wild"] = grupos["is_wild"].any()
    resultado["n_brotes"] = resultado["n_outbreaks_cluster"]

    resultado = resultado.reset_index()
    resultado.attrs = {**df.attrs, "consolidacion": df.attrs.get("consolidacion", politica)}
    return resultado
