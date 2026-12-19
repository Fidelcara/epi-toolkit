import json
import re
import time

import matplotlib

matplotlib.use("Agg")  # sin pantalla

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pytest  # noqa: E402

from epitools import graficos as g  # noqa: E402
from epitools import metricas as m  # noqa: E402
from epitools.filtros import aplicar_filtro  # noqa: E402

ESPECIFICACION = {
    "y": [
        {"filtro": "por_territorio", "region": ["Europe", "Africa"]},
        {"filtro": "por_unidad_epi", "unidades": ["Farm", "Village", "Backyard"]},
    ]
}


@pytest.fixture(autouse=True)
def cerrar_figuras():
    """Cierra las figuras de cada test para no acumular memoria."""
    yield
    plt.close("all")


@pytest.fixture(scope="module")
def animales(df_limpio):
    """Filas con recuentos en animales (una sola unidad)."""
    return df_limpio[df_limpio["quantitative_unit"] == "Animal"]


def _anchos(ax) -> list[float]:
    """Longitud de las barras horizontales, de arriba abajo."""
    barras = sorted(ax.patches, key=lambda p: -p.get_y())
    return [p.get_width() for p in barras]


# --- 4B.1 Estilo y guardado ---


def test_guardar_figura_crea_archivos_y_metadatos(df_limpio, tmp_path):
    filtrado = aplicar_filtro(df_limpio, ESPECIFICACION)
    fig, _ = g.barras_categoria(filtrado, "disease_eng")
    rutas = g.guardar_figura(fig, tmp_path / "barras", metadatos={"pregunta": "¿Qué enfermedades?"})

    assert [p.name for p in rutas] == ["barras.png", "barras.svg", "barras.json"]
    assert all(p.stat().st_size > 0 for p in rutas)
    info = json.loads(rutas[-1].read_text(encoding="utf-8"))
    assert info["filtro"] == ESPECIFICACION
    assert info["funcion"] == "epitools.graficos.barras_categoria"
    assert info["parametros"]["campo"] == "disease_eng"
    assert info["fuente"]["sha256"] == df_limpio.attrs["fuente"]["sha256"]
    assert info["pregunta"] == "¿Qué enfermedades?"
    assert info["version_epitools"]
    assert info["cita"].startswith("World Organisation for Animal Health (WOAH)")
    assert not plt.fignum_exists(fig.number)  # la figura queda cerrada


def test_cita_en_el_svg_y_sin_pie(df_limpio, tmp_path):
    fig, _ = g.barras_categoria(df_limpio, "region")
    svg = g.guardar_figura(fig, tmp_path / "con_cita", formatos=("svg",))[0]
    assert "WAHIS periodical extraction" in svg.read_text(encoding="utf-8")

    fig, _ = g.barras_categoria(df_limpio, "region")
    rutas = g.guardar_figura(fig, tmp_path / "sin_cita", formatos=("svg",), cita=None)
    assert "WAHIS periodical extraction" not in rutas[0].read_text(encoding="utf-8")
    assert json.loads(rutas[-1].read_text(encoding="utf-8"))["cita"] is None


def test_texto_cita_toma_fecha_del_archivo_y_autor(monkeypatch):
    fuente = {"ruta": "datos/infur_20261012.parquet", "origen": {"ruta": "infur_20261012.xlsx"}}
    cita = g.texto_cita(fuente, autor="Grupo de Epidemiología")
    assert "(WOAH) (2026)" in cita
    assert "Retrieved on 2026-10-12" in cita
    assert "Data extracted by Grupo de Epidemiología" in cita

    monkeypatch.setenv("EPITOOLS_AUTOR", "Laboratorio X")
    assert "Data extracted by Laboratorio X" in g.texto_cita("infur_20250101.xlsx")


def test_texto_cita_sin_fecha_deja_huecos(monkeypatch):
    monkeypatch.delenv("EPITOOLS_AUTOR", raising=False)
    cita = g.texto_cita("tests/fixtures/infur_muestra.csv")
    assert "([AÑO])" in cita and "[FECHA]" in cita and "[NOMBRE/ORGANIZACIÓN]" in cita


