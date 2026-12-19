"""Gráficos de un campo: frecuencias de categorías, distribución numérica y completitud.

Los valores dibujados salen de las métricas de la tarea 4 (`contar_brotes`,
`completitud`), así que tabla y figura no pueden discrepar.
"""

import textwrap

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from epitools.graficos.estilo import (
    GRIS,
    OKABE_ITO,
    Idioma,
    con_estilo,
    etiqueta,
    formato_numero,
    registrar,
    traducir,
)
from epitools.io.wahis import RECUENTOS
from epitools.metricas import completitud, contar_brotes


def frecuencias_categoria(
    df: pd.DataFrame,
    campo: str,
    top: int = 15,
    ponderar_cluster: bool = True,
    idioma: Idioma = "es",
) -> pd.Series:
    """Brotes por categoría de mayor a menor, con el resto agrupado en "otros (N)".

    Args:
        df: Datos de brotes.
        campo: Columna categórica (enfermedad, país, especie...).
        top: Número de categorías que se muestran por separado.
        ponderar_cluster: Contar las filas cluster como varios brotes.
        idioma: "es" o "en" para las etiquetas "otros" y "(vacío)".

    Returns:
        Serie `brotes` indexada por categoría (texto). Si hay más de `top`
        categorías, la última fila es "otros (N)" con la suma de las N restantes.
    """
    conteo = contar_brotes(df, [campo], ponderar_cluster).sort_values(ascending=False)
    conteo.index = [traducir("vacio", idioma) if pd.isna(v) else str(v) for v in conteo.index]
    if len(conteo) > top:
        otros = f"{traducir('otros', idioma)} ({len(conteo) - top})"
        conteo = pd.concat([conteo.iloc[:top], pd.Series({otros: conteo.iloc[top:].sum()})])
    return conteo.rename("brotes")


@con_estilo
def barras_categoria(
    df: pd.DataFrame,
    campo: str,
    top: int = 15,
    ponderar_cluster: bool = True,
    escala_log: bool = False,
    idioma: Idioma = "es",
):
    """Barras horizontales con el número de brotes de cada categoría de un campo.

    Cuándo usarla: para ver qué enfermedades, países, especies o unidades
    epidemiológicas concentran los brotes. Los valores son los de
    `metricas.contar_brotes`: cada brote cuenta una vez por categoría y los
    clusters cuentan como `n_outbreaks_cluster` brotes. Un brote con varias
    especies cuenta en cada una, así que las barras de `species` suman más que
    el total de brotes.

    Args:
        df: Datos de brotes.
        campo: Columna categórica.
        top: Categorías que se muestran; el resto se agrupa en una barra gris "otros".
        ponderar_cluster: Contar las filas cluster como varios brotes.
        escala_log: Eje de brotes logarítmico (útil si una categoría domina).
        idioma: "es" o "en".

    Returns:
        `(fig, ax)` de matplotlib.

    No hace: no filtra los datos ni muestra la figura (usa `guardar_figura`).
    """
    conteo = frecuencias_categoria(df, campo, top, ponderar_cluster, idioma)
    hay_otros = len(conteo) > top

    fig, ax = plt.subplots(figsize=(8, max(3, 0.42 * len(conteo) + 1.2)))
    posiciones = np.arange(len(conteo))[::-1]  # la primera categoría arriba
    colores = [OKABE_ITO[0]] * len(conteo)
    if hay_otros:
        colores[-1] = GRIS
    barras = ax.barh(posiciones, conteo.to_numpy(), color=colores)
    # Los nombres largos (muchas enfermedades) se parten en líneas de 40 caracteres
    ax.set_yticks(posiciones, [textwrap.fill(c, 40) for c in conteo.index], fontsize=8)
    ax.bar_label(barras, [formato_numero(v, idioma) for v in conteo], padding=3, fontsize=8)
    ax.grid(axis="y", visible=False)
    if escala_log:
        ax.set_xscale("log")
    ax.set_xlabel(traducir("brotes", idioma))
    ax.set_title(f"{traducir('brotes_por', idioma)} {etiqueta(campo, idioma)}")
    registrar(
        fig,
        "barras_categoria",
        {
            "campo": campo,
            "top": top,
            "ponderar_cluster": ponderar_cluster,
            "escala_log": escala_log,
            "idioma": idioma,
        },
        df,
    )
    return fig, ax


def etiqueta_con_unidad(df: pd.DataFrame, campo: str, idioma: Idioma = "es") -> str:
    """Nombre del campo con su unidad: "casos (Animal)", o "unidades mezcladas" si hay varias."""
    nombre = etiqueta(campo, idioma)
    if campo not in RECUENTOS or "quantitative_unit" not in df:
        return nombre
    unidades = df.loc[df[campo].notna(), "quantitative_unit"].dropna().unique()
    unidad = unidades[0] if len(unidades) == 1 else traducir("unidades_mezcladas", idioma)
    return f"{nombre} ({unidad})"


