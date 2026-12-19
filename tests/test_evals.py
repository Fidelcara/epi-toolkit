"""Tests de la evaluación: banco de preguntas, comparación de respuestas y ejecutor."""

import pytest

from epitools import filtros as F
from epitools import metricas as M
from epitools.limpieza import consolidar_brote_especie
from evals import ejecutar
from evals import generar_preguntas as g

# Avisos esperados (unidades mezcladas, localizaciones aproximadas): no son el objeto del test
pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")

PREGUNTAS = ejecutar.cargar_preguntas()


def _brotes(d, **opciones):
    return M.contar_brotes(d, **opciones).iloc[0]


def _anio(d, anio):
    return F.por_fechas(d, desde=f"{anio}-01-01", hasta=f"{anio}-12-31")


def _suma_animales(d, columna):
    """Suma de un recuento en las filas con unidad "Animal" (recuentos separa por unidad)."""
    tabla = M.recuentos(d)
    if "quantitative_unit" in tabla:
        tabla = tabla[tabla["quantitative_unit"] == "Animal"]
    return tabla[columna].iloc[0]


def _tasa(d, nombre):
    tabla = M.tasas(consolidar_brote_especie(d))
    return tabla.loc[tabla["tasa"] == nombre, "valor"].iloc[0]


def _mediana(d, medida):
    return M.tiempos(d, medidas=[medida])["mediana"].iloc[0]


def _respuestas_epitools(df) -> dict:
    """Las 30 respuestas calculadas con epitools, como lo haría el agente con sus herramientas."""
    ppa = F.por_enfermedad(df, g.PPA)
    ppa_jabali_pol = F.por_territorio(F.por_especie(ppa, especies="Sus scrofa"), iso="POL")
    corral_europa = F.por_territorio(F.por_enfermedad(df, g.IAAP_CORRAL), region="Europe")
    silvestres = F.por_enfermedad(df, g.IAAP_SILVESTRES)
    fa = F.por_enfermedad(df, g.FA)
    dnc = F.por_enfermedad(df, g.DNC)
    susceptibles = M.resumen_campo(df, "susceptible").set_index("estadistico")["valor"]
    meses_2024 = M.serie_temporal(_anio(df, 2024), "M").set_index("periodo")["brotes"]
    anios_fa = M.serie_temporal(fa, "Y").set_index("periodo")["brotes"]

    return {
        "P01": _brotes(df),
        "P02": _brotes(ppa),
        "P03": _brotes(ppa_jabali_pol),
        "P04": _brotes(_anio(ppa_jabali_pol, 2025)),
        "P05": _brotes(_anio(corral_europa, 2025)),
        "P06": _brotes(F.por_territorio(fa, iso="ZAF")),
        "P07": M.recuentos(dnc)["paises"].iloc[0],
        "P08": M.recuentos(silvestres)["eventos"].iloc[0],
        "P09": _brotes(F.por_serotipo(df, "H5N1")),
        "P10": _brotes(F.por_territorio(F.por_silvestre(df, True), region="Americas")),
        "P11": _brotes(
            F.por_territorio(F.por_unidad_epi(df, "Backyard"), region="Asia and the Pacific")
        ),
        "P12": M.contar_brotes(fa, por=["iso_code"]).idxmax(),
        "P13": _brotes(F.por_territorio(F.por_enfermedad(df, "Rabies"), region="Americas")),
        "P14": _brotes(_anio(F.por_enfermedad(df, "Cochliomyia"), 2025)),
        "P15": _suma_animales(F.por_especie(ppa, especies="Swine"), "casos"),
        "P16": _suma_animales(corral_europa, "muertos"),
        "P17": _suma_animales(fa, "sacrificados"),
        "P18": _tasa(F.por_especie(ppa, especies="Sus scrofa"), "letalidad"),
        "P19": _tasa(F.por_especie(fa, especies="Cattle"), "morbilidad"),
        "P20": _mediana(corral_europa, "retraso_notificacion"),
        "P21": _mediana(dnc, "duracion"),
        "P22": meses_2024.idxmax().month,
        "P23": _brotes(F.por_fechas(df, desde="2025-03-01", hasta="2025-03-31")),
        "P24": anios_fa.idxmax().year,
        "P25": _brotes(F.por_radio(df, 21.01, 52.23, 100)),
        "P26": _brotes(F.activos_en_fecha(df, "2025-06-30")),
        "P27": _brotes(F.por_tipo_informe(df, motivos="primera_aparicion_pais")),
        "P28": susceptibles["vacios"] / (susceptibles["n"] + susceptibles["vacios"]) * 100,
        "P29": M.resumen_campo(silvestres, "species").attrs["valores_distintos"],
        "P30": _brotes(F.por_territorio(ppa, region="Europe"), ponderar_cluster=False),
    }


