"""Lanzador del servidor MCP de epitools (el código está en `epitools.agentes.servidor_mcp`).

EPITOOLS_DATOS=/ruta/infur_20261012.parquet python mcp_server/servidor.py
"""

from epitools.agentes.servidor_mcp import main

if __name__ == "__main__":
    main()
