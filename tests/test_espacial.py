import json

import matplotlib

matplotlib.use("Agg")  # sin pantalla

import geopandas as gpd  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pytest  # noqa: E402
from pyproj import Geod, Transformer  # noqa: E402
from shapely.geometry import box  # noqa: E402

from epitools import espacial as e  # noqa: E402
from epitools.graficos import guardar_figura  # noqa: E402

KM_POR_GRADO = 2 * np.pi * e.RADIO_TIERRA_KM / 360  # en el ecuador, sobre la esfera


@pytest.fixture(autouse=True)
def cerrar_figuras():
    yield
    plt.close("all")


def _brotes(lon, lat, fechas="2024-01-01", n_cluster=1, aproximada=False, **otras):
    """Tabla de brotes inventada con las columnas que usa el módulo espacial."""
    n = len(lon)
    datos = pd.DataFrame(
        {
            "outbreak_id": [f"ob_{i}" for i in range(n)],
            "longitude": np.asarray(lon, dtype=float),
            "latitude": np.asarray(lat, dtype=float),
            "outbreak_start_date": pd.to_datetime(fechas),
            "n_outbreaks_cluster": n_cluster,
            "location_approx": aproximada,
            "quantitative_unit": "Animal",
            "cases": 1.0,
            "dead": 0.0,
        }
    )
    return datos.assign(**otras)


def _grupo(rng, lon, lat, n, radio_grados=0.01):
    """`n` puntos alrededor de (lon, lat), a menos de `radio_grados`."""
    return lon + rng.uniform(-radio_grados, radio_grados, n), lat + rng.uniform(
        -radio_grados, radio_grados, n
    )


# --- CRS métrico ---


@pytest.mark.parametrize(
    ("lon", "lat", "esperado"),
    [
        ([-4.0, -3.0], [40.0, 41.0], "EPSG:3035"),  # España
        ([36.8, 37.5], [-1.3, -0.5], "EPSG:32737"),  # Kenia: UTM 37 sur
        ([105.8, 106.2], [21.0, 21.5], "EPSG:32648"),  # Vietnam: UTM 48 norte
        ([-100.0, 100.0], [-30.0, 50.0], "ESRI:54009"),  # mundo
    ],
)
def test_crs_metrico(lon, lat, esperado):
    assert e.crs_metrico(_brotes(lon, lat)) == esperado


def test_crs_metrico_con_geodataframe():
    poligonos = gpd.GeoDataFrame(geometry=[box(-4, 40, -3, 41)], crs="EPSG:4326").to_crs(3035)
    assert e.crs_metrico(poligonos) == "EPSG:3035"


# --- 5.1 Agregación por áreas ---


@pytest.fixture
def limites():
    """Tres cuadrados de 1° en fila: A, B y C."""
    return gpd.GeoDataFrame(
        {"area": ["A", "B", "C"]},
        geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1), box(2, 0, 3, 1)],
        crs="EPSG:4326",
    )


def test_agregar_por_area_cuenta_ponderando_y_rellena_ceros(limites):
    datos = _brotes(
        lon=[0.2, 0.5, 0.8, 1.5, 1.6, 10.0], lat=[0.5] * 6, n_cluster=[1, 1, 5, 1, 1, 1]
    )
    with pytest.warns(UserWarning, match="1 puntos quedan fuera"):
        r = e.agregar_por_area(datos, limites, "area")
    assert r.set_index("area")["brotes"].to_dict() == {"A": 7, "B": 2, "C": 0}
    assert r.attrs["fuera_de_limites"] == 1
    assert r["brotes"].sum() == 9  # igual al total de brotes dentro de los límites


def test_agregar_por_area_borde_y_filas_repetidas(limites):
    datos = _brotes(lon=[1.0, 0.5], lat=[0.5, 0.5])  # el primero, en el borde entre A y B
    datos = pd.concat([datos, datos.iloc[[1]]])  # mismo brote con otra especie
    r = e.agregar_por_area(datos, limites, "area")
    assert r["brotes"].sum() == 2  # el punto del borde cuenta una vez y el brote repetido, también


def test_agregar_por_area_suma_casos_de_todas_las_filas(limites):
    datos = _brotes(lon=[0.5, 0.5, 1.5], lat=[0.5] * 3, cases=[10.0, 5.0, np.nan])
    datos["outbreak_id"] = ["ob_1", "ob_1", "ob_2"]  # un brote con dos especies
    r = e.agregar_por_area(datos, limites, "area", valor="casos")
    assert r.set_index("area")["casos"].to_dict() == {"A": 15, "B": 0, "C": 0}


