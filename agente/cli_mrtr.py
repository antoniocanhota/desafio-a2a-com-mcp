"""Agente como cliente MCP puro: roda o ciclo de MRTR respondendo na mão.

Uso: python agente/cli_mrtr.py sala=<id> inicio=<iso> fim=<iso> responsavel=<nome> [--trace-id <32 hex>]
"""

import argparse
import asyncio
import json

from mcp_cliente import ClienteMCP, ErroMCP, Pausa, traceparent_novo


async def main(args: argparse.Namespace) -> int:
    pedido = dict(p.split("=", 1) for p in args.pedido)
    tp = traceparent_novo(args.trace_id)
    cliente = ClienteMCP()
    try:
        tools = await cliente.listar_tools(tp)
        print("tools:", ", ".join(tools))
        if "reservar_sala" not in tools:
            print("servidor nao expoe reservar_sala")
            return 1
        print("politica:", await cliente.ler_politica(tp))

        r = await cliente.chamar_tool("reservar_sala", pedido, traceparent=tp)
        if isinstance(r, Pausa):
            print("alternativas:", ", ".join(r.alternativas))
            while True:
                resp = input("escolha=").strip()
                if resp == "recusar":
                    ir = {"action": "decline"}
                    break
                if resp in r.alternativas:
                    ir = {"action": "accept", "content": {"sala": resp}}
                    break
                print("fora do enum; alternativas:", ", ".join(r.alternativas))
            # mesma chave, requestState intacto; o id novo vem do cliente
            r = await cliente.chamar_tool(
                "reservar_sala",
                pedido,
                input_responses={r.chave: ir},
                request_state=r.request_state,
                traceparent=tp,
            )
        print(json.dumps(r.get("structuredContent", r), ensure_ascii=False, indent=2))
        return 1 if r.get("isError") else 0
    except ErroMCP as e:
        print("erro de protocolo:", e)
        return 1
    finally:
        await cliente.aclose()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("pedido", nargs="+")
    ap.add_argument("--trace-id")
    raise SystemExit(asyncio.run(main(ap.parse_args())))
