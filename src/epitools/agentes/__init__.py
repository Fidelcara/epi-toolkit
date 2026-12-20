"""Exposición de epitools a agentes de IA: funciones de texto, herramientas de smolagents y MCP.

- `funciones`: las 12 funciones con parámetros sencillos y respuesta en texto.
- `herramientas`: esas funciones como herramientas de smolagents y `crear_agente`.
- `servidor_mcp`: servidor MCP por stdio (`epitools-mcp`).

`herramientas` y `servidor_mcp` necesitan el extra `agentes`; por eso no se
importan aquí.
"""

from epitools.agentes.funciones import FUNCIONES_AGENTE

__all__ = ["FUNCIONES_AGENTE"]