@pytest.fixture(scope="module")
def respuestas_epitools(df_limpio) -> dict:
    return _respuestas_epitools(df_limpio)


def test_banco_de_30_preguntas():
    assert len(PREGUNTAS) == 30
    assert len({p["id"] for p in PREGUNTAS}) == 30
    for p in PREGUNTAS:
        assert p["tipo"] in ("numero", "texto")
        assert p["tipo"] == "texto" or p["tolerancia_abs"] >= 0


def test_el_generador_reproduce_el_yaml():
    """El yaml está al día: regenerarlo desde la muestra da el mismo archivo."""
    assert g.texto_yaml(g.preguntas(g.cargar())) == ejecutar.PREGUNTAS.read_text(encoding="utf-8")


@pytest.mark.parametrize("pregunta", PREGUNTAS, ids=[p["id"] for p in PREGUNTAS])
def test_epitools_coincide_con_pandas(pregunta, respuestas_epitools):
    """Las herramientas del agente llegan a la respuesta calculada aparte con pandas."""
    assert ejecutar.es_correcta(pregunta, respuestas_epitools[pregunta["id"]])


@pytest.mark.parametrize(
    ("respuesta", "esperado"),
    [
        ("8994", 8994),
        ("Hay 8,994 brotes.", 8994),  # separador de miles
        ("82,546.0", 82546),
        ("La letalidad es 0,892", 0.892),  # coma decimal
        ("38,994121", 38.994121),
        ("Polonia notificó 47", 47),  # último número
        (47, 47),
        (0.25, 0.25),
        ("sin datos", None),
    ],
)
def test_extraer_numero(respuesta, esperado):
    assert ejecutar.extraer_numero(respuesta) == esperado


def test_es_correcta_con_tolerancias():
    numero = {"tipo": "numero", "respuesta": 0.892019, "tolerancia_abs": 0.005}
    assert ejecutar.es_correcta(numero, "0.89")
    assert not ejecutar.es_correcta(numero, "0.88")
    assert ejecutar.es_correcta(numero, "0.88", tolerancia_rel=0.02)  # 2 % de 0.892 = 0.018
    assert not ejecutar.es_correcta(numero, "No lo sé")

    codigo = {"tipo": "texto", "respuesta": "IDN"}
    assert ejecutar.es_correcta(codigo, "Indonesia (idn)")
    assert not ejecutar.es_correcta(codigo, "I didn't find it")  # 'idn' dentro de otra palabra


def test_evaluar_con_un_modelo_simulado():
    """Agente real con un modelo que siempre responde 8994: acierta P01 y falla P02."""
    pytest.importorskip("smolagents")
    from smolagents.models import ChatMessage, MessageRole, Model

    from epitools.agentes.herramientas import crear_agente

    class ModeloSimulado(Model):
        def generate(self, messages, stop_sequences=None, **kwargs):
            codigo = "Respondo.\n<code>\nfinal_answer(8994)\n</code>"
            return ChatMessage(role=MessageRole.ASSISTANT, content=codigo)

    def crear(modelo):
        return crear_agente(ModeloSimulado(model_id=modelo), max_pasos=2, verbosidad=0)

    resultados = ejecutar.evaluar(crear, "simulado", PREGUNTAS[:2])
    assert resultados["acierto"].tolist() == [True, False]
    assert resultados["pasos"].tolist() == [1, 1]
    assert (resultados["estado"] == "success").all()

    resumen = ejecutar.resumen(resultados).loc["simulado"]
    assert resumen["tasa_acierto"] == 0.5
    assert resumen["no_completadas"] == 0


def test_evaluar_sigue_si_el_modelo_falla():
    pytest.importorskip("smolagents")
    from smolagents.models import Model

    from epitools.agentes.herramientas import crear_agente

    class ModeloCaido(Model):
        def generate(self, messages, stop_sequences=None, **kwargs):
            raise ConnectionError("servidor no disponible")

    def crear(modelo):
        return crear_agente(ModeloCaido(model_id=modelo), max_pasos=2, verbosidad=0)

    resultados = ejecutar.evaluar(crear, "caido", PREGUNTAS[:2])
    assert len(resultados) == 2
    assert not resultados["acierto"].any()
    assert resultados["estado"].str.startswith("error").all()
