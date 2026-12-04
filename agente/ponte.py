"""A ponte: traduz entre a Task do A2A e o MRTR do MCP.

Não há regra de sala aqui. Conflito, política e alternativas são decisão do
servidor MCP; o agente só converte protocolo.

- MCP `input_required`  -> Task em TASK_STATE_INPUT_REQUIRED (`_aplicar`), com o
  `requestState` e o `traceparent` guardados em `self._pausas`, por Task.
- `escolha=<valor>`     -> `_retomar` repete o tools/call original com id novo,
  `inputResponses` e o `requestState` ecoado sem abrir.

O estado pausado fica no executor, e não no `Task` do SDK, porque o Task é
devolvido ao cliente A2A inteiro (inclusive `metadata`) e o requestState não pode
vazar.
"""

import json
import re
from dataclasses import dataclass

from a2a.helpers.proto_helpers import new_task_from_user_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import Part
from mcp_cliente import ClienteMCP, ErroMCP, Pausa, traceparent_novo

TOOL_RESERVA = "reservar_sala"
CAMPOS_ARTIFACT = ("reserva", "sala", "inicio", "fim", "responsavel")
_PARES = re.compile(r"(\w+)=(.*?)(?=\s+\w+=|$)")


@dataclass
class PausaDaTask:
    """Estado interrompido de uma Task: o que é preciso para repetir o tools/call."""

    argumentos: dict
    chave: str
    alternativas: list[str]
    request_state: str  # opaco: guardar e ecoar
    traceparent: str  # o da mensagem que abriu a Task: todos os requests MCP dela o reaproveitam


def _pares(texto: str) -> dict[str, str]:
    return dict(_PARES.findall(texto.strip()))


def interpretar_pedido(texto: str) -> dict | None:
    if not texto.strip().startswith("reservar "):
        return None
    p = _pares(texto.strip()[len("reservar "):])
    if not {"sala", "inicio", "fim", "responsavel"} <= p.keys():
        return None
    return {k: p[k] for k in ("sala", "inicio", "fim", "responsavel")}


def _texto(resultado: dict) -> str:
    return " ".join(p.get("text", "") for p in resultado.get("content", []))


def _msg(u: TaskUpdater, texto: str):
    return u.new_agent_message([Part(text=texto)])


class PonteExecutor(AgentExecutor):
    def __init__(self, mcp: ClienteMCP):
        self._mcp = mcp
        self._pausas: dict[str, PausaDaTask] = {}  # task_id -> estado pausado

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        texto = context.get_user_input()
        headers = context.call_context.state.get("headers", {})
        retomando = context.task_id in self._pausas
        if not retomando:
            await event_queue.enqueue_event(new_task_from_user_message(context.message))  # SUBMITTED
        u = TaskUpdater(event_queue, context.task_id, context.context_id)
        if retomando:
            await u.start_work()
            await self._retomar(u, context.task_id, texto)
            return
        pedido = interpretar_pedido(texto)
        if pedido is None:
            # recusado antes de qualquer trabalho: REJECTED, não WORKING -> FAILED
            await u.reject(
                _msg(u, "Pedido invalido: use reservar sala=<id> inicio=<iso8601> fim=<iso8601> responsavel=<nome>")
            )
            return
        await u.start_work()
        # ligado à Task: o do cliente, ou um gerado aqui quando ele não mandou nenhum
        traceparent = headers.get("traceparent") or traceparent_novo()
        await self._executar(u, pedido, traceparent)

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        self._pausas.pop(context.task_id, None)
        await TaskUpdater(event_queue, context.task_id, context.context_id).cancel()

    async def _retomar(self, u: TaskUpdater, task_id: str, texto: str) -> None:
        """Task pausada: aplica `escolha=<valor>` e repete o tools/call."""
        pausa = self._pausas[task_id]
        escolha = _pares(texto).get("escolha")
        if escolha is None or (escolha != "recusar" and escolha not in pausa.alternativas):
            # mantém a pausa: mesma Task, mesmo requestState, mesma lista
            await u.requires_input(_msg(u, "alternativas: " + ", ".join(pausa.alternativas)))
            return
        del self._pausas[task_id]
        resposta = {"action": "decline"} if escolha == "recusar" else {"action": "accept", "content": {"sala": escolha}}
        # o traceparent da continuação é ignorado: vale o da Task
        await self._executar(u, pausa.argumentos, pausa.traceparent, {pausa.chave: resposta}, pausa.request_state)

    async def _executar(
        self,
        u: TaskUpdater,
        argumentos: dict,
        tp: str,
        input_responses: dict | None = None,
        request_state: str | None = None,
    ) -> None:
        try:
            if input_responses is None:
                # descoberta em runtime, antes da primeira chamada da Task
                if TOOL_RESERVA not in await self._mcp.listar_tools(tp):
                    await u.failed(_msg(u, f"Servidor MCP nao expoe {TOOL_RESERVA}"))
                    return
            politica = await self._mcp.ler_politica(tp)
            resultado = await self._mcp.chamar_tool(
                TOOL_RESERVA, argumentos, input_responses=input_responses, request_state=request_state, traceparent=tp
            )
        except ErroMCP as e:
            await u.failed(_msg(u, f"Erro do servidor MCP: {e}"))
            return
        except Exception as e:  # rede, JSON inválido etc.
            await u.failed(_msg(u, f"Servidor MCP indisponivel: {e}"))
            return
        await self._aplicar(u, argumentos, resultado, politica, tp)

    async def _aplicar(self, u: TaskUpdater, argumentos: dict, resultado: "Pausa | dict", politica: str, tp: str) -> None:
        if isinstance(resultado, Pausa):
            self._pausas[u.task_id] = PausaDaTask(
                argumentos, resultado.chave, resultado.alternativas, resultado.request_state, tp
            )
            await u.requires_input(_msg(u, "alternativas: " + ", ".join(resultado.alternativas)))
            return
        if resultado.get("isError"):
            await u.failed(_msg(u, _texto(resultado)))
            return
        dados = resultado.get("structuredContent") or {}
        if dados.get("reservado") is False:
            await u.cancel(_msg(u, dados.get("motivo") or "Reserva recusada."))
            return
        conteudo = {k: dados[k] for k in CAMPOS_ARTIFACT if k in dados} | {"politica": politica}
        await u.add_artifact([Part(text=json.dumps(conteudo, ensure_ascii=False))], name="reserva")
        await u.complete(_msg(u, f"Reserva {conteudo.get('reserva')} confirmada na {conteudo.get('sala')}."))
