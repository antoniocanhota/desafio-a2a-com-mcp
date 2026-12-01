import json

from config import settings
from mcp.server import MCPServer
from schemas import ListaDeSalas, SalaOut

mcp = MCPServer("central-de-salas", version="1.0.0")


@mcp.tool()
def listar_salas() -> ListaDeSalas:
    """Lista todas as salas com capacidade e recursos."""
    salas = json.loads((settings.dados_dir / "salas.json").read_text(encoding="utf-8"))
    return ListaDeSalas(salas=[SalaOut(**s) for s in salas])


if __name__ == "__main__":
    mcp.run(
        "streamable-http",
        host=settings.mcp_host,
        port=settings.mcp_port,
        streamable_http_path=settings.mcp_path,
    )
