"""Cliente MCP fino sobre HTTP, sem o cliente do SDK.

O cliente do SDK resolve `input_required` por callback e esconderia a pausa do
chamador. Aqui o resultado volta cru: `interpretar` devolve `Pausa` quando o
servidor pede informação, e quem chama decide o que fazer.

Nenhum estado de protocolo é guardado entre chamadas: cada request leva
`_meta` completo, e o `requestState` é só guardado e ecoado, nunca aberto.
"""

import itertools
import json
import secrets
from dataclasses import dataclass

import httpx2
from config import settings

PROTOCOL_VERSION = "2026-07-28"
META = "io.modelcontextprotocol/"
POLITICA_URI = "politica://uso"


class ErroMCP(Exception):
    """Erro de protocolo (`error` do JSON-RPC) ou HTTP inesperado."""

    def __init__(self, code: int, message: str, data=None):
        super().__init__(f"[{code}] {message}")
        self.code, self.message, self.data = code, message, data


@dataclass
class Pausa:
    """O servidor terminou a resposta pedindo informação (MRTR)."""

    chave: str
    mensagem: str
    alternativas: list[str]
    request_state: str  # opaco: guardar e ecoar, nunca abrir


def interpretar(result: dict) -> "Pausa | dict":
    if result.get("resultType") != "input_required":
        return result
    (chave, req), = result["inputRequests"].items()
    prop = req["params"]["requestedSchema"]["properties"]["sala"]
    alternativas = prop.get("enum") or [prop["const"]]
    return Pausa(chave, req["params"].get("message", ""), alternativas, result["requestState"])


def traceparent_novo(trace_id: str | None = None) -> str:
    """traceparent com span-id novo; o trace-id é preservado quando informado."""
    return f"00-{trace_id or secrets.token_hex(16)}-{secrets.token_hex(8)}-01"


def trace_id_de(traceparent: str | None) -> str | None:
    partes = (traceparent or "").split("-")
    return partes[1] if len(partes) == 4 and len(partes[1]) == 32 else None


class ClienteMCP:
    def __init__(self, url: str | None = None):
        self._url = url or settings.mcp_url
        self._http = httpx2.AsyncClient(timeout=15)
        self._ids = itertools.count(1)  # id de JSON-RPC novo a cada request

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _chamar(self, metodo: str, params: dict, traceparent: str | None, nome: str | None = None) -> dict:
        meta = {
            META + "protocolVersion": PROTOCOL_VERSION,
            META + "clientInfo": {"name": "agente-central-de-salas", "version": "1.0.0"},
            META + "clientCapabilities": {"elicitation": {"form": {}}},
        }
        if traceparent:
            meta["traceparent"] = traceparent_novo(trace_id_de(traceparent))
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL_VERSION,
            "Mcp-Method": metodo,
        }
        if nome:
            headers["Mcp-Name"] = nome
        corpo = {
            "jsonrpc": "2.0",
            "id": next(self._ids),
            "method": metodo,
            "params": {**params, "_meta": meta},
        }
        resp = await self._http.post(self._url, json=corpo, headers=headers)
        msg = _ler_corpo(resp)
        if "error" in msg:
            e = msg["error"]
            raise ErroMCP(e["code"], e["message"], e.get("data"))
        if resp.status_code >= 400:
            raise ErroMCP(resp.status_code, resp.text)
        return msg["result"]

    async def listar_tools(self, traceparent: str | None = None) -> list[str]:
        r = await self._chamar("tools/list", {}, traceparent)
        return [t["name"] for t in r["tools"]]

    async def ler_politica(self, traceparent: str | None = None) -> str:
        """Lê o resource e devolve a versão declarada na primeira linha."""
        r = await self._chamar("resources/read", {"uri": POLITICA_URI}, traceparent, POLITICA_URI)
        primeira = r["contents"][0]["text"].splitlines()[0]
        return primeira.split(":", 1)[1].strip()

    async def chamar_tool(
        self,
        nome: str,
        argumentos: dict,
        *,
        input_responses: dict | None = None,
        request_state: str | None = None,
        traceparent: str | None = None,
    ) -> "Pausa | dict":
        params: dict = {"name": nome, "arguments": argumentos}
        if input_responses is not None:
            params["inputResponses"] = input_responses
        if request_state is not None:
            params["requestState"] = request_state
        return interpretar(await self._chamar("tools/call", params, traceparent, nome))


def _ler_corpo(resp: httpx2.Response) -> dict:
    if "text/event-stream" in resp.headers.get("content-type", ""):
        for linha in resp.text.splitlines():
            if linha.startswith("data:"):
                return json.loads(linha[5:])
        raise ErroMCP(resp.status_code, "SSE sem data")
    try:
        return resp.json()
    except ValueError:
        raise ErroMCP(resp.status_code, resp.text)
