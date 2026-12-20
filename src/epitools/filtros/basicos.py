"""Filtros básicos sobre la tabla de brotes.

Todos reciben un DataFrame (o GeoDataFrame) y devuelven las filas que cumplen
la condición, sin modificar la entrada. Las comparaciones de texto no
distinguen mayúsculas ni tildes. Si un valor buscado no existe, se avisa con
los valores más parecidos.
"""

import difflib
import unicodedata
import warnings
from datetime import date
from typing import Literal

import pandas as pd

CampoFecha = Literal[
    "outbreak_start_date", "reporting_date", "event_start_date", "event_confirmation_date"
]
CampoRecuento = Literal[
    "susceptible", "cases", "dead", "killed_disposed", "slaughtered", "vaccinated"
]


def normalizar_texto(texto: object) -> str:
    """Pasa un texto a minúsculas y sin tildes, para comparar."""
    sin_tildes = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return sin_tildes.lower().strip()


def _sugerencias(valor: object, disponibles: list[str]) -> str:
    """Texto con los valores disponibles más parecidos a `valor`."""
    normalizados = {normalizar_texto(v): v for v in disponibles}
    parecidos = difflib.get_close_matches(normalizar_texto(valor), list(normalizados), n=3)
    if not parecidos:
        return ""
    return " ¿Quisiste decir " + " o ".join(f"'{normalizados[p]}'" for p in parecidos) + "?"


def filtrar_valores(df: pd.DataFrame, columna: str, valores: str | list[str]) -> pd.DataFrame:
    """Filas cuyo valor en `columna` coincide con alguno de `valores`.

    La comparación no distingue mayúsculas ni tildes. Avisa de cada valor
    buscado que no aparece en la columna (salvo si la tabla ya llega vacía).
    """
    valores = [valores] if isinstance(valores, str) else list(valores)
    if df.empty:  # un filtro anterior ya lo vació: avisar aquí confundiría
        return df
    buscados = {normalizar_texto(v) for v in valores}
    unicos = [str(u) for u in df[columna].dropna().unique()]
    encontrados = {normalizar_texto(u) for u in unicos}
    for valor in valores:
        if normalizar_texto(valor) not in encontrados:
            warnings.warn(
                f"'{valor}' no aparece en '{columna}'.{_sugerencias(valor, unicos)}", stacklevel=3
            )
    coincidentes = [u for u in unicos if normalizar_texto(u) in buscados]
    return df[df[columna].isin(coincidentes)]


def por_enfermedad(
    df: pd.DataFrame,
    enfermedad: str | int,
    coincidencia: Literal["exacta", "contiene"] = "contiene",
) -> pd.DataFrame:
    """Filtra por enfermedad, por su identificador o por su nombre.

    Busca el nombre en inglés, francés y español. Con `coincidencia="contiene"`
    basta con una parte del nombre: "influenza" devuelve todas las influenzas
    aviares (de corral y no de corral).

    Args:
        df: Datos de brotes.
        enfermedad: `disease_id` (número) o texto del nombre.
        coincidencia: `"contiene"` (parte del nombre) o `"exacta"` (nombre completo).

    Returns:
        Filas de esa enfermedad.
    """
    if isinstance(enfermedad, int) or str(enfermedad).isdigit():
        resultado = df[df["disease_id"] == int(enfermedad)]
        if resultado.empty:
            warnings.warn(f"No hay brotes con disease_id = {enfermedad}.", stacklevel=2)
        return resultado

    buscado = normalizar_texto(enfermedad)
    mascara = pd.Series(False, index=df.index)
    nombres: list[str] = []
    for col in [c for c in ("disease_eng", "disease_fr", "disease_esp") if c in df]:
        unicos = [str(u) for u in df[col].dropna().unique()]
        nombres += unicos
        if coincidencia == "exacta":
            elegidos = [u for u in unicos if normalizar_texto(u) == buscado]
        else:
            elegidos = [u for u in unicos if buscado in normalizar_texto(u)]
        mascara |= df[col].isin(elegidos)
    if not mascara.any():
        warnings.warn(
            f"Ninguna enfermedad coincide con '{enfermedad}'.{_sugerencias(enfermedad, nombres)}",
            stacklevel=2,
        )
    return df[mascara]


