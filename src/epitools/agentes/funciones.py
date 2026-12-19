"""Funciones para agentes de IA: parámetros sencillos y respuesta en texto.

Son las mismas para smolagents (`herramientas.py`) y para el servidor MCP
(`mcp_server/servidor.py`). Cada función:

- usa los datos de la variable de entorno `EPITOOLS_DATOS` (se leen una vez);
- acepta un `filtro`: la especificación JSON de `filtrar_brotes`;
- guarda el resultado completo con su `manifiesto.json` en una carpeta nueva
  dentro de `EPITOOLS_SALIDAS` (por defecto `./resultados`), para repetirlo
  sin el modelo con `epitools.salidas.repetir_ejecucion`;
- devuelve un texto breve: el resultado (o sus primeras filas), los avisos y
  la carpeta donde se ha guardado.

Los errores de filtro o de parámetros se devuelven como texto ("Error: ...")
para que el modelo pueda corregirlos.
"""

import json
import os
import warnings
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Literal

import pandas as pd

from epitools.filtros import aplicar_filtro
from epitools.io.wahis import leer_wahis
from epitools.limpieza import limpiar_wahis
from epitools.metricas import contar_brotes
from epitools.salidas import Ejecucion, ejecutar_analisis

MAX_FILAS = 30  # filas de una tabla que se devuelven al modelo

# Instrucciones para el modelo (las usan el agente de smolagents y el servidor MCP)
INSTRUCCIONES = (
    "Analizas brotes de enfermedades animales de WAHIS (WOAH) con las herramientas de "
    "epitools. Comprueba primero el filtro con filtrar_brotes. Una fila no es un brote: "
    "usa recuentos para contar brotes. Responde con los números que devuelven las "
    "herramientas, indica los avisos y la carpeta donde se guardó cada resultado."
)
_ATTRS_DE_ORIGEN = ("fuente", "filtro", "consolidacion")  # ya están en el manifiesto


@cache
def cargar_datos() -> pd.DataFrame:
    """Datos WAHIS de la ruta de `EPITOOLS_DATOS`, leídos una sola vez por sesión."""
    return leer_wahis(os.environ["EPITOOLS_DATOS"])


def _carpeta_nueva(nombre: str) -> Path:
    """Carpeta única para el resultado de una llamada: <salidas>/<fecha-hora>_<nombre>."""
    base = Path(os.environ.get("EPITOOLS_SALIDAS", "resultados"))
    return base / f"{datetime.now():%Y%m%d-%H%M%S-%f}_{nombre}"


def _texto_tabla(tabla: pd.DataFrame) -> str:
    """Tabla en CSV, como mucho `MAX_FILAS` filas y sin geometrías."""
    tabla = tabla.drop(columns="geometry", errors="ignore")
    cabecera = f"{len(tabla)} filas"
    if len(tabla) > MAX_FILAS:
        cabecera += f" (se muestran las {MAX_FILAS} primeras)"
    return cabecera + ":\n" + tabla.head(MAX_FILAS).to_csv(index=False, float_format="%.10g")


def _responder(ejecucion: Ejecucion, cuerpo: str | None = None) -> str:
    """Texto final: resultado, avisos y carpeta con el resultado completo y el manifiesto."""
    if cuerpo is None:
        resultado = ejecucion.resultado
        if isinstance(resultado, pd.Series):
            resultado = resultado.reset_index()
        if isinstance(resultado, pd.DataFrame):
            cuerpo = _texto_tabla(resultado)
            # Información de las métricas sobre filas usadas y excluidas (attrs)
            extra = {k: v for k, v in resultado.attrs.items() if k not in _ATTRS_DE_ORIGEN}
            if extra:
                cuerpo += "\nInformación adicional: " + json.dumps(
                    extra, ensure_ascii=False, default=str
                )
        elif isinstance(resultado, dict):
            cuerpo = json.dumps(resultado, ensure_ascii=False, default=str)
        else:  # figura o informe: basta con el archivo
            cuerpo = f"Archivo creado: {ejecucion.archivo}"
    partes = [cuerpo]
    if ejecucion.manifiesto["avisos"]:
        partes.append("Avisos:\n" + "\n".join(f"- {a}" for a in ejecucion.manifiesto["avisos"]))
    partes.append(f"Resultado completo y manifiesto para repetirlo: {ejecucion.archivo.parent}")
    return "\n\n".join(partes)


