"""Gráficos de dos campos: mapa de calor de una tabla cruzada y diagrama de dispersión."""

from typing import Literal

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LogNorm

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
from epitools.graficos.univariantes import etiqueta_con_unidad
from epitools.metricas import tabla_cruzada


def _agrupar_resto(tabla: pd.DataFrame, top: int, nombre: str) -> pd.DataFrame:
    """Deja las `top` filas con mayor total y suma las demás en una fila `nombre`."""
    orden = tabla.sum(axis=1).sort_values(ascending=False).index
    if len(orden) <= top:
        return tabla.loc[orden]
    resto = tabla.loc[orden[top:]].sum().rename(f"{nombre} ({len(orden) - top})")
    return pd.concat([tabla.loc[orden[:top]], resto.to_frame().T])


@con_estilo
def mapa_calor_cruzado(
    df: pd.DataFrame,
    filas: str,
    columnas: str,
    valor: Literal["brotes", "casos", "muertos"] = "brotes",
    top_filas: int = 15,
    top_columnas: int = 15,
    escala_log: bool = False,
    ponderar_cluster: bool = True,
    idioma: Idioma = "es",
):
    """Mapa de calor de `metricas.tabla_cruzada`: brotes, casos o muertos según dos campos.

    Cuándo usarla: para ver cómo se reparten los brotes entre dos campos, por
    ejemplo región × unidad epidemiológica o enfermedad × grupo de especie.
    Las filas y columnas fuera de las `top` con mayor total se suman en
    "otros", así que la suma de las celdas es igual al total de la tabla.

    Args:
        df: Datos de brotes.
        filas: Columna para las filas.
        columnas: Columna para las columnas.
        valor: "brotes" (ponderados por cluster), "casos" o "muertos".
        top_filas: Filas que se muestran por separado.
        top_columnas: Columnas que se muestran por separado.
        escala_log: Escala de color logarítmica (las celdas con 0 quedan en blanco).
        ponderar_cluster: Contar las filas cluster como varios brotes.
        idioma: "es" o "en".

    Returns:
        `(fig, ax)` de matplotlib.

    No hace: no separa por unidades: para casos o muertos, filtra antes una
    sola `quantitative_unit` (la métrica avisa si hay varias).
    """
    tabla = tabla_cruzada(df, filas, columnas, valor, ponderar_cluster)
    otros = traducir("otros", idioma)
    tabla = _agrupar_resto(tabla, top_filas, otros)  # filas
    tabla = _agrupar_resto(tabla.T, top_columnas, otros).T  # columnas
    valores = tabla.to_numpy(dtype=float)

    fig, ax = plt.subplots(
        figsize=(max(6, 0.55 * tabla.shape[1] + 3), max(3.5, 0.4 * tabla.shape[0] + 1.5))
    )
    norma = LogNorm(vmin=max(valores[valores > 0].min(), 1)) if escala_log else None
    imagen = ax.imshow(
        np.ma.masked_less_equal(valores, 0) if escala_log else valores, aspect="auto", norm=norma
    )
    nombres = [
        [traducir("vacio", idioma) if pd.isna(v) else str(v) for v in eje]
        for eje in (tabla.index, tabla.columns)
    ]
    ax.set_yticks(range(tabla.shape[0]), nombres[0])
    ax.set_xticks(range(tabla.shape[1]), nombres[1], rotation=45, ha="right")
    ax.set_ylabel(etiqueta(filas, idioma))
    ax.set_xlabel(etiqueta(columnas, idioma))
    ax.grid(False)
    fig.colorbar(imagen, ax=ax, label=traducir(valor, idioma))

    # Valor en cada celda si caben (texto blanco sobre celdas oscuras)
    if valores.size <= 300:
        for (i, j), v in np.ndenumerate(valores):
            claro = v > 0 and imagen.norm(v) > 0.5  # viridis: amarillo arriba, morado abajo
            ax.text(
                j,
                i,
                formato_numero(v, idioma),
                ha="center",
                va="center",
                fontsize=7,
                color="black" if claro else "white",
            )

    ax.set_title(
        f"{traducir(valor, idioma)}: {etiqueta(filas, idioma)} × {etiqueta(columnas, idioma)}"
    )
    registrar(
        fig,
        "mapa_calor_cruzado",
        {
            "filas": filas,
            "columnas": columnas,
            "valor": valor,
            "top_filas": top_filas,
            "top_columnas": top_columnas,
            "escala_log": escala_log,
            "ponderar_cluster": ponderar_cluster,
            "idioma": idioma,
        },
        df,
    )
    return fig, ax


