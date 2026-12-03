"""Agente A2A (JSON-RPC sobre HTTP, via a2a-sdk) que é host MCP por dentro.

Uso: python agente/main.py   (porta 7300, endpoint /a2a)
"""

import contextlib

import uvicorn
from a2a.server.context import ServerCallContext
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (
    DefaultServerCallContextBuilder,
    create_agent_card_routes,
    create_jsonrpc_routes,
)
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentProvider,
    AgentSkill,
)
from config import settings
from mcp_cliente import ClienteMCP
from ponte import PonteExecutor
from starlette.applications import Starlette
from starlette.requests import Request

URL_A2A = (
    settings.agente_url_publica
    or f"http://{settings.agente_host}:{settings.agente_port}{settings.agente_path}"
)

AGENT_CARD = AgentCard(
    name="Central de Salas",
    description="Reserva salas de reuniao da Hill Valley Tech.",
    provider=AgentProvider(
        organization="Hill Valley Tech", url="https://hillvalley.example"
    ),
    version="1.0.0",
    supported_interfaces=[
        AgentInterface(url=URL_A2A, protocol_binding="JSONRPC", protocol_version="1.0")
    ],
    capabilities=AgentCapabilities(
        streaming=False, push_notifications=False, extended_agent_card=False
    ),
    default_input_modes=["text/plain"],
    default_output_modes=["text/plain"],
    skills=[
        AgentSkill(
            id="reservar-sala",
            name="Reservar sala",
            description="Reserva uma sala em um intervalo. Se houver conflito, pergunta qual alternativa usar.",
            tags=["salas", "agenda"],
            input_modes=["text/plain"],
            output_modes=["text/plain"],
            examples=[
                "reservar sala=sala-garagem inicio=2026-11-03T14:00:00-03:00 fim=2026-11-03T15:00:00-03:00 responsavel=Marty"
            ],
        )
    ],
)


class ContextoV1(DefaultServerCallContextBuilder):
    """O SDK assume v0.3 quando falta o header `A2A-Version`. O validador e os exemplos do
    starter não o enviam, então a ausência do header é tratada como 1.0, a versão do card."""

    def build(self, request: Request) -> ServerCallContext:
        ctx = super().build(request)
        ctx.state["headers"].setdefault("a2a-version", "1.0")
        return ctx


mcp = ClienteMCP()
handler = DefaultRequestHandler(
    agent_executor=PonteExecutor(mcp),
    task_store=InMemoryTaskStore(),
    agent_card=AGENT_CARD,
)


@contextlib.asynccontextmanager
async def lifespan(_app: Starlette):
    yield
    await mcp.aclose()


app = Starlette(
    routes=[
        *create_agent_card_routes(AGENT_CARD),
        *create_jsonrpc_routes(
            handler, rpc_url=settings.agente_path, context_builder=ContextoV1()
        ),
    ],
    lifespan=lifespan,
)

if __name__ == "__main__":
    uvicorn.run(app, host=settings.agente_host, port=settings.agente_port)