def _ejecutar(
    funcion: str,
    parametros: dict,
    filtro: dict | None,
    consolidacion: Literal["suma", "ultimo_informe"] | None = None,
) -> Ejecucion | str:
    """Ejecuta y guarda un análisis; devuelve el texto del error si los parámetros no valen."""
    try:
        return ejecutar_analisis(
            cargar_datos(),
            funcion,
            parametros,
            filtro or None,
            consolidacion,
            _carpeta_nueva(funcion.split(".")[-1]),
        )
    except (ValueError, KeyError) as error:
        return f"Error: {error}"


def _llamar(funcion: str, parametros: dict, filtro: dict | None, **opciones) -> str:
    """Ejecuta un análisis y devuelve directamente la respuesta en texto."""
    ejecucion = _ejecutar(funcion, parametros, filtro, **opciones)
    return ejecucion if isinstance(ejecucion, str) else _responder(ejecucion)


def filtrar_brotes(filtro: dict) -> str:
    """Comprueba un filtro y resume los datos que selecciona (no guarda nada).

    Cuándo usarla: antes de un análisis, para comprobar que el filtro selecciona
    lo que se quiere. Si un valor no existe, el aviso sugiere los parecidos.
    Todas las demás herramientas aceptan el mismo `filtro`.

    Formato del filtro (JSON). Un filtro simple es {"filtro": "<nombre>", ...parámetros}.
    Se combinan con {"y": [f1, f2]}, {"o": [f1, f2]} y {"no": f}. Ejemplo:
    {"y": [{"filtro": "por_enfermedad", "enfermedad": "African swine fever"},
           {"filtro": "por_territorio", "iso": ["POL"]},
           {"filtro": "por_fechas", "desde": "2024-01-01", "hasta": "2024-12-31"},
           {"filtro": "por_especie", "grupos": ["jabali"]}]}

    Filtros y parámetros:
    - por_enfermedad: enfermedad (nombre o parte, en inglés, francés o español,
      o disease_id), coincidencia ("contiene" o "exacta").
    - por_serotipo: serotipos (lista, por ejemplo ["H5N1"]).
    - por_territorio: iso (códigos ISO3), region (Africa, Americas, Asia and the
      Pacific, Europe, Middle East), nivel1 (divisiones administrativas).
    - por_fechas: desde, hasta ("AAAA-MM-DD"), campo (outbreak_start_date por
      defecto, reporting_date, event_start_date...).
    - por_especie: especies (nombres WAHIS: "Cattle", "Sus scrofa"...), grupos
      (porcino_domestico, jabali, aves_corral, aves_silvestres, bovino,
      ovino_caprino, equidos, camelidos, abejas, acuicultura, mamiferos_silvestres...).
    - por_silvestre: silvestre (true o false), tipo (wild, captive o feral).
    - por_unidad_epi: unidades (Farm, Backyard, Village, Forest, Natural park...).
    - por_tipo_informe: terra_aqua ("Terrestrial" o "Aquatic"), in_fur ("IN"
      notificación inmediata o "FUR" seguimiento), motivos (primera_aparicion_pais,
      recurrencia_enfermedad, nueva_cepa_pais, enfermedad_emergente...).
    - por_umbral: campo (cases, dead, susceptible...), minimo, maximo.
    - excluir_localizacion_aproximada, primeras_apariciones: sin parámetros.
    - activos_en_fecha: fecha. ventana_movil: fecha_referencia, dias.
    - por_temporada: meses (lista de 1 a 12).
    - por_caja: oeste, sur, este, norte (grados). por_radio: lon, lat, radio_km.
    - por_poligono: poligono (ruta a un GeoPackage, GeoJSON o shapefile).

    Args:
        filtro: Especificación del filtro en el formato descrito arriba.

    Returns:
        Filas, brotes (los clusters cuentan como varios), eventos, países,
        enfermedades y fechas de los datos seleccionados, o los errores del filtro.
    """
    with warnings.catch_warnings(record=True) as avisos:  # valores inexistentes y sugerencias
        warnings.simplefilter("always")
        try:
            datos = aplicar_filtro(limpiar_wahis(cargar_datos()), filtro)
        except (ValueError, KeyError) as error:
            return f"Error: {error}"
    lineas = [f"Aviso: {a.message}" for a in avisos]
    if datos.empty:
        return "\n".join([*lineas, "El filtro no selecciona ninguna fila."])
    fechas = datos["outbreak_start_date"]
    enfermedades = datos["disease_eng"].value_counts().head(5)
    lineas += [
        f"Filas: {len(datos)}",
        f"Brotes: {contar_brotes(datos).iloc[0]:.0f}",
        f"Eventos: {datos['epi_event_id'].nunique()}",
        f"Países: {datos['iso_code'].nunique()}",
        f"Inicio de los brotes: de {fechas.min():%Y-%m-%d} a {fechas.max():%Y-%m-%d}",
        "Enfermedades con más filas: "
        + "; ".join(f"{nombre} ({n})" for nombre, n in enfermedades.items()),
    ]
    return "\n".join(lineas)


