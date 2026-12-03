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


async def registrar_request(
    ctx: ServerRequestContext[Any, Any], call_next: CallNext
) -> HandlerResult:
    traceparent = (ctx.meta or {}).get("traceparent") or "-"
    log.info("method=%s id=%s traceparent=%s", ctx.method, ctx.request_id, traceparent)
    return await call_next(ctx)