# --- 5.2 Vecino más cercano ---


def test_vecino_mas_cercano_en_el_ecuador():
    datos = _brotes(lon=[0, 1, 3], lat=[0, 0, 0])
    d = e.vecino_mas_cercano(datos)
    assert d.to_numpy() == pytest.approx([KM_POR_GRADO, KM_POR_GRADO, 2 * KM_POR_GRADO])
    # Frente al elipsoide WGS84, el error de la esfera es menor del 0,5 %
    _, _, metros = Geod(ellps="WGS84").inv(3, 0, 1, 0)
    assert d["ob_2"] == pytest.approx(metros / 1000, rel=0.005)


def test_vecino_mas_cercano_solo_anteriores():
    datos = _brotes(
        lon=[0, 3, 1, 1.5],
        lat=[0] * 4,
        fechas=["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-03"],
    )
    d = e.vecino_mas_cercano(datos, solo_anteriores=True)
    assert np.isnan(d["ob_0"])  # el primero no tiene anteriores
    assert d["ob_1"] == pytest.approx(3 * KM_POR_GRADO)
    assert d["ob_2"] == pytest.approx(KM_POR_GRADO)
    assert d["ob_3"] == pytest.approx(1.5 * KM_POR_GRADO)  # ob_2, del mismo día, no cuenta


def test_vecino_anterior_lejano_fuera_de_los_50_mas_cercanos():
    rng = np.random.default_rng(1)
    lon, lat = _grupo(rng, 0, 0, 55, radio_grados=0.01)
    datos = _brotes(
        lon=[0.0, *lon, 5.0],
        lat=[0.0, *lat, 0.0],
        fechas=["2024-04-10"] + ["2024-07-01"] * 55 + ["2024-01-01"],
    )
    d = e.vecino_mas_cercano(datos, solo_anteriores=True)
    assert d["ob_0"] == pytest.approx(5 * KM_POR_GRADO)


def test_vecino_excluye_aproximadas_y_avisa():
    datos = _brotes(lon=[0, 1, 3], lat=[0, 0, 0], aproximada=[False, True, False])
    with pytest.warns(UserWarning, match="1 brotes con localización aproximada"):
        d = e.vecino_mas_cercano(datos)
    assert list(d.index) == ["ob_0", "ob_2"]
    assert d["ob_0"] == pytest.approx(3 * KM_POR_GRADO)


def test_vecino_con_menos_de_dos_brotes():
    """Un filtro puede dejar un solo brote (o ninguno): no hay distancia, pero no es un error."""
    uno = _brotes(lon=[0], lat=[0])
    assert e.vecino_mas_cercano(uno).isna().all()
    assert e.vecino_mas_cercano(uno, solo_anteriores=True).isna().all()
    assert e.vecino_mas_cercano(uno.iloc[0:0]).empty


# --- 5.3 Densidad de núcleo ---


@pytest.fixture(scope="module")
def puntos_madrid():
    """300 brotes alrededor de Madrid y 50 dispersos por la península."""
    rng = np.random.default_rng(7)
    lon = np.concatenate([rng.normal(-3.7, 0.15, 300), rng.uniform(-8, 2, 50)])
    lat = np.concatenate([rng.normal(40.4, 0.15, 300), rng.uniform(37, 43, 50)])
    n_cluster = np.where(np.arange(350) % 10 == 0, 3, 1)
    return _brotes(lon, lat, n_cluster=n_cluster)


def test_densidad_integral_igual_a_brotes(puntos_madrid):
    s = e.densidad_nucleo(puntos_madrid, ancho_banda_km=20, resolucion_km=5)
    total = puntos_madrid["n_outbreaks_cluster"].sum()
    assert s.n_brotes == total
    assert s.integral() == pytest.approx(total, rel=0.05)
    assert s.crs == "EPSG:3035"


def test_densidad_maximo_en_el_lugar_correcto(puntos_madrid):
    s = e.densidad_nucleo(puntos_madrid, ancho_banda_km=20, resolucion_km=5)
    fila, columna = np.unravel_index(s.densidad.argmax(), s.densidad.shape)
    a, _, c, _, e_, f = s.transform
    x, y = c + a * (columna + 0.5), f + e_ * (fila + 0.5)  # centro de la celda
    lon, lat = Transformer.from_crs(s.crs, "EPSG:4326", always_xy=True).transform(x, y)
    _, _, metros = Geod(ellps="WGS84").inv(lon, lat, -3.7, 40.4)
    assert metros < 20_000  # a menos de un ancho de banda de Madrid


