import json
import shutil

import matplotlib

matplotlib.use("Agg")  # sin pantalla

import geopandas as gpd  # noqa: E402
import pandas as pd  # noqa: E402
import pytest  # noqa: E402
from shapely.geometry import box  # noqa: E402

from epitools import metricas  # noqa: E402
from epitools.filtros import aplicar_filtro  # noqa: E402
from epitools.io import hash_archivo  # noqa: E402
from epitools.limpieza import consolidar_brote_especie  # noqa: E402
from epitools.salidas import FUNCIONES, ejecutar_analisis, repetir_ejecucion  # noqa: E402

# Los avisos esperados (unidades mezcladas, localizaciones aproximadas) se comprueban aparte
pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")

FILTRO = {"filtro": "por_territorio", "region": ["Europe"]}


@pytest.mark.parametrize(
    ("funcion", "parametros", "archivo"),
    [
        ("metricas.recuentos", {"por": ["country"]}, "resultado.csv"),
        ("espacial.clusters_dbscan", {"distancia_km": 10, "min_brotes": 5}, "resultado.geojson"),
        (
            "espacial.test_knox",
            {"distancia_km": 20, "dias": 30, "permutaciones": 99},
            "resultado.json",
        ),
        ("graficos.barras_categoria", {"campo": "disease_eng"}, "resultado.png"),
        ("graficos.informe_eda", {}, "informe.html"),
    ],
)
def test_repetir_ejecucion_byte_a_byte(ruta_muestra, tmp_path, funcion, parametros, archivo):
    ejecucion = ejecutar_analisis(ruta_muestra, funcion, parametros, FILTRO, None, tmp_path)
    assert ejecucion.archivo == tmp_path / archivo
    repeticion = repetir_ejecucion(tmp_path / "manifiesto.json")
    assert repeticion["identico"], repeticion


def test_manifiesto_describe_la_ejecucion(ruta_muestra, df_limpio, tmp_path):
    ejecucion = ejecutar_analisis(
        ruta_muestra, "metricas.tasas", {"por": ["region"]}, FILTRO, "suma", tmp_path
    )
    manifiesto = json.loads((tmp_path / "manifiesto.json").read_text(encoding="utf-8"))
    assert manifiesto == ejecucion.manifiesto
    assert manifiesto["datos"]["sha256"] == hash_archivo(ruta_muestra)
    assert manifiesto["datos"]["ruta"] == str(ruta_muestra.resolve())
    assert manifiesto["filtro"] == FILTRO
    assert manifiesto["consolidacion"] == "suma"
    assert manifiesto["funcion"] == "metricas.tasas"
    assert manifiesto["parametros"] == {"por": ["region"]}
    assert manifiesto["resultado"]["sha256"] == hash_archivo(tmp_path / "resultado.csv")
    assert manifiesto["epitools"] and manifiesto["fecha"]

    # El resultado guardado es el de la métrica aplicada a mano
    guardado = pd.read_csv(tmp_path / "resultado.csv")
    consolidado = consolidar_brote_especie(aplicar_filtro(df_limpio, FILTRO))
    esperado = metricas.tasas(consolidado, ["region"])
    assert guardado["valor"].tolist() == pytest.approx(esperado["valor"].tolist())


def test_los_avisos_quedan_en_el_manifiesto(ruta_muestra, tmp_path):
    with pytest.warns(UserWarning, match="varias unidades"):
        ejecucion = ejecutar_analisis(ruta_muestra, "metricas.recuentos", {}, None, None, tmp_path)
    assert any("varias unidades" in a for a in ejecucion.manifiesto["avisos"])


def test_repetir_rechaza_datos_distintos(ruta_muestra, tmp_path):
    copia = tmp_path / "datos.csv"
    shutil.copy(ruta_muestra, copia)
    ejecutar_analisis(copia, "metricas.recuentos", {"por": ["region"]}, None, None, tmp_path / "a")
    with copia.open("a", encoding="utf-8") as archivo:
        archivo.write("\n")  # cualquier cambio altera el hash
    with pytest.raises(ValueError, match="hash"):
        repetir_ejecucion(tmp_path / "a" / "manifiesto.json")


def test_repetir_con_los_datos_en_otra_ruta(ruta_muestra, tmp_path):
    copia = tmp_path / "datos.csv"
    shutil.copy(ruta_muestra, copia)
    ejecutar_analisis(
        copia, "metricas.serie_temporal", {"frecuencia": "Y"}, FILTRO, None, tmp_path / "a"
    )
    movida = copia.rename(tmp_path / "movida.csv")
    r = repetir_ejecucion(tmp_path / "a" / "manifiesto.json", ruta_datos=movida)
    assert r["identico"]


