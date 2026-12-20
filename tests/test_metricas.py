import numpy as np
import pandas as pd
import pytest
from statsmodels.stats.proportion import proportion_confint

from epitools import metricas as m


@pytest.fixture(scope="module")
def animales(df_limpio):
    """Filas con recuentos en animales (evita el aviso de unidades mezcladas)."""
    return df_limpio[df_limpio["quantitative_unit"] == "Animal"]


def _valor(resumen, estadistico):
    return resumen.loc[resumen["estadistico"] == estadistico, "valor"].iloc[0]


def test_resumen_numerico_coincide_con_describe(df_muestra):
    r = m.resumen_campo(df_muestra, "cases")
    d = df_muestra["cases"].describe()
    assert _valor(r, "n") == d["count"]
    assert _valor(r, "media") == pytest.approx(d["mean"])
    assert _valor(r, "desviacion_tipica") == pytest.approx(d["std"])
    assert _valor(r, "mediana") == pytest.approx(d["50%"])
    assert _valor(r, "vacios") == df_muestra["cases"].isna().sum()


def test_resumen_categorico_coincide_con_value_counts(df_muestra):
    r = m.resumen_campo(df_muestra, "species")
    vc = df_muestra["species"].value_counts()
    assert _valor(r, vc.index[0]) == vc.iloc[0]
    assert _valor(r, "otros") == vc.iloc[20:].sum()  # más de 20 especies
    assert r["valor"].sum() == len(df_muestra)  # top 20 + otros + vacíos = todas las filas
    assert r.attrs["valores_distintos"] == len(vc)


def test_resumen_fecha(df_muestra):
    r = m.resumen_campo(df_muestra, "outbreak_start_date")
    assert _valor(r, "minimo") == df_muestra["outbreak_start_date"].min()
    anio = df_muestra["outbreak_start_date"].dt.year
    assert _valor(r, "año 2024") == (anio == 2024).sum()


def test_completitud(df_muestra):
    c = m.completitud(df_muestra).set_index("columna")
    assert c.loc["susceptible", "pct_vacio"] == pytest.approx(
        df_muestra["susceptible"].isna().mean() * 100
    )
    por = m.completitud(df_muestra, por="region").set_index("columna")
    europa = df_muestra[df_muestra["region"] == "Europe"]
    assert por.loc["cases", "Europe"] == pytest.approx(europa["cases"].isna().mean() * 100)


def test_recuentos_pondera_clusters(animales):
    unicos = animales.drop_duplicates("outbreak_id")
    total = m.recuentos(animales)
    assert total.loc[0, "brotes"] == unicos["n_outbreaks_cluster"].sum()
    sin_ponderar = m.recuentos(animales, ponderar_cluster=False)
    assert sin_ponderar.loc[0, "brotes"] == animales["outbreak_id"].nunique()
    assert total.loc[0, "casos"] == pytest.approx(animales["cases"].sum())


def test_recuentos_separa_unidades(df_limpio):
    with pytest.warns(UserWarning, match="varias unidades"):
        r = m.recuentos(df_limpio, por=["region"])
    assert "quantitative_unit" in r.columns
    colmenas = r[r["quantitative_unit"] == "Hives"]
    esperado = df_limpio.loc[df_limpio["quantitative_unit"] == "Hives", "cases"].sum()
    assert colmenas["casos"].sum() == pytest.approx(esperado)


def test_tasas_ejemplo_12_de_340():
    df = pd.DataFrame(
        {
            "quantitative_unit": ["Animal", "Animal", "Hives"],
            "susceptible": [340.0, 10.0, 5.0],
            "cases": [12.0, 20.0, 1.0],  # la segunda fila tiene más casos que susceptibles
            "dead": [3.0, np.nan, 0.0],
        }
    )
    r = m.tasas(df).set_index("tasa")
    assert r.loc["morbilidad", "valor"] == pytest.approx(12 / 340)
    assert round(r.loc["morbilidad", "valor"], 4) == 0.0353
    inf, sup = proportion_confint(12, 340, alpha=0.05, method="wilson")
    assert (r.loc["morbilidad", "ic_inf"], r.loc["morbilidad", "ic_sup"]) == pytest.approx(
        (inf, sup)
    )
    assert r.loc["letalidad", "valor"] == pytest.approx(3 / 12)
    assert r.attrs["excluidas"]["morbilidad"] == 1
    assert r.attrs["filas_otras_unidades"] == 1


