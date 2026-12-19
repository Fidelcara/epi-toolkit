"""Esquema común de los datos de brotes, validado con pandera.

Todas las herramientas de análisis trabajan sobre este esquema. Los
adaptadores de otras fuentes deben producir las mismas columnas.
"""

import pandas as pd
import pandera.pandas as pa
from pandera.errors import SchemaErrors

REGIONES = ["Europe", "Asia and the Pacific", "Americas", "Africa", "Middle East", "Other"]
NIVELES_NOTIFICACION = ["disease", "serotype/subtype/genotype", "strain"]
UNIDADES = ["Animal", "Hives", "Kilograms", "Tons"]

# Comprobación de tipo fecha (acepta cualquier resolución: ns, us...)
_ES_FECHA = pa.Check(pd.api.types.is_datetime64_any_dtype, element_wise=False, name="es_fecha")


def _fecha(nullable: bool = False) -> pa.Column:
    return pa.Column(checks=_ES_FECHA, nullable=nullable)


def _recuento() -> pa.Column:
    return pa.Column("float64", pa.Check.ge(0), nullable=True)


def _texto(valores: list[str] | None = None, nullable: bool = False) -> pa.Column:
    checks = pa.Check.isin(valores) if valores else None
    return pa.Column(checks=checks, nullable=nullable)


EsquemaWAHIS = pa.DataFrameSchema(
    {
        "epi_event_id": pa.Column("int64"),
        "disease_id": pa.Column("int64"),
        "reporting_level": _texto(NIVELES_NOTIFICACION),
        "sero_sub_genotype_eng": _texto(nullable=True),
        "disease_eng": _texto(),
        "iso_code": _texto(),
        "country": _texto(),
        "region": _texto(REGIONES),
        "reason_for_notification": _texto(),
        "event_start_date": _fecha(),
        "event_confirmation_date": _fecha(nullable=True),  # 5 vacías en la extracción completa
        "terra_aqua": _texto(["Terrestrial", "Aquatic"]),
        "report_id": pa.Column("int64"),
        "in_fur": _texto(["IN", "FUR"]),
        "report_number": pa.Column("int64"),
        "reporting_date": _fecha(),
        "outbreak_id": _texto(),
        "outbreak_start_date": _fecha(),
        "outbreak_end_date": _fecha(nullable=True),
        "is_cluster": pa.Column("bool"),
        "n_outbreaks_cluster": pa.Column("int64", pa.Check.ge(1)),
        "epi_unit": _texto(),
        "longitude": pa.Column("float64", pa.Check.in_range(-180, 180)),
        "latitude": pa.Column("float64", pa.Check.in_range(-90, 90)),
        "location_approx": pa.Column("bool"),
        "level1_name": _texto(nullable=True),
        "is_wild": pa.Column("bool"),
        "wild_type": _texto(nullable=True),
        "species": _texto(),
        "quantitative_unit": _texto(UNIDADES),
        "susceptible": _recuento(),
        "cases": _recuento(),
        "dead": _recuento(),
        "killed_disposed": _recuento(),
        "slaughtered": _recuento(),
        "vaccinated": _recuento(),
    },
    checks=[
        pa.Check(
            lambda df: (
                df["outbreak_end_date"].isna()
                | (df["outbreak_end_date"] >= df["outbreak_start_date"])
            ),
            name="fin_del_brote_no_anterior_al_inicio",
        )
    ],
    strict=False,  # se permiten columnas extra (las añadidas por la limpieza, por ejemplo)
)


def validar(df: pd.DataFrame, max_errores: int = 20) -> pd.DataFrame:
    """Valida los datos contra el esquema común y devuelve el mismo DataFrame.

    Cuándo usarla: justo después de leer o adaptar una fuente de datos.

    Args:
        df: Datos leídos con `leer_wahis` (o un adaptador equivalente).
        max_errores: Número máximo de errores que se muestran en el mensaje.

    Returns:
        El DataFrame de entrada, sin cambios, si cumple el esquema.

    Raises:
        ValueError: con un informe legible que nombra la columna, la
            comprobación y la fila de cada error.
    """
    try:
        EsquemaWAHIS.validate(df, lazy=True)
    except SchemaErrors as err:
        fallos = err.failure_cases
        lineas = [
            f"- columna '{f.column}', comprobación '{f.check}', "
            f"fila {f.index}: valor {f.failure_case}"
            for f in fallos.head(max_errores).itertuples()
        ]
        if len(fallos) > max_errores:
            lineas.append(f"... y {len(fallos) - max_errores} errores más")
        raise ValueError("Los datos no cumplen el esquema WAHIS:\n" + "\n".join(lineas)) from None
    return df
