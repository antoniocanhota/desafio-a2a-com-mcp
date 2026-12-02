import dominio
from config import settings
from mcp.server import MCPServer
from schemas import ConflitoOut, Disponibilidade, ListaDeSalas, ReservaOut, SalaOut

mcp = MCPServer("central-de-salas", version="1.0.0")


@mcp.resource("politica://uso", name="politica-de-uso", mime_type="text/markdown")
def politica_de_uso() -> str:
    """Politica de uso das salas, com a versao na primeira linha."""
    return settings.politica_arquivo.read_text(encoding="utf-8")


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


@mcp.tool()
def reservar_sala(sala: str, inicio: str, fim: str, responsavel: str) -> ReservaOut:
    """Reserva uma sala. Se o intervalo estiver ocupado, pergunta qual alternativa usar."""
    r = dominio.criar_reserva(sala, inicio, fim, responsavel)
    return ReservaOut(
        reserva=r["id"],
        sala=sala,
        inicio=inicio,
        fim=fim,
        responsavel=responsavel,
        politica=dominio.versao_politica(),
    )


if __name__ == "__main__":
    mcp.run(
        "streamable-http",
        host=settings.mcp_host,
        port=settings.mcp_port,
        streamable_http_path=settings.mcp_path,
    )