def por_serotipo(df: pd.DataFrame, serotipos: str | list[str]) -> pd.DataFrame:
    """Filtra por serotipo, subtipo o genotipo (`sero_sub_genotype_eng`): H5N1, O, SAT 2, 8...

    Args:
        df: Datos de brotes.
        serotipos: Uno o varios serotipos.

    Returns:
        Filas de esos serotipos. Las filas sin serotipo notificado quedan fuera.
    """
    return filtrar_valores(df, "sero_sub_genotype_eng", serotipos)


def por_territorio(
    df: pd.DataFrame,
    iso: str | list[str] | None = None,
    region: str | list[str] | None = None,
    nivel1: str | list[str] | None = None,
) -> pd.DataFrame:
    """Filtra por país (código ISO3), región WOAH o división administrativa de nivel 1.

    Si se indican varios criterios, se deben cumplir todos.

    Args:
        df: Datos de brotes.
        iso: Códigos ISO3 de país (`ESP`, `PRT`...).
        region: Regiones WOAH (`Europe`, `Africa`, `Americas`, `Asia and the Pacific`,
            `Middle East`).
        nivel1: Nombres (`level1_name`) de la división de nivel 1 (provincia, estado...).

    Returns:
        Filas de esos territorios.
    """
    if iso is None and region is None and nivel1 is None:
        raise ValueError("Indica al menos uno de: iso, region o nivel1.")
    resultado = df
    for columna, valores in [("iso_code", iso), ("region", region), ("level1_name", nivel1)]:
        if valores is not None:
            resultado = filtrar_valores(resultado, columna, valores)
    return resultado


def por_fechas(
    df: pd.DataFrame,
    desde: date | str | None = None,
    hasta: date | str | None = None,
    campo: CampoFecha = "outbreak_start_date",
) -> pd.DataFrame:
    """Filtra por un intervalo de fechas cerrado [desde, hasta].

    Args:
        df: Datos de brotes.
        desde: Primera fecha incluida (`"2024-01-01"`). Sin límite si es None.
        hasta: Última fecha incluida (`"2024-12-31"`). Sin límite si es None.
        campo: Fecha que se usa: inicio del brote (por defecto), fecha del
            informe, inicio o confirmación del evento.

    Returns:
        Filas dentro del intervalo. Las filas sin fecha en `campo` quedan
        fuera y se avisa de cuántas son.
    """
    if desde is None and hasta is None:
        raise ValueError("Indica al menos 'desde' o 'hasta'.")
    fechas = df[campo]
    sin_fecha = int(fechas.isna().sum())
    if sin_fecha:
        warnings.warn(f"{sin_fecha} filas sin fecha en '{campo}' quedan fuera.", stacklevel=2)
    mascara = fechas.notna()
    if desde is not None:
        mascara &= fechas >= pd.Timestamp(desde)
    if hasta is not None:
        mascara &= fechas <= pd.Timestamp(hasta)
    return df[mascara]


def por_especie(
    df: pd.DataFrame,
    especies: str | list[str] | None = None,
    grupos: str | list[str] | None = None,
) -> pd.DataFrame:
    """Filtra por especie (`species`) o por grupo de especie (`grupo_especie`).

    Los grupos (porcino_domestico, jabali, aves_corral, aves_silvestres,
    bovino, ovino_caprino, equidos, abejas...) los añade `limpiar_wahis`.

    Args:
        df: Datos de brotes.
        especies: Nombres de especie tal como aparecen en WAHIS (`Cattle`, `Sus scrofa`).
        grupos: Grupos de especie de `referencias/especies.csv`.

    Returns:
        Filas de esas especies o grupos.
    """
    if especies is None and grupos is None:
        raise ValueError("Indica 'especies' o 'grupos'.")
    resultado = df
    if especies is not None:
        resultado = filtrar_valores(resultado, "species", especies)
    if grupos is not None:
        if "grupo_especie" not in df:
            raise KeyError("Falta 'grupo_especie': aplica antes limpiar_wahis().")
        resultado = filtrar_valores(resultado, "grupo_especie", grupos)
    return resultado


