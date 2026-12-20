"""Pruebas de rendimiento con el archivo completo de WAHIS (marcadas como lentas).

No se ejecutan por defecto. Para lanzarlas:

    EPITOOLS_DATOS_COMPLETOS=datos/infur_20261012.parquet pytest -m lento

Usa el parquet de `cachear_parquet`: leer el xlsx tarda minutos y superaría el
límite de la prueba de lectura.

Los límites de tiempo son unas cuatro veces lo medido en el entorno de
desarrollo con la extracción del 12-10-2026 (234.960 filas): detectan una
regresión grave, no las diferencias normales entre equipos.
"""

import os
import time

import pytest

from epitools import espacial, metricas
from epitools.filtros import por_enfermedad
from epitools.io import leer_wahis
from epitools.limpieza import consolidar_brote_especie, limpiar_wahis

RUTA = os.environ.get("EPITOOLS_DATOS_COMPLETOS")

pytestmark = [
    pytest.mark.lento,
    pytest.mark.skipif(RUTA is None, reason="Define EPITOOLS_DATOS_COMPLETOS"),
    pytest.mark.filterwarnings("ignore::UserWarning"),
]


def _cronometrar(funcion, *args, **opciones):
    """Resultado de la función y segundos que ha tardado."""
    inicio = time.perf_counter()
    resultado = funcion(*args, **opciones)
    return resultado, time.perf_counter() - inicio


@pytest.fixture(scope="module")
def completo():
    return limpiar_wahis(leer_wahis(RUTA))


@pytest.fixture(scope="module")
def ppa(completo):
    return por_enfermedad(completo, "African swine fever")


def test_lectura_y_limpieza():
    df, segundos = _cronometrar(lambda: limpiar_wahis(leer_wahis(RUTA)))
    assert len(df) > 0
    assert segundos < 120


def test_metricas_coinciden_entre_si(completo):
    con_fecha = completo.dropna(subset=["outbreak_start_date"])
    serie, segundos = _cronometrar(metricas.serie_temporal, con_fecha, "M")
    assert serie["brotes"].sum() == metricas.contar_brotes(con_fecha).iloc[0]
    assert segundos < 20


def test_consolidacion(completo):
    consolidado, segundos = _cronometrar(consolidar_brote_especie, completo)
    assert not consolidado.duplicated(["outbreak_id", "species"]).any()
    assert segundos < 60


def test_vecino_mas_cercano(completo):
    distancias, segundos = _cronometrar(espacial.vecino_mas_cercano, completo)
    assert (distancias.dropna() >= 0).all()
    assert segundos < 60


def test_clusters_y_knox_en_ppa(ppa):
    clusters, segundos = _cronometrar(
        espacial.clusters_dbscan, ppa, distancia_km=10, min_brotes=5, dias=30
    )
    assert segundos < 15
    resultado, segundos = _cronometrar(
        espacial.test_knox, ppa, distancia_km=10, dias=30, permutaciones=99
    )
    assert 0 < resultado["p"] <= 1
    assert segundos < 20


def test_densidad_nucleo_en_ppa(ppa):
    superficie, segundos = _cronometrar(
        espacial.densidad_nucleo, ppa, ancho_banda_km=25, resolucion_km=5
    )
    assert superficie.integral() == pytest.approx(superficie.n_brotes, rel=0.05)
    assert segundos < 10
