"""Datos compartidos por los tests: la muestra de 3.062 filas de WAHIS.

Los DataFrames de sesión no deben modificarse dentro de un test: usa `.copy()`.
"""

from pathlib import Path

import pandas as pd
import pytest

from epitools.io import leer_wahis
from epitools.limpieza import limpiar_wahis

RUTA_MUESTRA = Path(__file__).parent / "fixtures" / "infur_muestra.csv"


@pytest.fixture(scope="session")
def ruta_muestra() -> Path:
    return RUTA_MUESTRA


@pytest.fixture(scope="session")
def df_muestra() -> pd.DataFrame:
    return leer_wahis(RUTA_MUESTRA)


@pytest.fixture(scope="session")
def df_limpio(df_muestra) -> pd.DataFrame:
    return limpiar_wahis(df_muestra)
