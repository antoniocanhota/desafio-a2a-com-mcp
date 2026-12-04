from typing import Annotated

import dominio
import schemas
from config import settings
from mcp.server import MCPServer
from mcp.server.mcpserver import (
    AcceptedElicitation,
    Elicit,
    ElicitationResult,
    Resolve,
)
from mcp.server.request_state import RequestStateSecurity
from observabilidade import ObservadorDeRequests
from schemas import (
    ConflitoOut,
    Disponibilidade,
    EscolhaDeSala,
    ListaDeSalas,
    ReservaOut,
)

mcp = MCPServer(
    "central-de-salas",
    version="1.0.0",
    request_state_security=RequestStateSecurity(
        keys=[settings.request_state_secret.get_secret_value()],
        ttl=settings.request_state_ttl,
    ),
)


def escolha_de_sala(sala: str, inicio: str, fim: str) -> Elicit | None:
    opcoes = dominio.alternativas_para(sala, inicio, fim)
    if opcoes is None:
        return None
    return Elicit(schemas.MENSAGEM_OCUPADA, schemas.escolha_de_sala(opcoes))


@mcp.resource("politica://uso", name="politica-de-uso", mime_type="text/markdown")
def politica_de_uso() -> str:
    """Politica de uso das salas, com a versao na primeira linha."""
    return settings.politica_arquivo.read_text(encoding="utf-8")


@mcp.tool()
def listar_salas() -> ListaDeSalas:
    """Lista todas as salas com capacidade e recursos."""
    return ListaDeSalas.model_validate({"salas": dominio.carregar_salas()})


@mcp.tool()
def consultar_disponibilidade(sala: str, inicio: str, fim: str) -> Disponibilidade:
    """Diz se uma sala esta livre no intervalo, e quais reservas conflitam."""
    ini, f = dominio.validar_pedido(sala, inicio, fim)
    achadas = dominio.conflitos(sala, ini, f)
    return Disponibilidade(
        sala=sala,
        livre=not achadas,
        conflitos=[ConflitoOut.model_validate(r) for r in achadas],
    )


@mcp.tool()
def reservar_sala(
    sala: str,
    inicio: str,
    fim: str,
    responsavel: str,
    escolha: Annotated[ElicitationResult[EscolhaDeSala], Resolve(escolha_de_sala)],
) -> ReservaOut:
    """Reserva uma sala. Se o intervalo estiver ocupado, pergunta qual alternativa usar."""
    if not isinstance(escolha, AcceptedElicitation):
        return ReservaOut.recusada()
    if escolha.data is not None:
        sala = escolha.data.sala
    r = dominio.criar_reserva(sala, inicio, fim, responsavel)
    return ReservaOut.de(r, dominio.versao_politica())


if __name__ == "__main__":
    import uvicorn

    app = ObservadorDeRequests(
        mcp.streamable_http_app(
            streamable_http_path=settings.mcp_path,
            host=settings.mcp_host,
        )
    )
    uvicorn.run(app, host=settings.mcp_host, port=settings.mcp_port, access_log=False)
