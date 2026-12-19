"""Filtros complejos descritos como diccionarios JSON (serializables).

Un filtro se describe combinando filtros básicos con "y", "o" y "no":

    {"y": [
        {"filtro": "por_enfermedad", "enfermedad": "African swine fever"},
        {"o": [
            {"filtro": "por_territorio", "iso": ["ESP", "PRT"]},
            {"filtro": "por_territorio", "region": ["Africa"]}
        ]},
        {"no": {"filtro": "por_silvestre", "silvestre": true}}
    ]}

La especificación se guarda junto a los resultados para repetir el análisis
sin necesidad de un modelo de lenguaje.
"""

import difflib
import inspect
import typing
from functools import reduce

import pandas as pd
from pydantic import ConfigDict, TypeAdapter, ValidationError

from epitools.filtros import basicos, espaciales, temporales

# Filtros disponibles en las especificaciones (nombre -> función)
FILTROS = {
    f.__name__: f
    for f in [
        basicos.por_enfermedad,
        basicos.por_serotipo,
        basicos.por_territorio,
        basicos.por_fechas,
        basicos.por_especie,
        basicos.por_silvestre,
        basicos.por_unidad_epi,
        basicos.por_tipo_informe,
        basicos.por_umbral,
        basicos.excluir_localizacion_aproximada,
        temporales.activos_en_fecha,
        temporales.ventana_movil,
        temporales.por_temporada,
        temporales.primeras_apariciones,
        espaciales.por_caja,
        espaciales.por_poligono,
        espaciales.por_radio,
    ]
}
OPERADORES = ("y", "o", "no")
_CONFIG = ConfigDict(arbitrary_types_allowed=True)


def _preparar_parametros(nombre: str, parametros: dict, ruta: str) -> tuple[dict, list[str]]:
    """Comprueba los parámetros de un filtro y los convierte a su tipo.

    Returns:
        (parámetros convertidos, lista de errores legibles)
    """
    funcion = FILTROS[nombre]
    tipos = typing.get_type_hints(funcion)
    firma = list(inspect.signature(funcion).parameters.values())[1:]  # el primero es df
    aceptados = [p.name for p in firma]
    errores, convertidos = [], {}
    for clave, valor in parametros.items():
        if clave not in aceptados:
            errores.append(
                f"{ruta}: '{nombre}' no tiene el parámetro '{clave}'. Acepta: {aceptados}"
            )
            continue
        try:
            convertidos[clave] = TypeAdapter(tipos[clave], config=_CONFIG).validate_python(valor)
        except ValidationError as err:
            errores.append(
                f"{ruta}: el parámetro '{clave}' de '{nombre}' no es válido "
                f"({err.errors()[0]['msg']}): {valor!r}"
            )
    faltan = [p.name for p in firma if p.default is inspect.Parameter.empty]
    faltan = [p for p in faltan if p not in parametros]
    if faltan:
        errores.append(f"{ruta}: faltan parámetros obligatorios de '{nombre}': {faltan}")
    return convertidos, errores


def validar_especificacion(especificacion: dict, ruta: str = "filtro") -> list[str]:
    """Comprueba una especificación de filtro y devuelve sus errores.

    Args:
        especificacion: Diccionario con una sola clave entre "y", "o", "no" o "filtro".
        ruta: Posición del nodo dentro de la especificación (para los mensajes).

    Returns:
        Lista de errores legibles (vacía si la especificación es correcta):
        filtro inexistente, parámetro desconocido o de tipo incorrecto,
        parámetro obligatorio que falta o estructura mal formada.
    """
    claves = (
        set(especificacion) & {*OPERADORES, "filtro"} if isinstance(especificacion, dict) else {}
    )
    if len(claves) != 1:
        return [f"{ruta}: cada nodo debe tener una sola clave entre 'y', 'o', 'no' o 'filtro'"]
    if "no" in especificacion:
        return validar_especificacion(especificacion["no"], f"{ruta}.no")
    for operador in ("y", "o"):
        if operador in especificacion:
            hijos = especificacion[operador]
            if not isinstance(hijos, list) or not hijos:
                return [f"{ruta}.{operador}: debe ser una lista no vacía de filtros"]
            return [
                error
                for i, hijo in enumerate(hijos)
                for error in validar_especificacion(hijo, f"{ruta}.{operador}[{i}]")
            ]
    nombre = especificacion["filtro"]
    if nombre not in FILTROS:
        parecido = difflib.get_close_matches(str(nombre), list(FILTROS), n=1)
        pista = f" ¿Quisiste decir '{parecido[0]}'?" if parecido else ""
        return [f"{ruta}: el filtro '{nombre}' no existe.{pista}"]
    parametros = {k: v for k, v in especificacion.items() if k != "filtro"}
    return _preparar_parametros(nombre, parametros, ruta)[1]


def _aplicar(df: pd.DataFrame, nodo: dict) -> pd.DataFrame:
    """Aplica un nodo de la especificación (ya validada)."""
    if "y" in nodo:
        for hijo in nodo["y"]:
            df = _aplicar(df, hijo)
        return df
    if "o" in nodo:
        indices = reduce(lambda a, b: a.union(b), (_aplicar(df, h).index for h in nodo["o"]))
        return df[df.index.isin(indices)]
    if "no" in nodo:
        return df[~df.index.isin(_aplicar(df, nodo["no"]).index)]
    nombre = nodo["filtro"]
    parametros, _ = _preparar_parametros(
        nombre, {k: v for k, v in nodo.items() if k != "filtro"}, ""
    )
    return FILTROS[nombre](df, **parametros)


def aplicar_filtro(df: pd.DataFrame, especificacion: dict) -> pd.DataFrame:
    """Aplica un filtro complejo descrito como diccionario JSON.

    Cuándo usarla: para cualquier selección de datos que deba poder repetirse
    exactamente. La especificación queda guardada en `attrs["filtro"]`.

    Args:
        df: Datos de brotes (índice sin etiquetas repetidas).
        especificacion: Combinación de filtros con "y", "o" y "no" (ver el
            docstring del módulo). Los nombres de filtro disponibles están en
            `FILTROS`.

    Returns:
        Filas que cumplen el filtro, en el orden original.

    Raises:
        ValueError: si la especificación no es válida (con todos los errores)
            o si el índice tiene etiquetas repetidas.
    """
    errores = validar_especificacion(especificacion)
    if errores:
        raise ValueError("Especificación de filtro no válida:\n" + "\n".join(errores))
    if not df.index.is_unique:
        raise ValueError("El índice tiene etiquetas repetidas: usa df.reset_index(drop=True).")
    resultado = _aplicar(df, especificacion)
    resultado.attrs = {**df.attrs, "filtro": especificacion}
    return resultado
