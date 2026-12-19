"""Tasas de morbilidad, mortalidad y letalidad con intervalos de confianza de Wilson."""

import numpy as np
import pandas as pd
from statsmodels.stats.proportion import proportion_confint

from epitools.metricas.descriptivas import agrupar

# tasa -> (numerador, denominador)
TASAS = {
    "morbilidad": ("cases", "susceptible"),
    "mortalidad": ("dead", "susceptible"),
    "letalidad": ("dead", "cases"),
}


def tasas(df: pd.DataFrame, por: list[str] | None = None, confianza: float = 0.95) -> pd.DataFrame:
    """Calcula morbilidad, mortalidad y letalidad aparentes con su intervalo de confianza.

    - Morbilidad aparente = casos / susceptibles.
    - Mortalidad aparente = muertos / susceptibles.
    - Letalidad = muertos / casos.

    Cada tasa se calcula agregando (sumando) numerador y denominador de las
    filas válidas del grupo: recuentos en animales, denominador mayor que 0,
    numerador presente y no mayor que el denominador. Las filas excluidas se
    cuentan en `attrs["excluidas"]`.

    Advertencia: el intervalo de Wilson supone animales independientes. Los
    animales de un mismo brote no lo son, así que el intervalo real es más
    ancho. Úsalo como descriptivo, no como inferencia.

    Args:
        df: Datos de brotes (mejor consolidados con `consolidar_brote_especie`).
        por: Columnas de agrupación (`["disease_eng"]`, `["grupo_especie"]`...).
        confianza: Nivel de confianza del intervalo (0,95 por defecto).

    Returns:
        DataFrame en formato largo: columnas de `por`, `tasa`, `numerador`,
        `denominador`, `valor`, `ic_inf`, `ic_sup` y `n_filas`.

    No hace: no calcula prevalencias poblacionales (no hay censos en WAHIS).
    """
    por = list(por or [])
    animales = df[df["quantitative_unit"] == "Animal"]
    partes, excluidas = [], {}
    for nombre, (num, den) in TASAS.items():
        validas = (animales[den] > 0) & animales[num].notna() & (animales[num] <= animales[den])
        excluidas[nombre] = int((~validas).sum())
        datos = animales[validas]
        grupos = agrupar(datos, por)
        tabla = pd.DataFrame(
            {
                "numerador": grupos[num].sum(),
                "denominador": grupos[den].sum(),
                "n_filas": grupos.size(),
            }
        )
        tabla.insert(0, "tasa", nombre)
        partes.append(tabla)

    resultado = pd.concat(partes)
    resultado["valor"] = resultado["numerador"] / resultado["denominador"]
    inf, sup = proportion_confint(
        resultado["numerador"].to_numpy(),
        resultado["denominador"].to_numpy(),
        alpha=1 - confianza,
        method="wilson",
    )
    resultado["ic_inf"], resultado["ic_sup"] = np.asarray(inf), np.asarray(sup)
    columnas = ["tasa", "numerador", "denominador", "valor", "ic_inf", "ic_sup", "n_filas"]
    resultado = resultado[columnas]
    resultado = resultado.reset_index() if por else resultado.reset_index(drop=True)
    resultado.attrs["excluidas"] = excluidas
    resultado.attrs["filas_otras_unidades"] = int(len(df) - len(animales))
    return resultado