def test_densidad_limita_el_tamano_de_la_malla(puntos_madrid):
    with pytest.raises(ValueError, match="celdas"):
        e.densidad_nucleo(puntos_madrid, ancho_banda_km=20, resolucion_km=5, max_celdas=1000)


def test_guardar_geotiff(puntos_madrid, tmp_path):
    rasterio = pytest.importorskip("rasterio")
    s = e.densidad_nucleo(puntos_madrid, ancho_banda_km=20, resolucion_km=10)
    ruta = e.guardar_geotiff(s, tmp_path / "densidad.tif")
    with rasterio.open(ruta) as tif:
        assert tif.crs.to_epsg() == 3035
        assert tuple(tif.transform)[:6] == pytest.approx(s.transform)
        assert np.allclose(tif.read(1), s.densidad.astype("float32"))


# --- 5.4 y 5.5 Autocorrelación ---


def _malla(valores: np.ndarray) -> gpd.GeoDataFrame:
    """Malla de cuadrados de 0,5° en Europa con los valores dados (filas de sur a norte)."""
    filas, columnas = valores.shape
    celdas = [
        box(c * 0.5, 40 + f * 0.5, (c + 1) * 0.5, 40 + (f + 1) * 0.5)
        for f in range(filas)
        for c in range(columnas)
    ]
    return gpd.GeoDataFrame({"valor": valores.ravel()}, geometry=celdas, crs="EPSG:4326")


def test_moran_damero_negativo_y_significativo():
    damero = np.indices((8, 8)).sum(axis=0) % 2
    r = e.autocorrelacion_global(_malla(damero), "valor", pesos="rook")
    assert r["I"] == pytest.approx(-1)
    assert r["p"] < 0.01
    assert r["esperado"] == pytest.approx(-1 / 63)


def test_moran_agrupado_positivo_y_reproducible():
    rng = np.random.default_rng(3)
    valores = np.hstack([np.full((8, 4), 10.0), np.zeros((8, 4))]) + rng.uniform(0, 1, (8, 8))
    malla = _malla(valores)
    r1 = e.autocorrelacion_global(malla, "valor")
    r2 = e.autocorrelacion_global(malla, "valor")
    assert r1["I"] > 0.5 and r1["p"] < 0.01
    assert r1 == r2
    assert e.autocorrelacion_global(malla, "valor", pesos="knn", k=4)["I"] > 0.5


def test_lisa_clasifica_las_dos_mitades():
    rng = np.random.default_rng(3)
    valores = np.hstack([np.full((8, 4), 10.0), np.zeros((8, 4))]) + rng.uniform(0, 1, (8, 8))
    r = e.autocorrelacion_local(_malla(valores), "valor")
    izquierda = np.tile(np.arange(8) < 4, 8)
    assert set(r["lisa_clase"]) <= {
        "alto-alto",
        "bajo-bajo",
        "alto-bajo",
        "bajo-alto",
        "no significativo",
    }
    assert (r.loc[izquierda, "lisa_cuadrante"] == "alto-alto").all()
    assert (r.loc[~izquierda, "lisa_cuadrante"] == "bajo-bajo").all()
    assert r["lisa_significativo"].sum() > 20
    assert (r["lisa_significativo"] == (r["lisa_p"] < 0.05)).all()


# --- 5.6 DBSCAN ---


@pytest.fixture(scope="module")
def tres_grupos():
    """Grupos de 20, 15 y 10 brotes separados ~100 km en el ecuador, y un brote aislado."""
    rng = np.random.default_rng(5)
    lon, lat = [], []
    for centro, n in [(0.0, 20), (0.9, 15), (1.8, 10)]:
        x, y = _grupo(rng, centro, 0, n)
        lon += list(x)
        lat += list(y)
    return _brotes([*lon, 5.0], [*lat, 0.0])


def test_dbscan_tres_grupos_y_ruido(tres_grupos):
    r = e.clusters_dbscan(tres_grupos, distancia_km=10, min_brotes=3)
    assert r["cluster"].value_counts().to_dict() == {0: 20, 1: 15, 2: 10, -1: 1}
    assert r.loc[r["outbreak_id"] == "ob_45", "cluster"].item() == -1
    assert isinstance(r, gpd.GeoDataFrame)


def test_dbscan_espacio_temporal_separa_por_fechas(tres_grupos):
    datos = tres_grupos.copy()
    datos.loc[10:19, "outbreak_start_date"] = pd.Timestamp("2024-06-01")  # medio grupo 0, después
    r = e.clusters_dbscan(datos, distancia_km=10, min_brotes=3, dias=10)
    assert r["cluster"].value_counts().to_dict() == {0: 15, 1: 10, 2: 10, 3: 10, -1: 1}


