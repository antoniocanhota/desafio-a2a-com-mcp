"""Log unico de requests do servidor MCP, em middleware ASGI.

Fica na frente do SDK, entao registra todo request recebido: tanto os que
chegam ate a tool quanto os recusados na borda (sem `_meta`, header divergente
do corpo etc.). Uma linha por request, no stderr, com o status HTTP devolvido.
"""

import json
import logging
import sys

from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger("central-de-salas.observabilidade")
log.setLevel(logging.INFO)
log.propagate = False
_handler = logging.StreamHandler(sys.stderr)
_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [mcp] %(message)s"))
log.addHandler(_handler)


def _resumo(corpo: bytes, headers: dict[bytes, bytes]) -> tuple[str, str, str]:
    """Extrai (method, id, traceparent) do corpo JSON-RPC; '-' quando ausente."""
    method = rid = "-"
    traceparent = headers.get(b"traceparent", b"").decode("latin-1") or "-"
    try:
        msg = json.loads(corpo)
    except ValueError:
        return method, rid, traceparent
    if isinstance(msg, dict):
        method = str(msg.get("method", "-"))
        rid = str(msg.get("id", "-"))
        params = msg.get("params")
        meta = params.get("_meta") if isinstance(params, dict) else None
        if isinstance(meta, dict) and meta.get("traceparent"):
            traceparent = str(meta["traceparent"])
    return method, rid, traceparent


class ObservadorDeRequests:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return

        # Le o corpo inteiro (mensagens JSON-RPC sao pequenas) e o reentrega ao SDK.
        partes: list[bytes] = []
        mais = True
        while mais:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                await self.app(scope, receive, send)
                return
            partes.append(msg.get("body", b""))
            mais = msg.get("more_body", False)
        corpo = b"".join(partes)
        entregue = False

        async def replay() -> Message:
            nonlocal entregue
            if not entregue:
                entregue = True
                return {"type": "http.request", "body": corpo, "more_body": False}
            return await receive()

        async def send_e_registra(msg: Message) -> None:
            if msg["type"] == "http.response.start":
                method, rid, traceparent = _resumo(corpo, dict(scope["headers"]))
                log.info(
                    "method=%s id=%s traceparent=%s status=%s",
                    method, rid, traceparent, msg["status"],
                )
            await send(msg)

        await self.app(scope, replay, send_e_registra)