@con_estilo
def histograma(
    df: pd.DataFrame,
    campo: str,
    bins: int | str = "auto",
    escala_log: bool = False,
    idioma: Idioma = "es",
):
    """Histograma de un campo numérico (casos, susceptibles, días de retraso...).

    Cuándo usarla: para ver la forma de la distribución y detectar valores
    extremos. Describe las filas tal como están: con datos sin consolidar, un
    brote con varios informes aparece varias veces. Para retrasos o
    duraciones, pasa la salida de `metricas.valores_tiempo` con `campo="dias"`.

    Con `escala_log=True` los intervalos son logarítmicos y los valores ≤ 0
    se excluyen porque no caben en un eje logarítmico; el gráfico indica cuántos.

    Args:
        df: Datos (cualquier DataFrame con el campo).
        campo: Columna numérica.
        bins: Número de intervalos o regla de numpy ("auto", "fd"...). Con
            escala logarítmica y una regla de texto se usan 30 intervalos.
        escala_log: Intervalos y eje X logarítmicos (recomendado para recuentos).
        idioma: "es" o "en".

    Returns:
        `(fig, ax)` de matplotlib.

    No hace: no separa por unidades: si `quantitative_unit` mezcla animales,
    colmenas o kg, la etiqueta del eje lo indica; filtra antes una sola unidad.
    """
    valores = df[campo].dropna().astype(float)
    n_total = len(valores)
    excluidos = 0
    intervalos = bins
    if escala_log:
        excluidos = int((valores <= 0).sum())
        valores = valores[valores > 0]
        n_intervalos = bins if isinstance(bins, int) else 30
        # geomspace conserva exactos el mínimo y el máximo (logspace puede perder el máximo)
        intervalos = np.geomspace(valores.min(), valores.max(), n_intervalos + 1)

    fig, ax = plt.subplots()
    ax.hist(valores, bins=intervalos, color=OKABE_ITO[0], edgecolor="white", linewidth=0.5)
    if escala_log:
        ax.set_xscale("log")

    # Cuadro con n, mediana y valores no mostrados
    lineas = [
        f"n = {formato_numero(n_total, idioma)}",
        f"{traducir('mediana', idioma)} = {df[campo].median():.4g}",
    ]
    if excluidos:
        lineas.append(f"{formato_numero(excluidos, idioma)} {traducir('no_mostrados', idioma)}")
    ax.text(
        0.98,
        0.97,
        "\n".join(lineas),
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=8,
        bbox={"facecolor": "white", "edgecolor": GRIS, "alpha": 0.8},
    )
    ax.set_xlabel(etiqueta_con_unidad(df, campo, idioma))
    ax.set_ylabel(traducir("filas", idioma))
    ax.set_title(f"{traducir('distribucion', idioma)} {etiqueta(campo, idioma)}")
    registrar(
        fig,
        "histograma",
        {"campo": campo, "bins": bins, "escala_log": escala_log, "idioma": idioma},
        df,
    )
    return fig, ax


@con_estilo
def completitud_campos(
    df: pd.DataFrame,
    por: str | None = None,
    solo_con_vacios: bool = True,
    idioma: Idioma = "es",
):
    """Porcentaje de valores vacíos por columna (barras) o por columna y grupo (mapa de calor).

    Cuándo usarla: al empezar un análisis, para saber qué campos se pueden
    usar y si la calidad cambia entre países, regiones o enfermedades. Los
    valores son los de `metricas.completitud`.

    Args:
        df: Datos de brotes.
        por: Columna de agrupación. Sin ella, barras con el % vacío de cada
            columna; con ella, mapa de calor columna × grupo.
        solo_con_vacios: Mostrar solo las columnas con algún vacío. El título
            indica cuántas columnas completas se han omitido.
        idioma: "es" o "en".

    Returns:
        `(fig, ax)` de matplotlib.

    No hace: no distingue vacíos legítimos (por ejemplo, brotes aún abiertos
    sin fecha de fin) de errores de notificación.
    """
    if por is None:
        tabla = completitud(df).set_index("columna")["pct_vacio"]
        visibles = tabla[tabla > 0] if solo_con_vacios else tabla
        fig, ax = plt.subplots(figsize=(8, max(3, 0.25 * len(visibles) + 1.2)))
        posiciones = np.arange(len(visibles))[::-1]
        barras = ax.barh(posiciones, visibles.to_numpy(), color=OKABE_ITO[0])
        ax.set_yticks(posiciones, visibles.index)
        ax.bar_label(barras, fmt="%.1f", padding=2, fontsize=7)
        ax.set_xlim(0, 105)
        ax.set_xlabel(traducir("pct_vacio", idioma))
        ax.grid(axis="y", visible=False)
    else:
        tabla = completitud(df, por).set_index("columna")
        visibles = tabla[(tabla > 0).any(axis=1)] if solo_con_vacios else tabla
        fig, ax = plt.subplots(
            figsize=(max(6, 0.45 * visibles.shape[1] + 3), max(3, 0.25 * len(visibles) + 1.5))
        )
        imagen = ax.imshow(visibles.to_numpy(), aspect="auto", vmin=0, vmax=100)
        etiquetas_grupo = [traducir("vacio", idioma) if pd.isna(g) else str(g) for g in visibles]
        ax.set_xticks(range(visibles.shape[1]), etiquetas_grupo, rotation=45, ha="right")
        ax.set_yticks(range(len(visibles)), visibles.index)
        ax.set_xlabel(etiqueta(por, idioma))
        ax.grid(False)
        fig.colorbar(imagen, ax=ax, label=traducir("pct_vacio", idioma))

    omitidas = len(tabla) - len(visibles)
    titulo = traducir("completitud", idioma)
    if omitidas:
        titulo += f"\n({omitidas} {traducir('columnas_completas', idioma)})"
    ax.set_title(titulo)
    registrar(
        fig,
        "completitud_campos",
        {"por": por, "solo_con_vacios": solo_con_vacios, "idioma": idioma},
        df,
    )
    return fig, ax