def test_tasas_por_grupo(animales):
    r = m.tasas(animales, por=["grupo_especie"])
    assert {"grupo_especie", "tasa", "valor", "ic_inf", "ic_sup"} <= set(r.columns)
    assert (r["ic_inf"] <= r["valor"]).all() and (r["valor"] <= r["ic_sup"]).all()


def _brotes_tiempos():
    return pd.DataFrame(
        {
            "outbreak_id": ["a", "a", "b", "c"],
            "epi_event_id": [1, 1, 1, 2],
            "outbreak_start_date": pd.to_datetime(
                ["2024-01-01"] * 2 + ["2024-01-05", "2024-02-01"]
            ),
            "outbreak_end_date": pd.to_datetime([None, "2024-01-11", None, "2024-01-20"]),
            "reporting_date": pd.to_datetime(
                ["2024-01-04", "2024-01-20", "2024-01-06", "2024-02-03"]
            ),
            "event_start_date": pd.to_datetime(["2024-01-01"] * 3 + ["2024-02-01"]),
            "event_confirmation_date": pd.to_datetime(["2024-01-03"] * 3 + ["2024-02-11"]),
        }
    )


def test_valores_tiempo():
    df = _brotes_tiempos()
    dur = m.valores_tiempo(df, "duracion").set_index("outbreak_id")["dias"]
    assert dur["a"] == 10  # fin tomado del informe que lo notifica
    assert np.isnan(dur["b"])  # sin fecha de fin
    assert dur["c"] == -12  # fecha incoherente
    ret = m.valores_tiempo(df, "retraso_notificacion").set_index("outbreak_id")["dias"]
    assert ret["a"] == 3  # primer informe, no el último
    conf = m.valores_tiempo(df, "retraso_confirmacion").set_index("epi_event_id")["dias"]
    assert list(conf) == [2, 10]


def test_tiempos_excluye_negativos_y_cuenta_vacios():
    with pytest.warns(UserWarning, match="negativos"):
        r = m.tiempos(_brotes_tiempos(), medidas=["duracion"])
    fila = r.iloc[0]
    assert (fila.n, fila.n_vacios, fila.n_negativos, fila.mediana) == (1, 1, 1, 10)


def test_serie_temporal_suma_igual_a_recuentos(animales):
    total = m.recuentos(animales).loc[0, "brotes"]
    for frecuencia in ["W", "M", "Y"]:
        assert m.serie_temporal(animales, frecuencia)["brotes"].sum() == total


def test_serie_temporal_rellena_ceros_por_grupo(animales):
    s = m.serie_temporal(animales, "Y", por=["region"])
    anios = s["periodo"].dt.year
    assert s.groupby("region").size().nunique() == 1  # todas las regiones, todos los años
    assert anios.min() == animales["outbreak_start_date"].dt.year.min()
    assert (s["brotes"] == 0).any()
    por_region = m.recuentos(animales, por=["region"]).set_index("region")["brotes"]
    assert s.groupby("region")["brotes"].sum().equals(por_region.sort_index().rename("brotes"))
    assert s.attrs["fuente"] == animales.attrs["fuente"]  # la figura necesita la procedencia


def test_serie_temporal_sin_fechas_devuelve_tabla_vacia(animales):
    sin_fechas = animales.assign(outbreak_start_date=pd.NaT)
    s = m.serie_temporal(sin_fechas, por=["region"])
    assert s.empty and list(s.columns) == ["region", "periodo", "brotes"]
    assert s.attrs["fuente"] == animales.attrs["fuente"]
    assert m.estacionalidad(sin_fechas).empty


def test_estacionalidad(animales):
    e = m.estacionalidad(animales)
    assert e["mes"].between(1, 12).all()
    assert e["brotes"].sum() == m.serie_temporal(animales)["brotes"].sum()


def test_tabla_cruzada(animales):
    t = m.tabla_cruzada(animales, "region", "epi_unit")
    r = m.recuentos(animales, por=["region", "epi_unit"])
    assert t.to_numpy().sum() == r["brotes"].sum()
    casos = m.tabla_cruzada(animales, "region", "epi_unit", valor="casos")
    assert casos.to_numpy().sum() == pytest.approx(animales["cases"].sum())
