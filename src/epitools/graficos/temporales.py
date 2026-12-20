"""Gráficos temporales: series de brotes, estacionalidad y retrasos.

Los valores dibujados salen de `metricas.serie_temporal`,
`metricas.estacionalidad` y `metricas.valores_tiempo`.
"""

import math

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from epitools import metricas
from epitools.filtros.basicos import CampoFecha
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
from epitools.metricas.tiempos import Medida

# Nombre del periodo según los días entre periodos consecutivos
_PERIODOS = {
    7: {"es": "semana", "en": "week"},
    30: {"es": "mes", "en": "month"},
    365: {"es": "año", "en": "year"},
}


def _eje_fechas(ax) -> None:
    """Etiquetas de fecha compactas (2024, 03, 06...) que no dependen del idioma del sistema."""
    localizador = mdates.AutoDateLocator()
    ax.xaxis.set_major_locator(localizador)
    ax.xaxis.set_major_formatter(
        mdates.ConciseDateFormatter(
            localizador,
            formats=["%Y", "%m", "%d", "%H:%M", "%H:%M", "%S.%f"],
            zero_formats=["", "%Y", "%m", "%m-%d", "%H:%M", "%H:%M"],
            offset_formats=["", "%Y", "%Y-%m", "%Y-%m-%d", "%Y-%m-%d", "%Y-%m-%d %H:%M"],
        )
    )


def _nombre_periodo(periodos: pd.Series, idioma: Idioma) -> str:
    """ "semana", "mes" o "año" según la separación entre periodos (para la etiqueta del eje)."""
    dias = periodos.drop_duplicates().sort_values().diff().dt.days.median()
    if pd.isna(dias):
        return "periodo" if idioma == "es" else "period"
    cercano = min(_PERIODOS, key=lambda d: abs(d - dias))
    return _PERIODOS[cercano][idioma]


def _tabla_grupos(
    serie: pd.DataFrame, por: str, max_grupos: int, idioma: Idioma
) -> tuple[pd.DataFrame, str | None]:
    """Tabla periodo × grupo ordenada por total; con más de `max_grupos`, el resto va a "otros".

    Returns:
        La tabla y el nombre de la columna "otros" (None si no hace falta).
    """
    tabla = serie.groupby(["periodo", por], dropna=False)["brotes"].sum().unstack(por, fill_value=0)
    tabla = tabla[tabla.sum().sort_values(ascending=False).index]
    tabla.columns = [traducir("vacio", idioma) if pd.isna(g) else str(g) for g in tabla.columns]
    if tabla.shape[1] <= max_grupos:
        return tabla, None
    resto = tabla.iloc[:, max_grupos - 1 :]
    otros = f"{traducir('otros', idioma)} ({resto.shape[1]})"
    tabla = tabla.iloc[:, : max_grupos - 1].assign(**{otros: resto.sum(axis=1)})
    return tabla, otros