def resumen_campo(campo: str, filtro: dict | None = None) -> str:
    """Resume un campo: estadísticos si es numérico o de fecha, frecuencias si es de texto.

    Cuándo usarla: para conocer los valores posibles de un campo (por ejemplo,
    los nombres exactos de enfermedades o especies) o revisar su calidad.
    Describe filas (brote × especie × informe); para contar brotes usa `recuentos`.

    Args:
        campo: Nombre de la columna (disease_eng, country, species, grupo_especie,
            epi_unit, cases, outbreak_start_date...).
        filtro: Especificación de filtro (ver `filtrar_brotes`). Vacío: todos los datos.

    Returns:
        Tabla con el estadístico, su valor y, en los campos de texto, el porcentaje.
    """
    return _llamar("metricas.resumen_campo", {"campo": campo}, filtro)


def recuentos(
    por: list[str] | None = None, filtro: dict | None = None, ponderar_cluster: bool = True
) -> str:
    """Cuenta brotes, eventos y países, y suma casos, muertos, sacrificados y vacunados.

    Cuándo usarla: para cualquier pregunta de "cuántos brotes" o "cuántos casos".
    Cada brote cuenta una vez por grupo y una fila cluster cuenta como
    n_outbreaks_cluster brotes. Nunca suma unidades distintas (animales,
    colmenas, kg): si hay varias, separa los resultados por quantitative_unit.

    Args:
        por: Columnas de agrupación, por ejemplo ["country"] o ["disease_eng", "region"].
            Vacío: totales.
        filtro: Especificación de filtro (ver `filtrar_brotes`). Vacío: todos los datos.
        ponderar_cluster: Contar las filas cluster como varios brotes.

    Returns:
        Tabla con brotes, eventos, paises, filas, susceptibles, casos, muertos,
        sacrificados, sacrificados_consumo y vacunados por grupo.
    """
    return _llamar("metricas.recuentos", {"por": por, "ponderar_cluster": ponderar_cluster}, filtro)


def tasas(
    por: list[str] | None = None,
    filtro: dict | None = None,
    politica: Literal["suma", "ultimo_informe"] = "suma",
) -> str:
    """Morbilidad, mortalidad, letalidad y proporción sacrificada, con intervalo de confianza.

    Cuándo usarla: para comparar la gravedad entre grupos. Solo usa filas con
    recuentos en animales y con denominador presente; informa de las excluidas.
    Consolida antes los informes de seguimiento de cada brote y especie.

    Args:
        por: Columnas de agrupación, por ejemplo ["grupo_especie"]. Vacío: total.
        filtro: Especificación de filtro (ver `filtrar_brotes`). Vacío: todos los datos.
        politica: Cómo combinar los informes de seguimiento: "suma" (los recuentos
            se suman) o "ultimo_informe" (vale el último valor notificado).

    Returns:
        Tabla con tasa, numerador, denominador, valor e intervalo de Wilson al 95 %.
    """
    return _llamar("metricas.tasas", {"por": por}, filtro, consolidacion=politica)


