"""Servidor MCP de epitools: expone por stdio las 12 herramientas de `funciones.py`.

Uso (la ruta de datos se indica con una variable de entorno):

    EPITOOLS_DATOS=/ruta/infur_20261012.parquet epitools-mcp

Sirve para cualquier cliente MCP (OpenCode, smolagents, Claude Desktop...).
Requiere el extra `agentes`: `pip install "epitools[agentes]"`. Funciona con
mcp 1.x (FastMCP) y 2.x (MCPServer). Para usarlo desde smolagents con
`ToolCollection.from_mcp` hace falta mcp<2, porque mcpadapt 0.1.20 aún no es
compatible con mcp 2; con smolagents es más sencillo usar `herramientas()`.
"""

import matplotlib

matplotlib.use("Agg")  # el servidor no tiene pantalla: las figuras van a archivo

try:  # mcp 2.x
    from mcp.server.mcpserver import MCPServer
except ImportError:  # mcp 1.x, que necesita ToolCollection.from_mcp de smolagents (mcpadapt)
    from mcp.server.fastmcp import FastMCP as MCPServer

# Sin smolagents: el servidor solo necesita las funciones y el paquete mcp
from epitools.agentes.funciones import FUNCIONES_AGENTE, INSTRUCCIONES  # noqa: E402


def crear_servidor() -> MCPServer:
    """Servidor MCP con una herramienta por cada función de `FUNCIONES_AGENTE`."""
    servidor = MCPServer(name="epitools", instructions=INSTRUCCIONES)
    for funcion in FUNCIONES_AGENTE:
        servidor.add_tool(funcion)
    return servidor


def main() -> None:
    """Arranca el servidor por stdio (punto de entrada `epitools-mcp`)."""
    crear_servidor().run("stdio")


if __name__ == "__main__":
    main()