@con_estilo
def serie_temporal(
    serie: pd.DataFrame,
    por: str | None = None,
    escala_log: bool = False,
    max_lineas: int = 5,
    max_paneles: int = 12,
    idioma: Idioma = "es",
):
    """Dibuja la serie de brotes que devuelve `metricas.serie_temporal`.

    Cuándo usarla: para ver la evolución de los brotes y comparar grupos.

    - Sin `por`: una línea con el total de cada periodo.
    - Con `por` y hasta `max_lineas` grupos: una línea por grupo.
    - Con más grupos: paneles pequeños, uno por grupo y con el mismo eje Y,
      que se leen mejor que muchas líneas superpuestas. Si hay más de
      `max_paneles` grupos, el último panel suma el resto ("otros").

    La suma de los valores dibujados es siempre igual a la suma de `brotes`.

    Args:
        serie: Salida de `metricas.serie_temporal` (columnas `periodo`,
            `brotes` y las de agrupación).
        por: Columna de agrupación de `serie` que se dibuja por separado.
        escala_log: Eje Y logarítmico simétrico (admite los periodos con 0 brotes).
        max_lineas: Máximo de líneas en un mismo panel.
        max_paneles: Máximo de paneles pequeños.
        idioma: "es" o "en".

    Returns:
        `(fig, ax)`; con paneles, `ax` es una matriz de ejes de numpy.

    No hace: no calcula la serie (usa `metricas.serie_temporal`) ni suaviza
    ni ajusta tendencias.
    """
    otros = None
    if por is None:
        tabla = serie.groupby("periodo")["brotes"].sum().to_frame(traducir("total", idioma))
    else:
        tabla, otros = _tabla_grupos(serie, por, max_paneles, idioma)
    etiqueta_y = f"{traducir('brotes', idioma)} / {_nombre_periodo(serie['periodo'], idioma)}"

    if tabla.shape[1] <= max_lineas:
        fig, ax = plt.subplots(figsize=(9, 4))
        for color, grupo in zip(OKABE_ITO, tabla.columns, strict=False):
            ax.plot(tabla.index, tabla[grupo], color=color, linewidth=1.4, label=grupo)
        if por:
            ax.legend(title=etiqueta(por, idioma))
        ax.set_ylabel(etiqueta_y)
        ejes = [ax]
    else:
        n_columnas = 3
        n_filas = math.ceil(tabla.shape[1] / n_columnas)
        fig, ax = plt.subplots(
            n_filas,
            n_columnas,
            figsize=(10, 1.9 * n_filas + 1),
            sharex=True,
            sharey=True,
            squeeze=False,
        )
        for eje, grupo in zip(ax.flat, tabla.columns, strict=False):
            color = GRIS if grupo == otros else OKABE_ITO[0]
            eje.plot(tabla.index, tabla[grupo], color=color, linewidth=1)
            eje.set_title(grupo, fontsize=9, fontweight="normal")
        for eje in ax.flat[tabla.shape[1] :]:
            eje.set_visible(False)
        fig.supylabel(etiqueta_y)
        ejes = ax.flat[: tabla.shape[1]]

    for eje in ejes:
        _eje_fechas(eje)
        if escala_log:
            eje.set_yscale("symlog", linthresh=1)
    fig.suptitle(traducir("serie", idioma), fontweight="bold")
    registrar(
        fig,
        "serie_temporal",
        {
            "por": por,
            "escala_log": escala_log,
            "max_lineas": max_lineas,
            "max_paneles": max_paneles,
            "idioma": idioma,
        },
        serie,
    )
    return fig, ax


@con_estilo
def estacionalidad(
    df: pd.DataFrame,
    por: str | None = None,
    top: int = 5,
    ponderar_cluster: bool = True,
    campo_fecha: CampoFecha = "outbreak_start_date",
    idioma: Idioma = "es",
):
    """Mapa de calor año × mes de brotes o, con `por`, perfil mensual de cada grupo.

    Cuándo usarla: para ver si los brotes se concentran en ciertos meses y si
    el patrón cambia entre años o entre grupos (regiones, enfermedades...).

    - Sin `por`: una celda por año y mes con el número de brotes. Las celdas
      fuera del periodo con datos quedan en blanco (no son ceros).
    - Con `por`: una línea por grupo (los `top` con más brotes) con el % de sus
      brotes que empezó en cada mes, para comparar grupos de distinto tamaño.

    Args:
        df: Datos de brotes.
        por: Columna de agrupación.
        top: Número de grupos que se comparan.
        ponderar_cluster: Contar las filas cluster como varios brotes.
        campo_fecha: Fecha que se usa (inicio del brote por defecto).
        idioma: "es" o "en".

    Returns:
        `(fig, ax)` de matplotlib.

    No hace: no contrasta la estacionalidad estadísticamente ni corrige por el
    número de años con datos de cada mes.
    """
    if por is None:
        datos = metricas.estacionalidad(df, None, ponderar_cluster, campo_fecha)
        tabla = datos.pivot(index="anio", columns="mes", values="brotes")
        tabla = tabla.reindex(columns=range(1, 13))
        fig, ax = plt.subplots(figsize=(8, max(3, 0.28 * len(tabla) + 1.5)))
        imagen = ax.imshow(tabla.to_numpy(dtype=float), aspect="auto")
        ax.set_xticks(range(12), traducir("meses", idioma))
        ax.set_yticks(range(len(tabla)), tabla.index)
        ax.set_xlabel(traducir("mes", idioma))
        ax.set_ylabel(traducir("anio", idioma))
        ax.grid(False)
        fig.colorbar(imagen, ax=ax, label=traducir("brotes", idioma))
        ax.set_title(traducir("estacionalidad", idioma))
    else:
        datos = metricas.estacionalidad(df, [por], ponderar_cluster, campo_fecha)
        perfil = (
            datos.groupby(["mes", por], dropna=False)["brotes"].sum().unstack(por, fill_value=0)
        )
        perfil = perfil[perfil.sum().sort_values(ascending=False).index[:top]]
        porcentaje = perfil / perfil.sum() * 100
        fig, ax = plt.subplots(figsize=(8, 4.5))
        for color, grupo in zip(OKABE_ITO, porcentaje.columns, strict=False):
            n = formato_numero(perfil[grupo].sum(), idioma)
            ax.plot(
                porcentaje.index,
                porcentaje[grupo],
                marker="o",
                markersize=3,
                color=color,
                label=f"{grupo} (n={n})",
            )
        ax.set_xticks(range(1, 13), traducir("meses", idioma))
        ax.set_xlabel(traducir("mes", idioma))
        ax.set_ylabel(traducir("pct_mes", idioma))
        ax.legend(title=etiqueta(por, idioma), fontsize=8)
        ax.set_title(traducir("perfil_mensual", idioma))
    registrar(
        fig,
        "estacionalidad",
        {
            "por": por,
            "top": top,
            "ponderar_cluster": ponderar_cluster,
            "campo_fecha": campo_fecha,
            "idioma": idioma,
        },
        df,
    )
    return fig, ax


