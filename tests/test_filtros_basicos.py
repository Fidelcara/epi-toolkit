import pandas as pd
import pytest

from epitools import filtros as f


def test_por_enfermedad_contiene_sin_tildes_en_tres_idiomas(df_muestra):
    esperado = df_muestra["disease_eng"].str.contains("African swine fever")
    assert len(f.por_enfermedad(df_muestra, "african SWINE fever")) == esperado.sum()
    # En español, con y sin tilde
    assert len(f.por_enfermedad(df_muestra, "peste porcina africana")) == esperado.sum()


def test_por_enfermedad_exacta_e_identificador(df_muestra):
    nombre = df_muestra["disease_eng"].iloc[0]
    exacta = f.por_enfermedad(df_muestra, nombre, coincidencia="exacta")
    assert (exacta["disease_eng"] == nombre).all()
    ident = int(df_muestra["disease_id"].iloc[0])
    assert (f.por_enfermedad(df_muestra, ident)["disease_id"] == ident).all()


def test_valor_inexistente_vacio_y_sugerencia(df_muestra):
    with pytest.warns(UserWarning, match="Quisiste decir 'African swine fever"):
        vacio = f.por_enfermedad(df_muestra, "African swine fevr virus", coincidencia="exacta")
    assert vacio.empty
    with pytest.warns(UserWarning, match="Quisiste decir 'ESP'"):
        assert f.por_territorio(df_muestra, iso="ESPP").empty


def test_por_serotipo(df_muestra):
    r = f.por_serotipo(df_muestra, ["h5n1", "H5N8"])
    assert set(r["sero_sub_genotype_eng"]) == {"H5N1", "H5N8"}
    assert len(r) == df_muestra["sero_sub_genotype_eng"].isin(["H5N1", "H5N8"]).sum()


def test_por_territorio(df_muestra):
    r = f.por_territorio(df_muestra, iso=["ESP", "POL"])
    assert len(r) == df_muestra["iso_code"].isin(["ESP", "POL"]).sum()
    r = f.por_territorio(df_muestra, region="europe", iso="ESP")
    assert set(r["iso_code"]) == {"ESP"}
    with pytest.raises(ValueError):
        f.por_territorio(df_muestra)


def test_por_fechas_intervalo_cerrado(df_muestra):
    r = f.por_fechas(df_muestra, desde="2024-01-01", hasta="2024-12-31")
    fechas = df_muestra["outbreak_start_date"]
    assert len(r) == fechas.between("2024-01-01", "2024-12-31").sum()
    # El límite superior incluye ese día
    dia = df_muestra["outbreak_start_date"].iloc[0]
    assert dia in set(f.por_fechas(df_muestra, hasta=dia)["outbreak_start_date"])


def test_por_fechas_avisa_de_fechas_vacias(df_muestra):
    df = df_muestra.copy()
    df.loc[:9, "reporting_date"] = pd.NaT
    with pytest.warns(UserWarning, match="10 filas sin fecha"):
        r = f.por_fechas(df, desde="2000-01-01", campo="reporting_date")
    assert len(r) == len(df) - 10


def test_por_especie_y_grupo(df_limpio):
    assert set(f.por_especie(df_limpio, especies="cattle")["species"]) == {"Cattle"}
    jabali = f.por_especie(df_limpio, grupos="jabali")
    assert set(jabali["species"]) >= {"Sus scrofa"}
    assert len(jabali) == (df_limpio["grupo_especie"] == "jabali").sum()


def test_por_silvestre(df_limpio):
    assert f.por_silvestre(df_limpio, True)["is_wild"].all()
    assert not f.por_silvestre(df_limpio, False)["is_wild"].any()
    cautivos = f.por_silvestre(df_limpio, True, tipo="captive")
    assert set(cautivos["wild_type"]) == {"captive"}


def test_por_unidad_epi_y_tipo_informe(df_limpio):
    assert set(f.por_unidad_epi(df_limpio, ["farm", "backyard"])["epi_unit"]) == {
        "Farm",
        "Backyard",
    }
    acuaticos = f.por_tipo_informe(df_limpio, terra_aqua="Aquatic")
    assert len(acuaticos) == (df_limpio["terra_aqua"] == "Aquatic").sum()
    pais = f.por_tipo_informe(df_limpio, motivos="primera_aparicion_pais")
    assert (pais["reason_for_notification"] == "First occ in country").all()


def test_por_umbral(df_muestra):
    with pytest.warns(UserWarning, match="sin valor"):
        r = f.por_umbral(df_muestra, "cases", minimo=10, maximo=100)
    assert r["cases"].between(10, 100).all()
    assert len(r) == df_muestra["cases"].between(10, 100).sum()


def test_excluir_localizacion_aproximada(df_muestra):
    r = f.excluir_localizacion_aproximada(df_muestra)
    assert len(r) == (~df_muestra["location_approx"]).sum()


def test_los_filtros_no_modifican_la_entrada(df_muestra):
    copia = df_muestra.copy()
    f.por_territorio(df_muestra, iso="ESP")
    pd.testing.assert_frame_equal(df_muestra, copia)
