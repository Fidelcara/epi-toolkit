"""Estilo común de los gráficos, textos en español o inglés y guardado de figuras.

Todas las figuras usan la paleta Okabe-Ito, distinguible por personas con
daltonismo (Okabe e Ito 2008; Wong 2011, Nature Methods 8:441), y el mapa de
color viridis (perceptualmente uniforme) en los mapas de calor.

Cada función de gráfico devuelve `(fig, ax)` y anota en la figura qué función,
parámetros y datos la crearon. `guardar_figura` copia esa información en un
`.json` junto a la imagen y añade al pie la cita obligatoria de WOAH.
"""

import functools
import json
import os
import re
import textwrap
from pathlib import Path
from typing import Literal

import matplotlib.pyplot as plt
import pandas as pd
from cycler import cycler

import epitools

Idioma = Literal["es", "en"]

# Paleta Okabe-Ito, en el orden en que se asignan los colores
OKABE_ITO = [
    "#0072B2",  # azul
    "#E69F00",  # naranja
    "#009E73",  # verde azulado
    "#D55E00",  # bermellón
    "#CC79A7",  # púrpura rojizo
    "#56B4E9",  # azul cielo
    "#F0E442",  # amarillo
    "#000000",  # negro
]
GRIS = "#999999"  # "otros" y elementos secundarios

# Parámetros de matplotlib que definen el estilo de epitools
ESTILO = {
    "figure.figsize": (8, 5),
    "figure.constrained_layout.use": True,  # etiquetas largas dentro del lienzo, sin solaparse
    "font.size": 10,
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.labelsize": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.3,
    "grid.linewidth": 0.6,
    "axes.prop_cycle": cycler(color=OKABE_ITO),
    "image.cmap": "viridis",
    "legend.frameon": False,
}

# Cita que exige WOAH en cualquier salida publicada (texto literal, en inglés)
CITA_WOAH = (
    "World Organisation for Animal Health (WOAH) ({anio}) – WAHIS periodical extraction of "
    "early warning outbreak data. Retrieved on {fecha}. Data extracted by {autor}. WOAH bears "
    "no responsibility for the integrity or accuracy of the data contained herein, not limited "
    "to: any deletion, manipulation, or reformatting of data that may have occurred beyond its "
    "control."
)

