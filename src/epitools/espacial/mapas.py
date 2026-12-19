"""Mapa estático de brotes con matplotlib (estilo común y cita de WOAH al guardar)."""

import textwrap

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from epitools.espacial.comun import crs_metrico, puntos_brote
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
from epitools.io.wahis import a_geodataframe
from epitools.metricas.descriptivas import contar_brotes, peso_brotes


def _barra_escala(ax) -> None:
    """Barra de escala de 1, 2 o 5 × 10^n km en la esquina inferior izquierda (ejes en metros)."""
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    objetivo = (x1 - x0) / 1000 / 5  # alrededor de un quinto del ancho del mapa
    potencia = 10 ** np.floor(np.log10(objetivo))
    largo_km = max(m for m in (1, 2, 5) if m * potencia <= objetivo) * potencia
    x, y = x0 + 0.05 * (x1 - x0), y0 + 0.05 * (y1 - y0)
    ax.plot([x, x + largo_km * 1000], [y, y], color="black", linewidth=3, solid_capstyle="butt")
    ax.text(
        x + largo_km * 500,
        y + 0.015 * (y1 - y0),
        f"{largo_km:g} km",
        ha="center",
        va="bottom",
        fontsize=8,
    )


@con_estilo
def mapa_brotes(
    df: pd.DataFrame,
    color_por: str | None = None,
    limites: gpd.GeoDataFrame | None = None,
    ponderar_cluster: bool = True,
    excluir_aproximadas: bool = True,
    top_colores: int = 6,
    crs: str | None = None,
    idioma: Idioma = "es",
):
    """Mapa estático de brotes (un punto por brote) con leyenda y barra de escala.

    Cuándo usarla: para figuras de artículos o informes. Guarda el mapa con
    `guardar_figura`, que añade la cita obligatoria de WOAH al pie.

    - Se dibuja en un CRS métrico (`crs_metrico`) para que la barra de escala
      sea correcta. En mapas continentales o mundiales (Mollweide) la escala
      varía con la latitud y no se dibuja barra.
    - Con `ponderar_cluster`, el área de cada punto es proporcional a los
      brotes que representa.
    - Con `limites`, dibuja esos polígonos de fondo; el encuadre se ajusta a los brotes.

    Args:
        df: Datos de brotes.
        color_por: Columna categórica para colorear (las `top_colores`
            categorías con más brotes; el resto en gris).
        limites: Polígonos de fondo (países, regiones...), con CRS.
        ponderar_cluster: Tamaño del punto según `n_outbreaks_cluster`.
        excluir_aproximadas: No dibujar los brotes con `location_approx`; el
            título indica cuántos son.
        top_colores: Categorías con color propio.
        crs: CRS del mapa. Por defecto, el de `crs_metrico`.
        idioma: "es" o "en".

    Returns:
        `(fig, ax)` de matplotlib.

    No hace: no descarga mapas de fondo (funciona sin conexión) ni dibuja
    densidades (usa `densidad_nucleo`).
    """
    todos = puntos_brote(df, excluir_aproximadas=False)
    puntos = puntos_brote(df, excluir_aproximadas)
    crs = crs or crs_metrico(puntos)
    geo = a_geodataframe(puntos, crs)
    x, y = geo.geometry.x.to_numpy(), geo.geometry.y.to_numpy()
    tamanos = 6 * np.sqrt(peso_brotes(puntos, ponderar_cluster).to_numpy(dtype=float))

    # Alto de la figura según la forma de la zona (mapas anchos, figuras bajas)
    proporcion = (np.ptp(y) or 1.0) / (np.ptp(x) or 1.0)
    fig, ax = plt.subplots(figsize=(8, min(max(8 * proporcion + 2, 4), 10)))
    if limites is not None:
        limites.to_crs(crs).plot(ax=ax, color="#EEEEEE", edgecolor="white", linewidth=0.6)
    estilo = {"alpha": 0.7, "edgecolor": "white", "linewidth": 0.3}
    if color_por is None:
        ax.scatter(x, y, s=tamanos, color=OKABE_ITO[0], **estilo)
    else:
        principales = contar_brotes(puntos, [color_por]).sort_values(ascending=False).index
        principales = list(principales[:top_colores])
        for color, categoria in zip(OKABE_ITO, principales, strict=False):
            elegidos = (puntos[color_por] == categoria).to_numpy()
            ax.scatter(
                x[elegidos],
                y[elegidos],
                s=tamanos[elegidos],
                color=color,
                label=textwrap.fill(str(categoria), 45),
                **estilo,
            )
        resto = (~puntos[color_por].isin(principales)).to_numpy()
        if resto.any():
            ax.scatter(
                x[resto],
                y[resto],
                s=tamanos[resto],
                color=GRIS,
                label=traducir("otros", idioma),
                **estilo,
            )
        # Leyenda bajo el mapa, con marcas del mismo tamaño
        leyenda = ax.legend(
            title=etiqueta(color_por, idioma),
            fontsize=8,
            ncol=2,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.02),
        )
        for marca in leyenda.legend_handles:
            marca.set_sizes([30])

    # Encuadre: los brotes con un 5 % de margen
    margen_x, margen_y = 0.05 * (np.ptp(x) or 1e4), 0.05 * (np.ptp(y) or 1e4)
    ax.set_xlim(x.min() - margen_x, x.max() + margen_x)
    ax.set_ylim(y.min() - margen_y, y.max() + margen_y)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.grid(False)
    for borde in ax.spines.values():  # marco fino alrededor del mapa
        borde.set_visible(True)
        borde.set_linewidth(0.5)
    if crs != "ESRI:54009":
        _barra_escala(ax)

    total = formato_numero(peso_brotes(puntos, ponderar_cluster).sum(), idioma)
    titulo = f"{traducir('brotes', idioma)}: {total}"
    if len(todos) > len(puntos):
        no_mostrados = formato_numero(len(todos) - len(puntos), idioma)
        titulo += f"\n({no_mostrados} {traducir('aproximadas', idioma)})"
    ax.set_title(titulo)
    registrar(
        fig,
        "mapa_brotes",
        {
            "color_por": color_por,
            "ponderar_cluster": ponderar_cluster,
            "excluir_aproximadas": excluir_aproximadas,
            "top_colores": top_colores,
            "crs": crs,
            "idioma": idioma,
        },
        df,
        modulo="epitools.espacial",
    )
    return fig, ax
