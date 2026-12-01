import json
import os
from pathlib import Path

from mcp.server import MCPServer
from schemas import ListaDeSalas, SalaOut

DADOS = Path(__file__).resolve().parent.parent / "dados"

mcp = MCPServer("central-de-salas", version="1.0.0")


@mcp.tool()
def listar_salas() -> ListaDeSalas:
    """Lista todas as salas com capacidade e recursos."""
    salas = json.loads((DADOS / "salas.json").read_text(encoding="utf-8"))
    return ListaDeSalas(salas=[SalaOut(**s) for s in salas])


if __name__ == "__main__":
    mcp.run(
        "streamable-http",
        host=os.environ.get("MCP_HOST", "127.0.0.1"),
        port=int(os.environ.get("MCP_PORT", "7301")),
        streamable_http_path=os.environ.get("MCP_PATH", "/mcp"),
    )
