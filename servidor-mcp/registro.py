"""Registro de cada request MCP recebido, em stderr.

Middleware do SDK: roda para toda mensagem que chega a um handler. Registra
método, id e o `traceparent` do `_meta` (ou `-` quando ausente), antes de
despachar.

Usa `logging` da stdlib em stderr, não `ctx.info/warning`: esses enviam
`notifications/message` ao cliente (capability depreciada, SEP-2577) e na
revisão 2026-07-28 são descartados sem opt-in do request. Requests recusados
antes dos handlers (ex.: `_meta` ausente) não passam por aqui.
"""

import logging
import sys
from typing import Any

from mcp.server.context import CallNext, HandlerResult, ServerRequestContext

log = logging.getLogger("central-de-salas.requests")
log.setLevel(logging.INFO)
log.propagate = False
_handler = logging.StreamHandler(sys.stderr)
_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [mcp] %(message)s"))
log.addHandler(_handler)


async def registrar_request(ctx: ServerRequestContext[Any, Any], call_next: CallNext) -> HandlerResult:
    traceparent = (ctx.meta or {}).get("traceparent") or "-"
    log.info("method=%s id=%s traceparent=%s", ctx.method, ctx.request_id, traceparent)
    return await call_next(ctx)