# Textos fijos de los gráficos en cada idioma
TEXTOS = {
    "brotes": {"es": "Número de brotes", "en": "Number of outbreaks"},
    "casos": {"es": "Número de casos", "en": "Number of cases"},
    "muertos": {"es": "Número de muertos", "en": "Number of deaths"},
    "filas": {"es": "Número de filas", "en": "Number of rows"},
    "brotes_por": {"es": "Brotes por", "en": "Outbreaks by"},
    "por": {"es": "por", "en": "by"},
    "distribucion": {"es": "Distribución de", "en": "Distribution of"},
    "otros": {"es": "otros", "en": "others"},
    "vacio": {"es": "(vacío)", "en": "(missing)"},
    "total": {"es": "total", "en": "total"},
    "pct_vacio": {"es": "% de valores vacíos", "en": "% missing values"},
    "completitud": {"es": "Valores vacíos por columna", "en": "Missing values by column"},
    "columnas_completas": {
        "es": "columnas sin vacíos no se muestran",
        "en": "columns without missing values not shown",
    },
    "dias": {"es": "días", "en": "days"},
    "anio": {"es": "Año", "en": "Year"},
    "mes": {"es": "Mes", "en": "Month"},
    "pct_mes": {"es": "% de los brotes del grupo", "en": "% of the group's outbreaks"},
    "serie": {"es": "Brotes por periodo", "en": "Outbreaks per period"},
    "estacionalidad": {"es": "Brotes por año y mes", "en": "Outbreaks by year and month"},
    "perfil_mensual": {"es": "Perfil mensual de brotes", "en": "Monthly outbreak profile"},
    "mediana": {"es": "mediana", "en": "median"},
    "no_mostrados": {"es": "valores ≤ 0 no mostrados", "en": "values ≤ 0 not shown"},
    "unidades_mezcladas": {"es": "unidades mezcladas", "en": "mixed units"},
    "aproximadas": {
        "es": "brotes con localización aproximada no mostrados",
        "en": "outbreaks with approximate location not shown",
    },
    "meses": {
        "es": ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"],
        "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    },
}

# Nombre legible de las columnas más usadas (las demás se muestran tal cual)
ETIQUETAS = {
    "disease_eng": {"es": "enfermedad", "en": "disease"},
    "country": {"es": "país", "en": "country"},
    "iso_code": {"es": "país (ISO)", "en": "country (ISO)"},
    "region": {"es": "región", "en": "region"},
    "level1_name": {"es": "división administrativa", "en": "administrative division"},
    "species": {"es": "especie", "en": "species"},
    "grupo_especie": {"es": "grupo de especie", "en": "species group"},
    "epi_unit": {"es": "unidad epidemiológica", "en": "epidemiological unit"},
    "motivo_normalizado": {"es": "motivo de notificación", "en": "reason for notification"},
    "sero_sub_genotype_eng": {"es": "serotipo", "en": "serotype"},
    "is_wild": {"es": "silvestre", "en": "wild"},
    "wild_type": {"es": "tipo de silvestre", "en": "wild type"},
    "quantitative_unit": {"es": "unidad de recuento", "en": "count unit"},
    "susceptible": {"es": "susceptibles", "en": "susceptible"},
    "cases": {"es": "casos", "en": "cases"},
    "dead": {"es": "muertos", "en": "deaths"},
    "killed_disposed": {"es": "sacrificados", "en": "killed and disposed"},
    "slaughtered": {"es": "sacrificados para consumo", "en": "slaughtered"},
    "vaccinated": {"es": "vacunados", "en": "vaccinated"},
    "outbreak_start_date": {"es": "inicio del brote", "en": "outbreak start"},
    "reporting_date": {"es": "fecha del informe", "en": "report date"},
    "duracion": {"es": "duración del brote", "en": "outbreak duration"},
    "retraso_notificacion": {"es": "retraso de notificación", "en": "reporting delay"},
    "retraso_confirmacion": {"es": "retraso de confirmación", "en": "confirmation delay"},
    "dias": {"es": "días", "en": "days"},
}


def traducir(clave: str, idioma: Idioma = "es"):
    """Texto fijo de `TEXTOS` en el idioma pedido."""
    return TEXTOS[clave][idioma]


def etiqueta(campo: str, idioma: Idioma = "es") -> str:
    """Nombre legible de una columna (o el propio nombre si no está en `ETIQUETAS`)."""
    return ETIQUETAS.get(campo, {}).get(idioma, campo)


def formato_numero(valor: float, idioma: Idioma = "es") -> str:
    """Número redondeado con separador de miles: 12.345 (es) o 12,345 (en)."""
    texto = f"{valor:,.0f}"
    return texto.replace(",", ".") if idioma == "es" else texto


def con_estilo(funcion):
    """Decorador: dibuja con el estilo de epitools sin cambiar el estilo global."""

    @functools.wraps(funcion)
    def envoltura(*args, **kwargs):
        with plt.rc_context(ESTILO):
            return funcion(*args, **kwargs)

    return envoltura


def aplicar_estilo() -> None:
    """Aplica el estilo de epitools a todas las figuras de la sesión (también a las propias)."""
    plt.rcParams.update(ESTILO)


def registrar(
    fig, funcion: str, parametros: dict, df: pd.DataFrame, modulo: str = "epitools.graficos"
) -> None:
    """Anota en la figura la función, los parámetros y la procedencia de los datos.

    `guardar_figura` copia esta información en el `.json` de metadatos: la
    fuente (ruta y hash del archivo), la especificación de filtro y la política
    de consolidación, si los datos las llevan en `attrs`.
    """
    fig._epitools = {
        "funcion": f"{modulo}.{funcion}",
        "parametros": parametros,
        "fuente": df.attrs.get("fuente"),
        "filtro": df.attrs.get("filtro"),
        "consolidacion": df.attrs.get("consolidacion"),
    }


def texto_cita(fuente: dict | str | None = None, autor: str | None = None) -> str:
    """Cita obligatoria de WOAH con la fecha de extracción y el autor rellenados.

    La fecha se toma del nombre del archivo original (`infur_AAAAMMDD`). Si no
    se encuentra, quedan los huecos `[AÑO]` y `[FECHA]` para rellenarlos a mano.

    Args:
        fuente: `df.attrs["fuente"]` (lo crea `leer_wahis`) o la ruta del archivo.
        autor: Persona u organización que extrajo los datos. Por defecto, la
            variable de entorno `EPITOOLS_AUTOR` o el hueco `[NOMBRE/ORGANIZACIÓN]`.

    Returns:
        Texto de la cita.

    No hace: no comprueba que la fecha del nombre del archivo sea la fecha real
    de la descarga.
    """
    if isinstance(fuente, dict):
        fuente = fuente.get("origen", fuente).get("ruta")  # un parquet propio guarda el original
    fecha = re.search(r"infur_(\d{4})(\d{2})(\d{2})", str(fuente or ""))
    if fecha:
        anio, dia = fecha[1], f"{fecha[1]}-{fecha[2]}-{fecha[3]}"
    else:
        anio, dia = "[AÑO]", "[FECHA]"
    autor = autor or os.environ.get("EPITOOLS_AUTOR", "[NOMBRE/ORGANIZACIÓN]")
    return CITA_WOAH.format(anio=anio, fecha=dia, autor=autor)


# Metadatos que se vacían para que el mismo gráfico dé siempre el mismo archivo
_METADATOS_FIJOS = {"svg": {"Date": None}, "pdf": {"CreationDate": None}}


def guardar_figura(
    fig,
    ruta: str | Path,
    formatos: tuple[str, ...] = ("png", "svg"),
    dpi: int = 300,
    metadatos: dict | None = None,
    cita: str | None = "auto",
) -> list[Path]:
    """Guarda la figura en varios formatos, con la cita de WOAH al pie y un `.json` de metadatos.

    El SVG conserva el texto como texto (editable en Inkscape o Illustrator) y
    no lleva fecha ni identificadores aleatorios: el mismo gráfico produce
    siempre el mismo archivo. La figura se cierra al final para no acumular memoria.

    Args:
        fig: Figura de matplotlib (por ejemplo, la que devuelve `barras_categoria`).
        ruta: Ruta del archivo sin extensión (se añade la de cada formato).
        formatos: Formatos de salida: "png", "svg", "pdf"...
        dpi: Resolución de los formatos de imagen.
        metadatos: Información extra para el `.json` (por ejemplo, la pregunta
            que responde la figura). La función, los parámetros, la fuente de
            datos con su hash, el filtro y la versión de epitools se añaden solos.
        cita: "auto" (cita de WOAH a partir de la fuente de los datos), un texto
            propio o None para no añadir pie.

    Returns:
        Rutas de los archivos creados: una por formato y el `.json`.

    No hace: no cambia el contenido del gráfico. Después de guardarla, la figura
    queda cerrada y no se puede volver a guardar con otra cita.
    """
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    info = {**getattr(fig, "_epitools", {}), **(metadatos or {})}
    if cita == "auto":
        cita = texto_cita(info.get("fuente"))
    if cita:
        # Pie de figura bajo los ejes; bbox_inches="tight" amplía el lienzo para incluirlo
        ancho = int(fig.get_figwidth() * 20)  # caracteres por línea con letra de 6 puntos
        fig.text(0.01, -0.02, textwrap.fill(cita, ancho), fontsize=6, color="#555555", va="top")

    rutas = []
    with plt.rc_context({"svg.hashsalt": "epitools", "svg.fonttype": "none"}):
        for formato in formatos:
            destino = ruta.with_name(f"{ruta.name}.{formato}")
            fig.savefig(
                destino, dpi=dpi, bbox_inches="tight", metadata=_METADATOS_FIJOS.get(formato)
            )
            rutas.append(destino)

    info.update(
        {
            "cita": cita,
            "version_epitools": epitools.__version__,
            "archivos": [p.name for p in rutas],
        }
    )
    ruta_json = ruta.with_name(f"{ruta.name}.json")
    ruta_json.write_text(
        json.dumps(info, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    plt.close(fig)
    return [*rutas, ruta_json]
