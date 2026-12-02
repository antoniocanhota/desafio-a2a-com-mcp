import dominio
from config import settings
from mcp.server import MCPServer
from schemas import ConflitoOut, Disponibilidade, ListaDeSalas, SalaOut

mcp = MCPServer("central-de-salas", version="1.0.0")


@mcp.tool()
def listar_salas() -> ListaDeSalas:
    """Lista todas as salas com capacidade e recursos."""
    return ListaDeSalas(salas=[SalaOut(**s) for s in dominio.carregar_salas()])


@mcp.tool()
def consultar_disponibilidade(sala: str, inicio: str, fim: str) -> Disponibilidade:
    """Diz se uma sala esta livre no intervalo, e quais reservas conflitam."""
    ini, f = dominio.validar_pedido(sala, inicio, fim)
    achadas = dominio.conflitos(sala, ini, f)
    return Disponibilidade(
        sala=sala,
        livre=not achadas,
        conflitos=[ConflitoOut(**{k: r[k] for k in ConflitoOut.model_fields}) for r in achadas],
    )


if __name__ == "__main__":
    mcp.run(
        "streamable-http",
        host=settings.mcp_host,
        port=settings.mcp_port,
        streamable_http_path=settings.mcp_path,
    )
