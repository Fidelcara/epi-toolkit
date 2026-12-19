import geopandas as gpd
import pandas as pd
import pytest
from pyproj import Geod
from shapely.geometry import box

from epitools import filtros as f
from epitools.io import a_geodataframe

ESPEC = {
    "y": [
        {"filtro": "por_enfermedad", "enfermedad": "African swine fever"},
        {
            "o": [
                {"filtro": "por_territorio", "iso": ["POL", "DEU"]},
                {"filtro": "por_territorio", "region": ["Africa"]},
            ]
        },
        {"no": {"filtro": "por_silvestre", "silvestre": True}},
    ]
}


def test_especificacion_equivale_a_encadenar(df_limpio):
    r = f.aplicar_filtro(df_limpio, ESPEC)
    a_mano = f.por_enfermedad(df_limpio, "African swine fever")
    a_mano = a_mano[a_mano["iso_code"].isin(["POL", "DEU"]) | (a_mano["region"] == "Africa")]
    a_mano = a_mano[~a_mano["is_wild"]]
    pd.testing.assert_frame_equal(r, a_mano)
    assert r.attrs["filtro"] == ESPEC
    assert len(r) > 0


def test_errores_legibles():
    errores = f.validar_especificacion(
        {"y": [{"filtro": "por_teritorio", "iso": "ESP"}, {"filtro": "por_fechas", "desd": 1}]}
    )
    assert any("por_teritorio' no existe" in e and "por_territorio" in e for e in errores)
    assert any("no tiene el parámetro 'desd'" in e for e in errores)
    tipo = f.validar_especificacion({"filtro": "por_radio", "lon": 1, "lat": 2, "radio_km": "x"})
    assert any("radio_km" in e for e in tipo)
    falta = f.validar_especificacion({"filtro": "por_radio", "lon": 1, "lat": 2})
    assert any("faltan parámetros obligatorios" in e for e in falta)
    assert f.validar_especificacion({"y": []}) != []
    assert f.validar_especificacion({"filtro": "por_umbral", "campo": "casos", "minimo": 1})


def test_aplicar_filtro_invalido_lanza_error(df_muestra):
    with pytest.raises(ValueError, match="no existe"):
        f.aplicar_filtro(df_muestra, {"filtro": "inventado"})


def test_parametros_se_convierten_de_texto(df_muestra):
    # Un modelo de lenguaje puede mandar números como texto
    espec = {"filtro": "por_umbral", "campo": "cases", "minimo": "10"}
    with pytest.warns(UserWarning):
        r = f.aplicar_filtro(df_muestra, espec)
    assert (r["cases"] >= 10).all()


# --- Filtros espaciales -------------------------------------------------------------

GEOD = Geod(ellps="WGS84")


def _puntos(lon0, lat0, distancias_km):
    """Puntos al norte de (lon0, lat0) a las distancias indicadas."""
    filas = []
    for i, d in enumerate(distancias_km):
        lon, lat, _ = GEOD.fwd(lon0, lat0, 0, d * 1000)
        filas.append({"outbreak_id": str(i), "longitude": lon, "latitude": lat})
    return pd.DataFrame(filas)


def test_por_radio_limite_9_9_y_10_1_km():
    df = _puntos(-3.7, 40.4, [0, 9.9, 10.1, 50])
    r = f.por_radio(df, -3.7, 40.4, 10)
    assert list(r["outbreak_id"]) == ["0", "1"]


def test_por_caja_y_antimeridiano():
    df = pd.DataFrame({"longitude": [-179.5, 179.5, 0.0], "latitude": [10.0, 10.0, 10.0]})
    assert len(f.por_caja(df, -10, 0, 10, 20)) == 1
    assert len(f.por_caja(df, 179, 0, -179, 20)) == 2  # cruza los 180°


def test_por_poligono_reproyecta(df_muestra, tmp_path):
    espana = gpd.GeoDataFrame(geometry=[box(-9.5, 36.0, 3.5, 43.8)], crs="EPSG:4326")
    r = f.por_poligono(df_muestra, espana.to_crs("EPSG:3035"))
    esperado = f.por_caja(df_muestra, -9.5, 36.0, 3.5, 43.8)
    assert set(r.index) == set(esperado.index)
    ruta = tmp_path / "zona.gpkg"
    espana.to_file(ruta)
    assert set(f.por_poligono(df_muestra, str(ruta)).index) == set(esperado.index)


def test_filtros_espaciales_conservan_geodataframe(df_muestra):
    gdf = a_geodataframe(df_muestra)
    r = f.por_radio(gdf, 21.0, 52.2, 300)
    assert isinstance(r, gpd.GeoDataFrame)


# --- Filtros temporales -------------------------------------------------------------


def _brotes_con_fechas():
    return pd.DataFrame(
        {
            "outbreak_start_date": pd.to_datetime(["2024-01-01", "2024-01-10", "2024-02-01"]),
            "outbreak_end_date": pd.to_datetime(["2024-01-10", None, "2024-02-05"]),
        }
    )


def test_activos_en_fecha_limites():
    df = _brotes_con_fechas()
    assert list(f.activos_en_fecha(df, "2024-01-10").index) == [0, 1]  # el día de fin cuenta
    assert list(f.activos_en_fecha(df, "2024-01-01").index) == [0]  # el día de inicio cuenta
    assert list(f.activos_en_fecha(df, "2024-03-01").index) == [1]  # sin fin: sigue activo


def test_ventana_movil_y_temporada():
    df = _brotes_con_fechas()
    assert list(f.ventana_movil(df, "2024-01-10", dias=10).index) == [0, 1]
    assert list(f.ventana_movil(df, "2024-01-10", dias=9).index) == [1]
    assert list(f.por_temporada(df, [2]).index) == [2]


def test_primeras_apariciones(df_limpio):
    r = f.primeras_apariciones(df_limpio)
    assert len(r) > 0
    assert set(r["reason_for_notification"]) <= {
        "First occ in country",
        "First occ in zone",
        "New strain in countr",
        "New strain in zone",
    }
