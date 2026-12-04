import json

import dominio
import schemas
from config import settings
from mcp.server import MCPServer
from mcp.server.elicitation import render_elicitation_schema
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.request_state import RequestStateSecurity
from mcp.shared.exceptions import MCPError
from mcp_types import (
    MISSING_REQUIRED_CLIENT_CAPABILITY,
    ElicitRequest,
    ElicitRequestFormParams,
    InputRequiredResult,
)
from observabilidade import ObservadorDeRequests
from schemas import (
    ConflitoOut,
    Disponibilidade,
    ListaDeSalas,
    ReservaOut,
)

# Chave da única entrada de `inputRequests`; o cliente a devolve em `inputResponses`.
CHAVE_ESCOLHA = "escolha"

mcp = MCPServer(
    "central-de-salas",
    version="1.0.0",
    request_state_security=RequestStateSecurity(
        keys=[settings.request_state_secret.get_secret_value()],
        ttl=settings.request_state_ttl,
    ),
)


def _exigir_elicitation_form(ctx: Context) -> None:
    """-32021 se o cliente não declarou elicitation em form mode neste request.

    Mesma regra do SDK (`_require_capability`): `elicitation: {}`, a forma de antes
    dos modos, conta como form; só `url` não conta.
    """
    caps = ctx.client_capabilities
    eli = caps.elicitation if caps is not None else None
    if eli is not None and (eli.form is not None or eli.url is None):
        return
    raise MCPError(
        code=MISSING_REQUIRED_CLIENT_CAPABILITY,
        message="Client did not declare the form elicitation capability required by reservar_sala",
        data={"requiredCapabilities": {"elicitation": {"form": {}}}},
    )


def _pedir_escolha(estado: dict) -> InputRequiredResult:
    """`input_required` com a elicitation das alternativas e o estado a selar.

    O `RequestStateBoundary` do SDK sela (AES-GCM, com expiração e preso ao digest
    dos argumentos) o `request_state` na saída e o verifica e abre na volta.
    """
    pergunta = ElicitRequest(
        params=ElicitRequestFormParams(
            message=schemas.MENSAGEM_OCUPADA,
            requested_schema=render_elicitation_schema(
                schemas.escolha_de_sala(estado["alternativas"])
            ),
        )
    )
    return InputRequiredResult(
        input_requests={CHAVE_ESCOLHA: pergunta},
        request_state=json.dumps(estado, separators=(",", ":")),
    )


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
    ctx: Context,
) -> ReservaOut | InputRequiredResult:
    """Reserva uma sala. Se o intervalo estiver ocupado, pergunta qual alternativa usar."""
    if ctx.request_state is None:
        # 1a rodada: decide com os dados atuais e, se houver conflito, sela o pedido
        # e as alternativas oferecidas no requestState.
        opcoes = dominio.alternativas_para(sala, inicio, fim)  # ToolError sem alternativa
        if opcoes is None:
            r = dominio.criar_reserva(sala, inicio, fim, responsavel)
            return ReservaOut.de(r, dominio.versao_politica())
        _exigir_elicitation_form(ctx)
        pedido = {"sala": sala, "inicio": inicio, "fim": fim, "responsavel": responsavel}
        return _pedir_escolha({"pedido": pedido, "alternativas": opcoes})

    # Retry: o estado já chegou verificado e aberto. O pedido e as alternativas vêm
    # dele, não de recálculo nem dos argumentos reenviados, então o retry vale mesmo
    # depois de um restart que tenha mudado as reservas em memória.
    estado = json.loads(ctx.request_state)
    pedido = estado["pedido"]
    resposta = (ctx.input_responses or {}).get(CHAVE_ESCOLHA)
    if resposta is None:
        _exigir_elicitation_form(ctx)
        return _pedir_escolha(estado)  # retry sem resposta: repete a mesma pergunta
    if getattr(resposta, "action", None) != "accept":
        return ReservaOut.recusada()  # decline ou cancel
    escolhida = (getattr(resposta, "content", None) or {}).get("sala")
    if escolhida not in estado["alternativas"]:
        raise ToolError("Escolha fora das alternativas oferecidas")
    r = dominio.criar_reserva(escolhida, pedido["inicio"], pedido["fim"], pedido["responsavel"])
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