def test_limites_desde_archivo_con_hash(ruta_muestra, df_limpio, tmp_path):
    limites = gpd.GeoDataFrame(
        {"zona": ["oeste", "este"]},
        geometry=[box(-180, -90, 0, 90), box(0, -90, 180, 90)],
        crs="EPSG:4326",
    )
    ruta_limites = tmp_path / "limites.geojson"
    limites.to_file(ruta_limites, driver="GeoJSON")
    ejecucion = ejecutar_analisis(
        ruta_muestra,
        "espacial.agregar_por_area",
        {"limites": str(ruta_limites), "campo_id": "zona"},
        None,
        None,
        tmp_path / "r",
    )
    extra = ejecucion.manifiesto["archivos_extra"]["limites"]
    assert extra["sha256"] == hash_archivo(ruta_limites)
    assert ejecucion.manifiesto["parametros"]["limites"] == str(ruta_limites)  # la ruta, no la capa
    # Los dos hemisferios cubren el mundo: suman todos los brotes
    assert ejecucion.resultado["brotes"].sum() == metricas.contar_brotes(df_limpio).iloc[0]
    assert repetir_ejecucion(tmp_path / "r" / "manifiesto.json")["identico"]


def test_repetir_comprueba_los_limites(ruta_muestra, tmp_path, monkeypatch):
    limites = gpd.GeoDataFrame(
        {"zona": ["oeste", "este"]},
        geometry=[box(-180, -90, 0, 90), box(0, -90, 180, 90)],
        crs="EPSG:4326",
    )
    (tmp_path / "capas").mkdir()
    ruta_limites = tmp_path / "capas" / "limites.geojson"
    limites.to_file(ruta_limites, driver="GeoJSON")
    monkeypatch.chdir(tmp_path / "capas")  # ruta relativa, válida solo desde esta carpeta
    parametros = {"limites": "limites.geojson", "campo_id": "zona"}
    ejecutar_analisis(ruta_muestra, "espacial.agregar_por_area", parametros, None, None, "../r")
    manifiesto = tmp_path / "r" / "manifiesto.json"

    monkeypatch.chdir(tmp_path)  # desde otra carpeta se usa la ruta absoluta del manifiesto
    assert repetir_ejecucion(manifiesto)["identico"]

    ruta_limites.unlink()
    limites.iloc[:1].to_file(ruta_limites, driver="GeoJSON")  # la capa ha cambiado
    with pytest.raises(ValueError, match="'limites'"):
        repetir_ejecucion(manifiesto)


def test_filtro_vacio_es_un_error(ruta_muestra):
    """Un filtro que no selecciona nada no da un 0 engañoso: explica por qué."""
    filtro = {
        "y": [
            {
                "filtro": "por_enfermedad",
                "enfermedad": "African swine fever",
                "coincidencia": "exacta",
            },
            {"filtro": "por_territorio", "iso": ["POL"]},
        ]
    }
    with pytest.raises(ValueError, match="no selecciona ninguna fila") as error:
        ejecutar_analisis(ruta_muestra, "metricas.recuentos", {}, filtro)
    assert "African swine fever" in str(error.value)
    assert "'POL' no aparece" not in str(error.value)  # POL existe: el aviso confundiría


def test_datos_en_memoria(df_muestra, tmp_path):
    ejecucion = ejecutar_analisis(df_muestra, "metricas.completitud", {}, None, None, tmp_path)
    assert ejecucion.manifiesto["datos"]["sha256"] == df_muestra.attrs["fuente"]["sha256"]
    assert repetir_ejecucion(tmp_path / "manifiesto.json")["identico"]


def test_sin_carpeta_no_guarda_nada(ruta_muestra):
    ejecucion = ejecutar_analisis(ruta_muestra, "metricas.recuentos", {"por": ["region"]})
    assert ejecucion.archivo is None and ejecucion.manifiesto["resultado"] is None
    assert isinstance(ejecucion.resultado, pd.DataFrame)


def test_funcion_desconocida(ruta_muestra):
    with pytest.raises(ValueError, match="Función desconocida"):
        ejecutar_analisis(ruta_muestra, "metricas.no_existe")


def test_superficie_como_geotiff(ruta_muestra, tmp_path):
    pytest.importorskip("rasterio")
    ejecucion = ejecutar_analisis(
        ruta_muestra,
        "espacial.densidad_nucleo",
        {"ancho_banda_km": 25, "resolucion_km": 10},
        FILTRO,
        None,
        tmp_path,
    )
    assert ejecucion.archivo.name == "resultado.tif"
    assert repetir_ejecucion(tmp_path / "manifiesto.json")["identico"]


def test_todas_las_funciones_reciben_la_tabla_primero():
    import inspect

    for nombre, funcion in FUNCIONES.items():
        assert next(iter(inspect.signature(funcion).parameters)) == "df", nombre