@con_estilo
def retrasos(
    df: pd.DataFrame,
    por: str | None = None,
    medida: Medida = "retraso_notificacion",
    top: int = 15,
    escala_log: bool = False,
    idioma: Idioma = "es",
):
    """Diagramas de caja de un retraso (o de la duración del brote) por grupo, con su `n`.

    Cuándo usarla: para comparar la rapidez de notificación (o la duración de
    los brotes) entre regiones, países o enfermedades.

    Usa `metricas.valores_tiempo`: un valor por brote (por evento en
    `retraso_confirmacion`). Excluye vacíos y negativos igual que
    `metricas.tiempos`, así que el `n` de cada caja coincide con el de esa tabla.
    Se muestran los `top` grupos con más valores, de mayor mediana (arriba) a menor.

    Args:
        df: Datos de brotes.
        por: Columna de agrupación. Sin ella, una sola caja con todos los valores.
        medida: "retraso_notificacion", "duracion" o "retraso_confirmacion".
        top: Número máximo de grupos.
        escala_log: Eje logarítmico simétrico (admite retrasos de 0 días).
        idioma: "es" o "en".

    Returns:
        `(fig, ax)` de matplotlib.

    No hace: no pondera por `n_outbreaks_cluster`: un cluster aporta un solo
    valor de retraso.
    """
    valores = metricas.valores_tiempo(df, medida, [por] if por else None)
    valores = valores[valores["dias"] >= 0]  # fuera vacíos y negativos, como en `tiempos`
    if por is None:
        cajas = {traducir("total", idioma): valores["dias"].to_numpy()}
    else:
        principales = valores[por].value_counts().index[:top]
        cajas = {str(g): valores.loc[valores[por] == g, "dias"].to_numpy() for g in principales}
        cajas = dict(sorted(cajas.items(), key=lambda par: np.median(par[1])))

    fig, ax = plt.subplots(figsize=(8, max(3, 0.45 * len(cajas) + 1.2)))
    ax.boxplot(
        list(cajas.values()),
        orientation="horizontal",
        tick_labels=[f"{g} (n={formato_numero(len(d), idioma)})" for g, d in cajas.items()],
        widths=0.6,
        medianprops={"color": OKABE_ITO[3], "linewidth": 1.5},
        flierprops={"marker": ".", "markersize": 3, "alpha": 0.4, "markeredgecolor": GRIS},
    )
    if escala_log:
        ax.set_xscale("symlog", linthresh=1)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel(f"{etiqueta(medida, idioma)} ({traducir('dias', idioma)})")
    titulo = etiqueta(medida, idioma).capitalize()
    if por:
        titulo += f" {traducir('por', idioma)} {etiqueta(por, idioma)}"
    ax.set_title(titulo)
    registrar(
        fig,
        "retrasos",
        {"por": por, "medida": medida, "top": top, "escala_log": escala_log, "idioma": idioma},
        df,
    )
    return fig, ax