def test_svg_reproducible_byte_a_byte(df_limpio, tmp_path):
    contenidos = []
    for nombre in ["a", "b"]:
        fig, _ = g.barras_categoria(df_limpio, "epi_unit")
        svg = g.guardar_figura(fig, tmp_path / nombre, formatos=("svg",))[0]
        contenidos.append(svg.read_bytes())
    assert contenidos[0] == contenidos[1]


def test_el_estilo_no_cambia_la_configuracion_global(df_limpio):
    antes = plt.rcParams["axes.spines.top"]
    g.barras_categoria(df_limpio, "region")
    assert plt.rcParams["axes.spines.top"] == antes


# --- 4B.2 Univariantes ---


def test_barras_coinciden_con_recuentos(animales):
    _, ax = g.barras_categoria(animales, "region", top=20)
    esperado = m.recuentos(animales, por=["region"])["brotes"].tolist()  # ya ordenado
    assert _anchos(ax) == esperado


def test_barras_agrupan_otros_sin_perder_brotes(animales):
    _, ax = g.barras_categoria(animales, "disease_eng", top=5)
    anchos = _anchos(ax)
    por_enfermedad = m.contar_brotes(animales, ["disease_eng"]).sort_values(ascending=False)
    assert len(anchos) == 6
    assert anchos[:5] == por_enfermedad.iloc[:5].tolist()
    assert anchos[5] == por_enfermedad.iloc[5:].sum()  # "otros"
    etiquetas = [t.get_text() for t in ax.get_yticklabels()]
    assert f"otros ({len(por_enfermedad) - 5})" in etiquetas


def test_barras_cuentan_vacios_como_categoria(animales):
    datos = animales.copy()
    datos.loc[datos.index[:10], "epi_unit"] = None
    conteo = g.frecuencias_categoria(datos, "epi_unit", top=50, idioma="en")
    assert "(missing)" in conteo.index
    assert conteo.sum() == m.contar_brotes(datos, ["epi_unit"]).sum()


def test_histograma_cuenta_todas_las_filas(df_limpio):
    _, ax = g.histograma(df_limpio, "susceptible")
    assert sum(p.get_height() for p in ax.patches) == df_limpio["susceptible"].notna().sum()


def test_histograma_logaritmico_informa_de_los_excluidos(df_limpio):
    _, ax = g.histograma(df_limpio, "cases", escala_log=True)
    casos = df_limpio["cases"].dropna()
    assert sum(p.get_height() for p in ax.patches) == (casos > 0).sum()
    cuadro = ax.texts[0].get_text()
    assert f"{(casos <= 0).sum()} valores ≤ 0 no mostrados" in cuadro
    assert ax.get_xscale() == "log"


def test_completitud_coincide_con_la_metrica(df_limpio):
    _, ax = g.completitud_campos(df_limpio)
    tabla = m.completitud(df_limpio)
    esperado = tabla.loc[tabla["pct_vacio"] > 0, "pct_vacio"].tolist()
    assert _anchos(ax) == pytest.approx(esperado)


def test_completitud_por_grupo_es_un_mapa_de_calor(df_limpio):
    _, ax = g.completitud_campos(df_limpio, por="region")
    tabla = m.completitud(df_limpio, "region").set_index("columna")
    con_vacios = tabla[(tabla > 0).any(axis=1)]
    assert np.allclose(ax.images[0].get_array(), con_vacios.to_numpy())


# --- 4B.3 Temporales ---


def _suma_lineas(ax) -> float:
    ejes = ax.flat if isinstance(ax, np.ndarray) else [ax]
    return sum(linea.get_ydata().sum() for eje in ejes for linea in eje.lines)


def test_serie_temporal_suma_igual_al_total(animales):
    serie = m.serie_temporal(animales, "M")
    _, ax = g.serie_temporal(serie)
    assert _suma_lineas(ax) == serie["brotes"].sum() == m.recuentos(animales).loc[0, "brotes"]


def test_serie_temporal_pocos_grupos_en_un_panel(animales):
    datos = animales[animales["region"].isin(["Europe", "Africa", "Americas"])]
    serie = m.serie_temporal(datos, "Y", por=["region"])
    _, ax = g.serie_temporal(serie, por="region")
    assert len(ax.lines) == 3
    assert ax.get_legend() is not None
    assert _suma_lineas(ax) == serie["brotes"].sum()


