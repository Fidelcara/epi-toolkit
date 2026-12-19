import inspect
import io
import os
import re
import sys

import matplotlib

matplotlib.use("Agg")  # sin pantalla

import pandas as pd  # noqa: E402
import pytest  # noqa: E402

from epitools import metricas  # noqa: E402
from epitools.agentes import funciones as f  # noqa: E402
from epitools.filtros import aplicar_filtro  # noqa: E402
from epitools.salidas import repetir_ejecucion  # noqa: E402

# Los avisos esperados (unidades mezcladas, localizaciones aproximadas) se comprueban aparte
pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")

PPA_POLONIA = {
    "y": [
        {"filtro": "por_enfermedad", "enfermedad": "African swine fever"},
        {"filtro": "por_territorio", "iso": ["POL"]},
    ]
}


@pytest.fixture(autouse=True)
def entorno(monkeypatch, ruta_muestra, tmp_path):
    """Datos de la muestra y resultados en una carpeta temporal."""
    monkeypatch.setenv("EPITOOLS_DATOS", str(ruta_muestra))
    monkeypatch.setenv("EPITOOLS_SALIDAS", str(tmp_path / "resultados"))
    f.cargar_datos.cache_clear()
    yield
    f.cargar_datos.cache_clear()


def _tabla(respuesta: str) -> pd.DataFrame:
    """Lee la tabla CSV de la respuesta de una herramienta."""
    csv = respuesta.split(":\n", 1)[1].split("\n\n", 1)[0]
    return pd.read_csv(io.StringIO(csv))


def _carpeta(respuesta: str) -> str:
    return re.search(r"manifiesto para repetirlo: (.+)$", respuesta).group(1)


def test_doce_herramientas_documentadas():
    assert len(f.FUNCIONES_AGENTE) == 12
    for funcion in f.FUNCIONES_AGENTE:
        firma = inspect.signature(funcion)
        doc = inspect.getdoc(funcion)
        assert firma.return_annotation is str, funcion.__name__
        assert "Cuándo usarla" in doc and "Args:" in doc and "Returns:" in doc, funcion.__name__
        for parametro in firma.parameters:
            assert f"    {parametro}:" in doc, (funcion.__name__, parametro)


def test_filtrar_brotes_resume_y_sugiere(df_limpio):
    respuesta = f.filtrar_brotes(PPA_POLONIA)
    filtrado = aplicar_filtro(df_limpio, PPA_POLONIA)
    assert f"Filas: {len(filtrado)}" in respuesta
    assert f"Brotes: {metricas.contar_brotes(filtrado).iloc[0]:.0f}" in respuesta

    error = f.filtrar_brotes({"filtro": "por_pais", "iso": ["POL"]})
    assert error.startswith("Error:") and "¿Quisiste decir" in error

    aviso = f.filtrar_brotes({"filtro": "por_territorio", "iso": ["POL", "XXX"]})
    assert "Aviso: 'XXX' no aparece" in aviso


def test_recuentos_coincide_con_la_metrica_y_se_puede_repetir(df_limpio):
    respuesta = f.recuentos(por=["grupo_especie"], filtro=PPA_POLONIA)
    esperado = metricas.recuentos(aplicar_filtro(df_limpio, PPA_POLONIA), ["grupo_especie"])
    obtenido = _tabla(respuesta)
    assert obtenido["brotes"].tolist() == esperado["brotes"].tolist()
    assert obtenido["grupo_especie"].tolist() == esperado["grupo_especie"].tolist()
    assert repetir_ejecucion(os.path.join(_carpeta(respuesta), "manifiesto.json"))["identico"]


def test_tablas_largas_se_recortan():
    respuesta = f.resumen_campo("country")
    assert "filas (se muestran las 30 primeras)" in respuesta or len(_tabla(respuesta)) <= 30


def test_tasas_informa_de_las_filas_excluidas():
    respuesta = f.tasas(por=["grupo_especie"], filtro=PPA_POLONIA)
    assert "Información adicional" in respuesta and "excluidas" in respuesta


def test_errores_de_parametros_como_texto():
    assert f.recuentos(filtro={"filtro": "por_fechas", "desde": "no es fecha"}).startswith("Error:")


def test_clusters_resumen_por_cluster():
    respuesta = f.clusters_dbscan(10, 5, filtro=PPA_POLONIA)
    assert respuesta.startswith("Clusters: ")
    assert "Se excluyen" in respuesta  # aviso de localizaciones aproximadas


def test_graficos_crean_archivos():
    for respuesta in [
        f.grafico_serie_temporal(filtro=PPA_POLONIA),
        f.mapa_brotes(filtro=PPA_POLONIA),
    ]:
        ruta = re.search(r"Archivo creado: (.+\.png)", respuesta).group(1)
        assert os.path.getsize(ruta) > 0


def test_herramientas_de_smolagents():
    pytest.importorskip("smolagents")
    from epitools.agentes.herramientas import herramientas

    lista = herramientas()
    assert [h.name for h in lista] == [funcion.__name__ for funcion in f.FUNCIONES_AGENTE]
    tasas = next(h for h in lista if h.name == "tasas")
    assert tasas.inputs["politica"]["enum"] == ["suma", "ultimo_informe"]


def test_codeagent_ejecuta_herramientas_con_un_modelo_simulado():
    """Sin modelo real: el modelo simulado escribe el código que escribiría un LLM."""
    pytest.importorskip("smolagents")
    from smolagents.models import ChatMessage, MessageRole, Model

    from epitools.agentes.herramientas import crear_agente

    class ModeloSimulado(Model):
        def generate(self, messages, stop_sequences=None, **kwargs):
            codigo = (
                "Cuento los brotes por región.\n<code>\n"
                "respuesta = recuentos(por=['region'])\nfinal_answer(respuesta)\n</code>"
            )
            return ChatMessage(role=MessageRole.ASSISTANT, content=codigo)

    agente = crear_agente(ModeloSimulado(model_id="simulado"), max_pasos=2)
    respuesta = agente.run("¿Cuántos brotes hay en cada región?")
    assert "brotes" in respuesta and "Europe" in respuesta


def test_servidor_mcp_lista_y_ejecuta_herramientas(ruta_muestra, tmp_path):
    pytest.importorskip("mcp")
    import anyio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    parametros = StdioServerParameters(
        command=sys.executable,
        args=["-m", "epitools.agentes.servidor_mcp"],
        env={
            **os.environ,
            "EPITOOLS_DATOS": str(ruta_muestra),
            "EPITOOLS_SALIDAS": str(tmp_path / "mcp"),
        },
    )

    async def conversar():
        async with stdio_client(parametros) as (lectura, escritura):
            async with ClientSession(lectura, escritura) as sesion:
                await sesion.initialize()
                nombres = [h.name for h in (await sesion.list_tools()).tools]
                resultado = await sesion.call_tool("recuentos", {"por": ["region"]})
                return nombres, resultado.content[0].text

    nombres, texto = anyio.run(conversar)
    assert nombres == [funcion.__name__ for funcion in f.FUNCIONES_AGENTE]
    assert "brotes" in texto and "Europe" in texto
