"""Informe exploratorio (EDA) automático: tablas CSV, figuras PNG y un HTML autocontenido."""

import base64
import html
import json
import warnings
from datetime import datetime
from pathlib import Path

import pandas as pd

import epitools
from epitools import metricas
from epitools.filtros import aplicar_filtro
from epitools.graficos.estilo import Idioma, etiqueta, formato_numero, guardar_figura, texto_cita
from epitools.graficos.temporales import estacionalidad, retrasos, serie_temporal
from epitools.graficos.univariantes import barras_categoria, completitud_campos, histograma

# Campos clave que analiza el informe por defecto (si existen en los datos)
CAMPOS_EDA = [
    "disease_eng",
    "country",
    "region",
    "grupo_especie",
    "species",
    "epi_unit",
    "motivo_normalizado",
    "outbreak_start_date",
    "reporting_date",
    "susceptible",
    "cases",
    "dead",
    "killed_disposed",
]

# Textos del HTML en cada idioma
TEXTOS_INFORME = {
    "es": {
        "titulo": "Informe exploratorio de brotes (WAHIS)",
        "generado": "Generado el {fecha} con epitools {version}.",
        "datos": "Datos y filtro",
        "archivo": "Archivo",
        "consolidacion": "Consolidación",
        "sin_consolidar": "sin consolidar: una fila es brote × especie × informe",
        "filtro": "Especificación de filtro",
        "sin_filtro": "Sin filtro: todas las filas del archivo.",
        "cifras": "Cifras principales",
        "avisos": "Avisos",
        "completitud": "Completitud de los campos",
        "categoricos": "Campos categóricos",
        "temporal": "Evolución temporal y estacionalidad",
        "tiempos": "Retrasos y duración (días)",
        "recuentos": "Recuentos por enfermedad (15 con más brotes)",
        "numericos": "Distribución de los recuentos (por fila)",
        "resumen": "Resumen de cada campo",
        "nota_brotes": "Los brotes cuentan una vez y los clusters cuentan como "
        "n_outbreaks_cluster brotes.",
        "cifra": {
            "filas": "filas",
            "brotes": "brotes",
            "eventos": "eventos",
            "paises": "países",
            "enfermedades": "enfermedades",
            "periodo": "periodo",
        },
    },
    "en": {
        "titulo": "Exploratory report of outbreaks (WAHIS)",
        "generado": "Generated on {fecha} with epitools {version}.",
        "datos": "Data and filter",
        "archivo": "File",
        "consolidacion": "Consolidation",
        "sin_consolidar": "not consolidated: one row is outbreak × species × report",
        "filtro": "Filter specification",
        "sin_filtro": "No filter: all rows of the file.",
        "cifras": "Key figures",
        "avisos": "Warnings",
        "completitud": "Field completeness",
        "categoricos": "Categorical fields",
        "temporal": "Time trend and seasonality",
        "tiempos": "Delays and duration (days)",
        "recuentos": "Counts by disease (top 15 by outbreaks)",
        "numericos": "Distribution of counts (per row)",
        "resumen": "Summary of each field",
        "nota_brotes": "Each outbreak counts once and clusters count as "
        "n_outbreaks_cluster outbreaks.",
        "cifra": {
            "filas": "rows",
            "brotes": "outbreaks",
            "eventos": "events",
            "paises": "countries",
            "enfermedades": "diseases",
            "periodo": "period",
        },
    },
}

ESTILO_HTML = """
body { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; max-width: 1000px;
       margin: 2rem auto; padding: 0 1rem; color: #222; line-height: 1.45; }
h1 { font-size: 1.6rem; margin-bottom: .2rem; }
h2 { font-size: 1.2rem; border-bottom: 1px solid #ddd; padding-bottom: .2rem; margin-top: 2rem; }
.cita { font-size: .8rem; color: #555; background: #f6f6f6; padding: .6rem .8rem;
        border-left: 3px solid #0072B2; }
pre { background: #f6f6f6; padding: .6rem; overflow-x: auto; font-size: .85rem; }
table { border-collapse: collapse; font-size: .85rem; margin: .5rem 0; }
th, td { border-bottom: 1px solid #e3e3e3; padding: .25rem .6rem; text-align: right; }
th:first-child, td:first-child { text-align: left; }
figure { margin: 1.2rem 0; }
figure img { max-width: 100%; height: auto; }
.aviso { color: #8a4b00; }
"""


def _tabla_html(tabla: pd.DataFrame) -> str:
    """Tabla HTML con los textos escapados y los decimales redondeados."""
    return tabla.to_html(index=False, border=0, na_rep="", float_format=lambda v: f"{v:.1f}")