@con_estilo
def dispersion(
    df: pd.DataFrame,
    x: str,
    y: str,
    color_por: str | None = None,
    escala_log: bool = True,
    diagonal: bool = False,
    top_colores: int = 6,
    idioma: Idioma = "es",
):
    """Diagrama de dispersión entre dos campos numéricos (por ejemplo, susceptibles y casos).

    Cuándo usarla: para ver la relación entre dos recuentos y detectar filas
    incoherentes. Cada punto es una fila. Con `diagonal=True` se dibuja la
    recta y = x: con x = susceptibles e y = casos, los puntos por encima tienen
    más casos que susceptibles (ver `flag_casos_mayor_susceptibles`).

    Args:
        df: Datos de brotes.
        x: Columna numérica del eje X.
        y: Columna numérica del eje Y.
        color_por: Columna categórica para colorear (las `top_colores`
            categorías con más filas; el resto en gris).
        escala_log: Ejes logarítmicos. Las filas con algún valor ≤ 0 se
            excluyen porque no caben en el eje; el título indica cuántas.
        diagonal: Dibujar la recta y = x.
        top_colores: Categorías con color propio.
        idioma: "es" o "en".

    Returns:
        `(fig, ax)` de matplotlib.

    No hace: no ajusta modelos ni calcula correlaciones.
    """
    datos = df.dropna(subset=[x, y])
    excluidos = 0
    if escala_log:
        positivos = (datos[x] > 0) & (datos[y] > 0)
        excluidos = int((~positivos).sum())
        datos = datos[positivos]

    fig, ax = plt.subplots(figsize=(7, 6))
    puntos = {"s": 10, "linewidths": 0}
    if color_por is None:
        ax.scatter(datos[x], datos[y], color=OKABE_ITO[0], alpha=0.5, **puntos)
    else:
        principales = datos[color_por].value_counts().index[:top_colores]
        for color, categoria in zip(OKABE_ITO, principales, strict=False):
            grupo = datos[datos[color_por] == categoria]
            ax.scatter(grupo[x], grupo[y], color=color, alpha=0.6, label=str(categoria), **puntos)
        resto = datos[~datos[color_por].isin(principales)]
        if len(resto):
            ax.scatter(
                resto[x], resto[y], color=GRIS, alpha=0.4, label=traducir("otros", idioma), **puntos
            )
        ax.legend(title=etiqueta(color_por, idioma), markerscale=2, fontsize=8)
    if escala_log:
        ax.set_xscale("log")
        ax.set_yscale("log")
    if diagonal:
        ax.axline((1, 1), (10, 10), color=GRIS, linestyle="--", linewidth=1)

    ax.set_xlabel(etiqueta_con_unidad(df, x, idioma))
    ax.set_ylabel(etiqueta_con_unidad(df, y, idioma))
    titulo = (
        f"{etiqueta(y, idioma)} vs {etiqueta(x, idioma)} (n = {formato_numero(len(datos), idioma)})"
    )
    if excluidos:
        titulo += f"\n{formato_numero(excluidos, idioma)} {traducir('no_mostrados', idioma)}"
    ax.set_title(titulo)
    registrar(
        fig,
        "dispersion",
        {
            "x": x,
            "y": y,
            "color_por": color_por,
            "escala_log": escala_log,
            "diagonal": diagonal,
            "top_colores": top_colores,
            "idioma": idioma,
        },
        df,
    )
    return fig, ax
