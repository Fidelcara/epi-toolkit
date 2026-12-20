import numpy as np
import pandas as pd
import pytest

from epitools.limpieza import consolidar_brote, consolidar_brote_especie, limpiar_wahis


def test_limpiar_no_cambia_filas_ni_columnas_originales(df_muestra, df_limpio):
    assert len(df_limpio) == len(df_muestra)
    originales = [c for c in df_muestra.columns if c != "wild_type"]
    pd.testing.assert_frame_equal(df_limpio[originales], df_muestra[originales])


def test_limpiar_normaliza_y_clasifica(df_limpio):
    assert set(df_limpio["wild_type"].dropna()) <= {"wild", "captive", "feral"}
    assert "sin_clasificar" not in set(df_limpio["motivo_normalizado"])
    cobertura = (df_limpio["grupo_especie"] != "sin_clasificar").mean()
    assert cobertura >= 0.95
    jabali = df_limpio.loc[df_limpio["species"] == "Sus scrofa", "grupo_especie"]
    assert (jabali == "jabali").all()


def test_banderas(df_limpio):
    esperada = df_limpio["cases"] > df_limpio["susceptible"]
    assert df_limpio["flag_casos_mayor_susceptibles"].equals(esperada)
    assert df_limpio["flag_casos_mayor_susceptibles"].sum() > 0  # la muestra incluye casos
    assert df_limpio["flag_localizacion_aproximada"].equals(df_limpio["location_approx"])


def test_especie_desconocida_avisa(df_muestra):
    df = df_muestra.head(3).copy()
    df.loc[0, "species"] = "Especie inventada"
    with pytest.warns(UserWarning, match="Especie inventada"):
        limpio = limpiar_wahis(df)
    assert limpio.loc[0, "grupo_especie"] == "sin_clasificar"


@pytest.fixture
def dos_informes(df_muestra):
    """Un brote-especie inventado con dos informes de seguimiento."""
    base = df_muestra.iloc[[0, 0]].copy().reset_index(drop=True)
    base["outbreak_id"] = "999"
    base["species"] = "Cattle"
    base["reporting_date"] = pd.to_datetime(["2024-01-10", "2024-02-10"])
    base["report_number"] = [1, 2]
    base["susceptible"] = [100.0, np.nan]
    base["cases"] = [10.0, 5.0]
    base["dead"] = [2.0, np.nan]
    base["outbreak_end_date"] = [pd.NaT, pd.Timestamp("2024-03-01")]
    return base


def test_politica_suma(dos_informes):
    r = consolidar_brote_especie(dos_informes, "suma")
    assert len(r) == 1
    fila = r.iloc[0]
    assert (fila.susceptible, fila.cases, fila.dead) == (100.0, 15.0, 2.0)
    assert fila.outbreak_end_date == pd.Timestamp("2024-03-01")
    assert fila.n_informes == 2
    assert fila.primera_fecha_informe == pd.Timestamp("2024-01-10")
    assert r.attrs["consolidacion"] == "suma"


def test_politica_ultimo_informe(dos_informes):
    fila = consolidar_brote_especie(dos_informes, "ultimo_informe").iloc[0]
    # Último valor no vacío de cada recuento
    assert (fila.susceptible, fila.cases, fila.dead) == (100.0, 5.0, 2.0)
    assert fila.reporting_date == pd.Timestamp("2024-02-10")


def test_consolidar_muestra(df_limpio):
    r = consolidar_brote_especie(df_limpio)
    assert not r.duplicated(["outbreak_id", "species"]).any()
    # Con la política "suma" el total de casos no cambia
    assert r["cases"].sum() == pytest.approx(df_limpio["cases"].sum())
    assert r["n_informes"].sum() == len(df_limpio)
    # Aplicarla dos veces no cambia el resultado
    dos_veces = consolidar_brote_especie(r)
    pd.testing.assert_frame_equal(
        dos_veces.sort_values(["outbreak_id", "species"]).reset_index(drop=True),
        r.sort_values(["outbreak_id", "species"]).reset_index(drop=True),
    )


def test_consolidar_brote(df_limpio):
    r = consolidar_brote(df_limpio)
    assert r["outbreak_id"].is_unique
    assert r["outbreak_id"].nunique() == df_limpio["outbreak_id"].nunique()
    assert r["cases"].sum() == pytest.approx(df_limpio["cases"].sum())
    assert (r["n_brotes"] == r["n_outbreaks_cluster"]).all()
    multiespecie = r[r["n_especies"] > 1].iloc[0]
    assert "; " in multiespecie["especies"]
