"""Datos compartidos por los tests: la muestra de 3.070 filas de WAHIS."""

from pathlib import Path

import pytest

RUTA_MUESTRA = Path(__file__).parent / "fixtures" / "infur_muestra.csv"


@pytest.fixture(scope="session")
def ruta_muestra() -> Path:
    return RUTA_MUESTRA
