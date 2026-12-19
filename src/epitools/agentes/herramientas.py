"""Herramientas de epitools para smolagents y creación de un agente con un modelo local.

Requiere el extra `agentes`: `pip install "epitools[agentes]"`.

Ejemplo con un modelo servido por Ollama en el propio equipo:

    import os
    os.environ["EPITOOLS_DATOS"] = "datos/infur_20261012.parquet"
    agente = crear_agente("ollama_chat/qwen2.5-coder:14b")
    agente.run("¿Cuántos brotes de peste porcina africana en jabalíes notificó Polonia en 2024?")
"""

from typing import Literal

from smolagents import CodeAgent, LiteLLMModel, Model, ToolCallingAgent, tool

from epitools.agentes.funciones import FUNCIONES_AGENTE

INSTRUCCIONES = (
    "Analizas brotes de enfermedades animales de WAHIS (WOAH) con las herramientas de "
    "epitools. Comprueba primero el filtro con filtrar_brotes. Una fila no es un brote: "
    "usa recuentos para contar brotes. Responde con los números que devuelven las "
    "herramientas, indica los avisos y la carpeta donde se guardó cada resultado."
)


def herramientas() -> list:
    """Las 12 funciones de `funciones.py` convertidas en herramientas de smolagents."""
    return [tool(funcion) for funcion in FUNCIONES_AGENTE]


def crear_agente(
    modelo: str | Model = "ollama_chat/qwen2.5-coder:14b",
    api_base: str | None = "http://localhost:11434",
    tipo: Literal["codigo", "herramientas"] = "codigo",
    num_ctx: int = 16384,
    max_pasos: int = 10,
    verbosidad: int = 1,
):
    """Crea un agente de smolagents con las herramientas de epitools.

    Args:
        modelo: Identificador de LiteLLM (por ejemplo "ollama_chat/qwen2.5-coder:14b")
            o un modelo de smolagents ya creado.
        api_base: Dirección del servidor del modelo (Ollama por defecto).
        tipo: "codigo" (CodeAgent: el modelo escribe Python que llama a las
            herramientas; suele necesitar menos pasos, ver CodeAct, Wang et al.
            2024) o "herramientas" (ToolCallingAgent: llamadas JSON).
        num_ctx: Tamaño de contexto para Ollama (su valor por defecto, 2048,
            se queda corto para las descripciones de las herramientas).
        max_pasos: Número máximo de pasos del agente.
        verbosidad: Lo que muestra el agente mientras trabaja: 0 solo errores,
            1 cada paso (por defecto), 2 también los mensajes al modelo.

    Returns:
        Agente listo para `agente.run(pregunta)`.

    No hace: no aísla la ejecución del código. Con `tipo="codigo"` y modelos
    no fiables, usa `executor_type="docker"` de smolagents.
    """
    if isinstance(modelo, str):
        modelo = LiteLLMModel(model_id=modelo, api_base=api_base, num_ctx=num_ctx)
    clase = CodeAgent if tipo == "codigo" else ToolCallingAgent
    return clase(
        tools=herramientas(),
        model=modelo,
        max_steps=max_pasos,
        instructions=INSTRUCCIONES,
        verbosity_level=verbosidad,
    )