def test_dbscan_pondera_filas_cluster():
    datos = _brotes(lon=[0, 0.01], lat=[0, 0], n_cluster=[5, 1])
    ponderado = e.clusters_dbscan(datos, distancia_km=5, min_brotes=4)
    sin_ponderar = e.clusters_dbscan(datos, distancia_km=5, min_brotes=4, ponderar_cluster=False)
    assert (ponderado["cluster"] == 0).all()
    assert (sin_ponderar["cluster"] == -1).all()


# --- 5.7 Test de Knox ---


def test_knox_cuenta_los_pares_como_la_fuerza_bruta():
    rng = np.random.default_rng(11)
    datos = _brotes(
        rng.uniform(0, 2, 60),
        rng.uniform(0, 2, 60),
        fechas=pd.Timestamp("2024-01-01") + pd.to_timedelta(rng.integers(0, 200, 60), "D"),
    )
    r = e.test_knox(datos, distancia_km=50, dias=14, permutaciones=99)

    from sklearn.metrics.pairwise import haversine_distances

    km = haversine_distances(np.radians(datos[["latitude", "longitude"]])) * e.RADIO_TIERRA_KM
    dias = np.abs(
        np.subtract.outer(
            datos["outbreak_start_date"].to_numpy(), datos["outbreak_start_date"].to_numpy()
        )
    ) / np.timedelta64(1, "D")
    i, j = np.triu_indices(60, k=1)
    assert r["pares_espacio"] == (km[i, j] <= 50).sum()
    assert r["pares_tiempo"] == (dias[i, j] <= 14).sum()
    assert r["estadistico"] == ((km[i, j] <= 50) & (dias[i, j] <= 14)).sum()
    assert r["esperado"] == pytest.approx(r["pares_espacio"] * r["pares_tiempo"] / len(i))


def test_knox_detecta_interaccion_y_es_reproducible():
    rng = np.random.default_rng(2)
    lon = np.concatenate([rng.uniform(0, 5, 40), rng.normal(2.5, 0.02, 15)])
    lat = np.concatenate([rng.uniform(0, 5, 40), rng.normal(2.5, 0.02, 15)])
    dias = np.concatenate([rng.integers(0, 1000, 40), rng.integers(500, 505, 15)])
    datos = _brotes(lon, lat, fechas=pd.Timestamp("2020-01-01") + pd.to_timedelta(dias, "D"))
    r = e.test_knox(datos, distancia_km=20, dias=10)
    assert r["p"] < 0.01 and r["razon"] > 3
    assert e.test_knox(datos, distancia_km=20, dias=10) == r


def test_knox_sin_interaccion():
    rng = np.random.default_rng(4)
    dias = rng.integers(0, 1000, 80)
    datos = _brotes(
        rng.uniform(0, 5, 80),
        rng.uniform(0, 5, 80),
        fechas=pd.Timestamp("2020-01-01") + pd.to_timedelta(dias, "D"),
    )
    assert e.test_knox(datos, distancia_km=50, dias=30)["p"] > 0.05


def test_knox_necesita_dos_brotes():
    with pytest.raises(ValueError, match="al menos 2 brotes"):
        e.test_knox(_brotes(lon=[0], lat=[0]), distancia_km=50, dias=30)


# --- 5.8 Mapa ---


def test_mapa_brotes_excluye_aproximadas_y_guarda_metadatos(tmp_path):
    datos = _brotes(
        lon=[-3.7, -3.6, -3.5, -4.0],
        lat=[40.4, 40.5, 40.3, 41.0],
        aproximada=[False, False, False, True],
        disease_eng=["ASF", "ASF", "HPAI", "ASF"],
    )
    limites = gpd.GeoDataFrame(geometry=[box(-5, 39, -2, 42)], crs="EPSG:4326")
    with pytest.warns(UserWarning, match="localización aproximada"):
        fig, ax = e.mapa_brotes(datos, color_por="disease_eng", limites=limites)
    assert sum(len(c.get_offsets()) for c in ax.collections[1:]) == 3  # [0] son los límites
    assert "1 brotes con localización aproximada" in ax.get_title()
    assert any(t.get_text().endswith(" km") for t in ax.texts)  # barra de escala
    assert [t.get_text() for t in ax.get_legend().get_texts()] == ["ASF", "HPAI"]

    rutas = guardar_figura(fig, tmp_path / "mapa", formatos=("png",))
    info = json.loads(rutas[-1].read_text(encoding="utf-8"))
    assert info["funcion"] == "epitools.espacial.mapa_brotes"
    assert info["parametros"]["crs"] == "EPSG:3035"