def por_silvestre(
    df: pd.DataFrame, silvestre: bool, tipo: str | list[str] | None = None
) -> pd.DataFrame:
    """Filtra animales silvestres o domésticos (`is_wild`).

    Args:
        df: Datos de brotes.
        silvestre: True para silvestres, False para domésticos.
        tipo: Solo con silvestres: `wild`, `captive` o `feral` (`wild_type`).

    Returns:
        Filas que cumplen la condición.
    """
    resultado = df[df["is_wild"] == silvestre]
    if tipo is not None:
        resultado = filtrar_valores(resultado, "wild_type", tipo)
    return resultado


def por_unidad_epi(df: pd.DataFrame, unidades: str | list[str]) -> pd.DataFrame:
    """Filtra por unidad epidemiológica (`epi_unit`): Farm, Backyard, Village, Forest...

    Args:
        df: Datos de brotes.
        unidades: Una o varias unidades.

    Returns:
        Filas de esas unidades epidemiológicas.
    """
    return filtrar_valores(df, "epi_unit", unidades)


def por_tipo_informe(
    df: pd.DataFrame,
    terra_aqua: Literal["Terrestrial", "Aquatic"] | None = None,
    in_fur: Literal["IN", "FUR"] | None = None,
    motivos: str | list[str] | None = None,
) -> pd.DataFrame:
    """Filtra por tipo de animal (terrestre o acuático), tipo de informe o motivo.

    Args:
        df: Datos de brotes.
        terra_aqua: `"Terrestrial"` o `"Aquatic"`.
        in_fur: `"IN"` (notificación inmediata) o `"FUR"` (informe de seguimiento).
        motivos: Valores de `motivo_normalizado` (`primera_aparicion_pais`,
            `recurrencia_enfermedad`...); requiere `limpiar_wahis`.

    Returns:
        Filas que cumplen todos los criterios indicados.
    """
    if terra_aqua is None and in_fur is None and motivos is None:
        raise ValueError("Indica al menos uno de: terra_aqua, in_fur o motivos.")
    resultado = df
    if terra_aqua is not None:
        resultado = filtrar_valores(resultado, "terra_aqua", terra_aqua)
    if in_fur is not None:
        resultado = filtrar_valores(resultado, "in_fur", in_fur)
    if motivos is not None:
        if "motivo_normalizado" not in df:
            raise KeyError("Falta 'motivo_normalizado': aplica antes limpiar_wahis().")
        resultado = filtrar_valores(resultado, "motivo_normalizado", motivos)
    return resultado


def por_umbral(
    df: pd.DataFrame,
    campo: CampoRecuento,
    minimo: float | None = None,
    maximo: float | None = None,
) -> pd.DataFrame:
    """Filtra por un rango de valores de un recuento (ambos extremos incluidos).

    Args:
        df: Datos de brotes.
        campo: Recuento: susceptible, cases, dead, killed_disposed, slaughtered o vaccinated.
        minimo: Valor mínimo incluido. Sin límite si es None.
        maximo: Valor máximo incluido. Sin límite si es None.

    Returns:
        Filas dentro del rango. Las filas sin valor en `campo` quedan fuera y
        se avisa de cuántas son.
    """
    if minimo is None and maximo is None:
        raise ValueError("Indica al menos 'minimo' o 'maximo'.")
    valores = df[campo]
    vacios = int(valores.isna().sum())
    if vacios:
        warnings.warn(f"{vacios} filas sin valor en '{campo}' quedan fuera.", stacklevel=2)
    mascara = valores.notna()
    if minimo is not None:
        mascara &= valores >= minimo
    if maximo is not None:
        mascara &= valores <= maximo
    return df[mascara]


def excluir_localizacion_aproximada(df: pd.DataFrame) -> pd.DataFrame:
    """Quita las filas con localización aproximada (`location_approx`).

    Cuándo usarla: antes de análisis espaciales finos (distancias, densidades,
    clusters), porque esas coordenadas son centroides administrativos.

    Returns:
        Filas con localización exacta.
    """
    return df[~df["location_approx"]]