def test_serie_temporal_muchos_grupos_en_paneles_con_otros(animales):
    serie = m.serie_temporal(animales, "Y", por=["disease_eng"])
    _, ax = g.serie_temporal(serie, por="disease_eng", max_paneles=6)
    visibles = [eje for eje in ax.flat if eje.get_visible()]
    assert len(visibles) == 6
    assert visibles[-1].get_title().startswith("otros (")
    assert _suma_lineas(ax) == serie["brotes"].sum()


def test_estacionalidad_suma_igual_al_total(animales):
    _, ax = g.estacionalidad(animales)
    total = m.estacionalidad(animales)["brotes"].sum()
    assert np.nansum(ax.images[0].get_array()) == total


def test_estacionalidad_por_grupo_en_porcentaje(animales):
    _, ax = g.estacionalidad(animales, por="region", top=3)
    assert len(ax.lines) == 3
    for linea in ax.lines:
        assert linea.get_ydata().sum() == pytest.approx(100)


def test_retrasos_n_coincide_con_tiempos(df_limpio):
    _, ax = g.retrasos(df_limpio, "region")
    n_grafico = {}
    for texto in (t.get_text() for t in ax.get_yticklabels()):
        grupo, n = re.match(r"(.+) \(n=([\d.]+)\)", texto).groups()
        n_grafico[grupo] = int(n.replace(".", ""))
    with pytest.warns(UserWarning, match="negativos"):  # la muestra tiene 1 retraso negativo
        tabla = m.tiempos(df_limpio, ["region"], ["retraso_notificacion"]).set_index("region")
    assert n_grafico == tabla["n"].to_dict()


# --- 4B.4 Bivariantes ---


def test_mapa_calor_conserva_el_total_al_agrupar(animales):
    _, ax = g.mapa_calor_cruzado(animales, "region", "epi_unit", top_filas=3, top_columnas=4)
    valores = ax.images[0].get_array()
    assert valores.shape == (4, 5)  # 3 + "otros" filas, 4 + "otros" columnas
    total = m.tabla_cruzada(animales, "region", "epi_unit").to_numpy().sum()
    assert valores.sum() == total


def test_mapa_calor_avisa_si_mezcla_unidades(df_limpio):
    with pytest.warns(UserWarning, match="varias unidades"):
        g.mapa_calor_cruzado(df_limpio, "region", "epi_unit", valor="casos")


def test_dispersion_excluye_no_positivos_en_escala_log(animales):
    _, ax = g.dispersion(animales, "susceptible", "cases", color_por="region", diagonal=True)
    datos = animales.dropna(subset=["susceptible", "cases"])
    positivos = ((datos["susceptible"] > 0) & (datos["cases"] > 0)).sum()
    assert sum(len(c.get_offsets()) for c in ax.collections) == positivos
    assert f"{len(datos) - positivos} valores ≤ 0" in ax.get_title()


# --- 4B.5 Informe ---


def test_informe_eda_autocontenido_y_rapido(df_limpio, tmp_path):
    inicio = time.perf_counter()
    with pytest.warns(UserWarning, match="varias unidades"):  # los avisos se vuelven a emitir
        ruta = g.informe_eda(df_limpio, tmp_path / "informe", especificacion_filtro=ESPECIFICACION)
    assert time.perf_counter() - inicio < 30

    carpeta = ruta.parent
    for nombre in ["resumen.csv", "completitud.csv", "tiempos.csv", "informe.html"]:
        assert (carpeta / nombre).stat().st_size > 0
    assert len(list((carpeta / "figuras").glob("*.png"))) >= 10

    html = ruta.read_text(encoding="utf-8")
    fuentes = re.findall(r'src="([^"]+)"', html)
    assert fuentes and all(f.startswith("data:image/png;base64,") for f in fuentes)
    assert "<link" not in html and "<script" not in html
    assert "World Organisation for Animal Health (WOAH)" in html
    assert "&quot;por_unidad_epi&quot;" in html  # la especificación de filtro, escapada
    assert "varias unidades" in html  # los avisos aparecen en el informe