def _figura_html(ruta_png: Path, titulo: str) -> str:
    """Figura incrustada en base64 para que el HTML no dependa de archivos externos."""
    datos = base64.b64encode(ruta_png.read_bytes()).decode("ascii")
    return (
        f'<figure><img src="data:image/png;base64,{datos}" alt="{html.escape(titulo)}">'
        f"<figcaption>{html.escape(titulo)}</figcaption></figure>"
    )


def _cifras(df: pd.DataFrame, nombres: dict, idioma: Idioma) -> pd.DataFrame:
    """Cifras principales: filas, brotes ponderados, eventos, países, enfermedades y periodo."""
    fechas = df["outbreak_start_date"]
    valores = {
        "filas": formato_numero(len(df), idioma),
        "brotes": formato_numero(metricas.contar_brotes(df).iloc[0], idioma),
        "eventos": formato_numero(df["epi_event_id"].nunique(), idioma),
        "paises": formato_numero(df["iso_code"].nunique(), idioma),
        "enfermedades": formato_numero(df["disease_id"].nunique(), idioma),
        "periodo": f"{fechas.min():%Y-%m-%d} – {fechas.max():%Y-%m-%d}",
    }
    return pd.DataFrame({"": [nombres[k] for k in valores], " ": list(valores.values())})