def tiempos(
    por: list[str] | None = None,
    medidas: list[Literal["duracion", "retraso_notificacion", "retraso_confirmacion"]]
    | None = None,
    filtro: dict | None = None,
) -> str:
    """Duración de los brotes y retrasos de notificación y confirmación, en días.

    Cuándo usarla: para preguntas sobre rapidez de notificación o duración.
    Excluye y cuenta los valores negativos (fechas incoherentes) y los vacíos.

    Args:
        por: Columnas de agrupación, por ejemplo ["region"]. Vacío: total.
        medidas: Medidas que se calculan. Vacío: las tres.
        filtro: Especificación de filtro (ver `filtrar_brotes`). Vacío: todos los datos.

    Returns:
        Tabla con n, n_vacios, n_negativos, mediana, q1, q3 y p90 de cada medida.
    """
    return _llamar("metricas.tiempos", {"por": por, "medidas": medidas}, filtro)


def serie_temporal(
    frecuencia: Literal["W", "M", "Y"] = "M",
    por: list[str] | None = None,
    campo_fecha: Literal[
        "outbreak_start_date", "reporting_date", "event_start_date"
    ] = "outbreak_start_date",
    filtro: dict | None = None,
) -> str:
    """Número de brotes por semana, mes o año, con 0 en los periodos sin brotes.

    Cuándo usarla: para tendencias, picos y comparaciones entre años.

    Args:
        frecuencia: "W" (semana), "M" (mes) o "Y" (año).
        por: Columnas de agrupación: una serie por grupo. Vacío: total.
        campo_fecha: Fecha que se usa (inicio del brote por defecto).
        filtro: Especificación de filtro (ver `filtrar_brotes`). Vacío: todos los datos.

    Returns:
        Tabla con periodo (fecha de inicio), las columnas de `por` y brotes.
    """
    return _llamar(
        "metricas.serie_temporal",
        {"frecuencia": frecuencia, "por": por, "campo_fecha": campo_fecha},
        filtro,
    )


def agregar_por_area(
    limites: str,
    campo_id: str,
    valor: Literal["brotes", "casos", "muertos"] = "brotes",
    filtro: dict | None = None,
) -> str:
    """Cuenta brotes (o suma casos o muertos) dentro de cada polígono de una capa de límites.

    Cuándo usarla: para mapas de coropletas o tablas por división administrativa
    cuando se dispone de una capa de límites propia.

    Args:
        limites: Ruta a la capa de polígonos (GeoPackage, GeoJSON o shapefile).
        campo_id: Columna de la capa que identifica cada polígono.
        valor: "brotes", "casos" o "muertos".
        filtro: Especificación de filtro (ver `filtrar_brotes`). Vacío: todos los datos.

    Returns:
        Tabla con el identificador de cada polígono y su valor (0 si no hay brotes).
    """
    return _llamar(
        "espacial.agregar_por_area",
        {"limites": limites, "campo_id": campo_id, "valor": valor},
        filtro,
    )


def autocorrelacion_global(
    limites: str,
    campo_id: str,
    pesos: Literal["queen", "rook", "knn"] = "queen",
    filtro: dict | None = None,
) -> str:
    """I de Moran global del número de brotes por área: ¿se agrupan en el espacio?

    Cuándo usarla: para saber si las áreas con muchos brotes tienden a estar
    juntas. I > 0: agrupación; I < 0: alternancia; p < 0,05: no es azar.

    Args:
        limites: Ruta a la capa de polígonos (GeoPackage, GeoJSON o shapefile).
        campo_id: Columna de la capa que identifica cada polígono.
        pesos: Vecindad: "queen" (borde o vértice), "rook" (borde) o "knn" (8 más cercanos).
        filtro: Especificación de filtro (ver `filtrar_brotes`). Vacío: todos los datos.

    Returns:
        I de Moran, valor esperado sin autocorrelación, z y valor p (999 permutaciones).
    """
    return _llamar(
        "espacial.autocorrelacion_por_area",
        {"limites": limites, "campo_id": campo_id, "pesos": pesos},
        filtro,
    )


