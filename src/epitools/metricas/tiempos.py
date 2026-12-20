"""Duraciones y retrasos: duración del brote, retraso de notificación y de confirmación."""

import warnings
from typing import Literal

import pandas as pd

from epitools.metricas.descriptivas import agrupar, finalizar

Medida = Literal["duracion", "retraso_notificacion", "retraso_confirmacion"]
MEDIDAS: tuple[Medida, ...] = ("duracion", "retraso_notificacion", "retraso_confirmacion")


def valores_tiempo(df: pd.DataFrame, medida: Medida, por: list[str] | None = None) -> pd.DataFrame:
    """Calcula una medida de tiempo en días: un valor por brote (o por evento).

    - `duracion`: fin del brote − inicio del brote (fin = última fecha de fin
      notificada; los brotes sin fin quedan vacíos).
    - `retraso_notificacion`: primer informe del brote − inicio del brote.
      Usa `primera_fecha_informe` si los datos están consolidados.
    - `retraso_confirmacion`: confirmación del evento − inicio del evento
      (un valor por evento, no por brote).

    Args:
        df: Datos de brotes.
        medida: Medida que se calcula.
        por: Columnas de agrupación que se conservan en la salida.

    Returns:
        DataFrame con el identificador (`outbreak_id` o `epi_event_id`), las
        columnas de `por` y `dias` (decimal; vacío si falta alguna fecha).
    """
    por = list(por or [])
    if medida == "retraso_confirmacion":
        grupos = df.groupby(["epi_event_id", *por], dropna=False)
        dias = grupos["event_confirmation_date"].min() - grupos["event_start_date"].min()
    else:
        grupos = df.groupby(["outbreak_id", *por], dropna=False)
        inicio = grupos["outbreak_start_date"].min()
        if medida == "duracion":
            dias = grupos["outbreak_end_date"].max() - inicio
        else:
            col = "primera_fecha_informe" if "primera_fecha_informe" in df else "reporting_date"
            dias = grupos[col].min() - inicio
    return (dias.dt.total_seconds() / 86400).rename("dias").reset_index()


def tiempos(
    df: pd.DataFrame,
    por: list[str] | None = None,
    medidas: list[Medida] | None = None,
) -> pd.DataFrame:
    """Resume duraciones y retrasos: n, mediana, rango intercuartílico y percentil 90.

    Los valores negativos (fechas incoherentes) se cuentan en `n_negativos`, se
    excluyen del resumen y se avisa. Los vacíos (por ejemplo, brotes sin fecha
    de fin) se cuentan en `n_vacios`.

    Args:
        df: Datos de brotes.
        por: Columnas de agrupación (`["region"]`, `["disease_eng"]`...).
        medidas: Medidas que se calculan (por defecto, las tres: duracion,
            retraso_notificacion y retraso_confirmacion).

    Returns:
        DataFrame en formato largo: columnas de `por`, `medida`, `n`,
        `n_vacios`, `n_negativos`, `mediana`, `q1`, `q3` y `p90` (en días).
    """
    por = list(por or [])
    partes = []
    for medida in medidas or MEDIDAS:
        valores = valores_tiempo(df, medida, por)
        negativos = int((valores["dias"] < 0).sum())
        if negativos:
            warnings.warn(
                f"{negativos} valores negativos de '{medida}' se excluyen del resumen.",
                stacklevel=2,
            )
        marcas = valores.assign(vacio=valores["dias"].isna(), negativo=valores["dias"] < 0)
        conteos = agrupar(marcas, por)[["vacio", "negativo"]].sum()
        validos = agrupar(valores[valores["dias"] >= 0], por)["dias"]
        tabla = pd.DataFrame(
            {
                "n": validos.count(),
                "n_vacios": conteos["vacio"],
                "n_negativos": conteos["negativo"],
                "mediana": validos.median(),
                "q1": validos.quantile(0.25),
                "q3": validos.quantile(0.75),
                "p90": validos.quantile(0.90),
            }
        )
        tabla["n"] = tabla["n"].fillna(0).astype(int)
        tabla.insert(0, "medida", medida)
        partes.append(finalizar(tabla, por))
    return pd.concat(partes, ignore_index=True)