def informe_eda(
    df: pd.DataFrame,
    carpeta_salida: str | Path,
    campos: list[str] | None = None,
    especificacion_filtro: dict | None = None,
    titulo: str | None = None,
    ponderar_cluster: bool = True,
    idioma: Idioma = "es",
) -> Path:
    """Genera un informe exploratorio completo en una carpeta.

    Cuándo usarla: al recibir una extracción nueva o antes de un análisis,
    para revisar en minutos la calidad y el contenido de los datos (o de un
    subconjunto filtrado) y compartirlo con personas que no programan.

    Crea en `carpeta_salida`:
    - `resumen.csv`: `metricas.resumen_campo` de cada campo.
    - `completitud.csv`: `metricas.completitud` de todas las columnas.
    - `tiempos.csv`: `metricas.tiempos` (retrasos y duración).
    - `figuras/`: un PNG (y su `.json` de metadatos) por gráfico.
    - `informe.html`: todo lo anterior en un único archivo autocontenido
      (imágenes en base64), con la cita de WOAH y el filtro al principio.

    Los avisos de las métricas (unidades mezcladas, valores negativos...) se
    recogen en el informe y se vuelven a emitir.

    Args:
        df: Datos de brotes, preferiblemente pasados por `limpiar_wahis`.
        carpeta_salida: Carpeta del informe (se crea si no existe).
        campos: Campos que se resumen y dibujan. Por defecto, los de
            `CAMPOS_EDA` presentes en los datos.
        especificacion_filtro: Filtro de `aplicar_filtro` que se aplica antes
            del análisis. Si es None y los datos ya vienen filtrados, se
            documenta el filtro guardado en `df.attrs["filtro"]`.
        titulo: Título del informe.
        ponderar_cluster: Contar las filas cluster como varios brotes.
        idioma: "es" o "en" (textos del HTML y de las figuras).

    Returns:
        Ruta de `informe.html`.

    No hace: no consolida los datos ni contrasta hipótesis. Las distribuciones
    numéricas describen filas, no brotes.
    """
    textos = TEXTOS_INFORME[idioma]
    carpeta = Path(carpeta_salida)
    carpeta_figuras = carpeta / "figuras"
    carpeta_figuras.mkdir(parents=True, exist_ok=True)
    figuras: dict[str, list[str]] = {}  # sección -> figuras en HTML

    def guardar(fig, nombre: str, seccion: str, pie: str) -> None:
        png = guardar_figura(fig, carpeta_figuras / nombre, formatos=("png",), dpi=110)[0]
        figuras.setdefault(seccion, []).append(_figura_html(png, pie))

    with warnings.catch_warnings(record=True) as avisos:
        warnings.simplefilter("always")
        if especificacion_filtro:
            df = aplicar_filtro(df, especificacion_filtro)
        filtro = df.attrs.get("filtro")
        campos = campos or [c for c in CAMPOS_EDA if c in df]

        # Tablas
        resumen = pd.concat([metricas.resumen_campo(df, c) for c in campos], ignore_index=True)
        resumen.to_csv(carpeta / "resumen.csv", index=False)
        tabla_completitud = metricas.completitud(df)
        tabla_completitud.to_csv(carpeta / "completitud.csv", index=False)
        tabla_tiempos = metricas.tiempos(df)
        tabla_tiempos.to_csv(carpeta / "tiempos.csv", index=False)
        tabla_recuentos = metricas.recuentos(df, ["disease_eng"], ponderar_cluster).head(15)

        # Figuras
        guardar(
            completitud_campos(df, idioma=idioma)[0],
            "completitud",
            "completitud",
            textos["completitud"],
        )
        for campo in campos:
            serie = df[campo]
            if pd.api.types.is_datetime64_any_dtype(serie):
                continue  # las fechas se ven en la serie temporal y en el resumen
            if pd.api.types.is_numeric_dtype(serie) and not pd.api.types.is_bool_dtype(serie):
                guardar(
                    histograma(df, campo, escala_log=True, idioma=idioma)[0],
                    f"histograma_{campo}",
                    "numericos",
                    etiqueta(campo, idioma),
                )
            else:
                guardar(
                    barras_categoria(df, campo, ponderar_cluster=ponderar_cluster, idioma=idioma)[
                        0
                    ],
                    f"barras_{campo}",
                    "categoricos",
                    etiqueta(campo, idioma),
                )
        serie = metricas.serie_temporal(df, "M", ponderar_cluster=ponderar_cluster)
        guardar(
            serie_temporal(serie, idioma=idioma)[0],
            "serie_mensual",
            "temporal",
            etiqueta("outbreak_start_date", idioma),
        )
        guardar(
            estacionalidad(df, ponderar_cluster=ponderar_cluster, idioma=idioma)[0],
            "estacionalidad",
            "temporal",
            etiqueta("outbreak_start_date", idioma),
        )
        guardar(
            retrasos(df, "region", idioma=idioma)[0],
            "retraso_notificacion_region",
            "tiempos",
            etiqueta("retraso_notificacion", idioma),
        )

    # Avisos de las métricas (UserWarning), sin repetir y emitidos de nuevo
    mensajes = list(
        dict.fromkeys(str(a.message) for a in avisos if issubclass(a.category, UserWarning))
    )
    for mensaje in mensajes:
        warnings.warn(mensaje, stacklevel=2)

    # HTML
    fuente = df.attrs.get("fuente") or {}
    consolidacion = df.attrs.get("consolidacion")
    texto_consolidacion = (
        json.dumps(consolidacion, ensure_ascii=False, default=str)
        if consolidacion
        else textos["sin_consolidar"]
    )
    titulo = titulo or textos["titulo"]
    partes = [
        "<!DOCTYPE html>",
        f'<html lang="{idioma}"><head><meta charset="utf-8">',
        f"<title>{html.escape(titulo)}</title><style>{ESTILO_HTML}</style></head><body>",
        f"<h1>{html.escape(titulo)}</h1>",
        "<p>"
        + textos["generado"].format(
            fecha=datetime.now().strftime("%Y-%m-%d %H:%M"), version=epitools.__version__
        )
        + "</p>",
        f'<p class="cita">{html.escape(texto_cita(fuente))}</p>',
        f"<h2>{textos['datos']}</h2><ul>",
        f"<li>{textos['archivo']}: {html.escape(str(fuente.get('ruta', '')))} "
        f"(SHA-256 {html.escape(str(fuente.get('sha256', ''))[:16])}…)</li>",
        f"<li>{textos['consolidacion']}: {html.escape(texto_consolidacion)}</li>",
        "</ul>",
        f"<h3>{textos['filtro']}</h3>",
        f"<pre>{html.escape(json.dumps(filtro, ensure_ascii=False, indent=2))}</pre>"
        if filtro
        else f"<p>{textos['sin_filtro']}</p>",
        f"<h2>{textos['cifras']}</h2>",
        _tabla_html(_cifras(df, textos["cifra"], idioma)),
        f"<p>{textos['nota_brotes']}</p>",
    ]
    if mensajes:
        partes.append(f"<h2>{textos['avisos']}</h2><ul>")
        partes += [f'<li class="aviso">{html.escape(m)}</li>' for m in mensajes]
        partes.append("</ul>")
    partes += [
        f"<h2>{textos['completitud']}</h2>",
        *figuras.get("completitud", []),
        _tabla_html(tabla_completitud.head(20)),
    ]
    partes += [f"<h2>{textos['categoricos']}</h2>", *figuras.get("categoricos", [])]
    partes += [f"<h2>{textos['temporal']}</h2>", *figuras.get("temporal", [])]
    partes += [
        f"<h2>{textos['tiempos']}</h2>",
        _tabla_html(tabla_tiempos),
        *figuras.get("tiempos", []),
    ]
    partes += [f"<h2>{textos['recuentos']}</h2>", _tabla_html(tabla_recuentos)]
    partes += [f"<h2>{textos['numericos']}</h2>", *figuras.get("numericos", [])]
    partes.append(f"<h2>{textos['resumen']}</h2>")
    for campo, tabla in resumen.groupby("campo", sort=False):
        partes.append(
            f"<details><summary>{html.escape(etiqueta(campo, idioma))} "
            f"(<code>{html.escape(campo)}</code>)</summary>"
        )
        partes.append(_tabla_html(tabla.drop(columns=["campo"])) + "</details>")
    partes.append("</body></html>")

    ruta_html = carpeta / "informe.html"
    ruta_html.write_text("\n".join(partes), encoding="utf-8")
    return ruta_html