def clusters_dbscan(
    distancia_km: float,
    min_brotes: int,
    dias: int | None = None,
    filtro: dict | None = None,
) -> str:
    """Agrupa brotes cercanos en el espacio (y opcionalmente en el tiempo) con DBSCAN.

    Cuándo usarla: para identificar focos de brotes próximos sin fijar su número.
    Excluye los brotes con localización aproximada.

    Args:
        distancia_km: Distancia máxima entre vecinos, en km (por ejemplo, 10).
        min_brotes: Brotes necesarios en esa distancia para formar un foco (por ejemplo, 5).
        dias: Si se indica, los vecinos también deben empezar con esa diferencia de días o menos.
        filtro: Especificación de filtro (ver `filtrar_brotes`). Vacío: todos los datos.

    Returns:
        Número de clusters y de brotes aislados, y una tabla por cluster con
        brotes, países, enfermedades y fechas de inicio.
    """
    ejecucion = _ejecutar(
        "espacial.clusters_dbscan",
        {"distancia_km": distancia_km, "min_brotes": min_brotes, "dias": dias},
        filtro,
    )
    if isinstance(ejecucion, str):
        return ejecucion
    brotes = ejecucion.resultado
    en_cluster = brotes[brotes["cluster"] >= 0]
    resumen = (
        en_cluster.groupby("cluster")
        .agg(
            brotes=("n_outbreaks_cluster", "sum"),
            paises=("iso_code", lambda v: ", ".join(sorted(v.unique()))),
            enfermedades=("disease_eng", lambda v: "; ".join(sorted(v.unique()))),
            primer_inicio=("outbreak_start_date", "min"),
            ultimo_inicio=("outbreak_start_date", "max"),
        )
        .reset_index()
    )
    cuerpo = (
        f"Clusters: {resumen['cluster'].nunique()}. "
        f"Brotes aislados (ruido): {int((brotes['cluster'] < 0).sum())}.\n\n"
        + _texto_tabla(resumen)
    )
    return _responder(ejecucion, cuerpo)


def mapa_brotes(
    color_por: str | None = None, limites: str | None = None, filtro: dict | None = None
) -> str:
    """Dibuja un mapa estático de brotes (PNG y SVG) con leyenda, escala y cita de WOAH.

    Cuándo usarla: cuando se pide un mapa. Excluye los brotes con localización aproximada.

    Args:
        color_por: Columna para colorear los puntos (disease_eng, grupo_especie...).
        limites: Ruta a una capa de polígonos para el fondo (opcional).
        filtro: Especificación de filtro (ver `filtrar_brotes`). Vacío: todos los datos.

    Returns:
        Ruta del archivo PNG creado.
    """
    return _llamar("espacial.mapa_brotes", {"color_por": color_por, "limites": limites}, filtro)


def grafico_serie_temporal(
    frecuencia: Literal["W", "M", "Y"] = "M",
    por: str | None = None,
    filtro: dict | None = None,
) -> str:
    """Dibuja la serie temporal de brotes (PNG y SVG), una línea o un panel por grupo.

    Cuándo usarla: cuando se pide un gráfico de la evolución de los brotes.

    Args:
        frecuencia: "W" (semana), "M" (mes) o "Y" (año).
        por: Columna de agrupación (por ejemplo "region"). Vacío: total.
        filtro: Especificación de filtro (ver `filtrar_brotes`). Vacío: todos los datos.

    Returns:
        Ruta del archivo PNG creado.
    """
    return _llamar("graficos.serie_temporal", {"frecuencia": frecuencia, "por": por}, filtro)


def informe_eda(filtro: dict | None = None) -> str:
    """Genera un informe exploratorio completo en HTML (tablas, gráficos y avisos).

    Cuándo usarla: cuando se pide una visión general o un informe de los datos.
    Tarda unos segundos con la muestra y más con el archivo completo.

    Args:
        filtro: Especificación de filtro (ver `filtrar_brotes`). Vacío: todos los datos.

    Returns:
        Ruta del archivo informe.html creado.
    """
    return _llamar("graficos.informe_eda", {}, filtro)


# Herramientas que se exponen a los agentes (máximo 12)
FUNCIONES_AGENTE = [
    filtrar_brotes,
    resumen_campo,
    recuentos,
    tasas,
    tiempos,
    serie_temporal,
    agregar_por_area,
    autocorrelacion_global,
    clusters_dbscan,
    mapa_brotes,
    grafico_serie_temporal,
    informe_eda,
]
