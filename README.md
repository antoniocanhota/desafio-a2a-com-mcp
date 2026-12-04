# A Ponte: agente A2A com MCP por dentro

Dois processos Python (SDK `mcp` 2.3.0 e `a2a-sdk` 1.4.0), sem LLM no caminho de execução:

- `servidor-mcp/`: servidor MCP de salas, Streamable HTTP em `:7301/mcp`.
- `agente/`: agente que é host MCP por dentro e servidor A2A (JSON-RPC) por fora, em `:7300/a2a`.

## Como rodar

Requisitos: [uv](https://docs.astral.sh/uv/) e Python 3.10+. A partir de um clone limpo:

```sh
uv sync
cp .env.example .env
```

Gere o segredo que sela o `requestState` (32 bytes) e coloque-o em `REQUEST_STATE_SECRET` no `.env`, ou exporte-o:

```sh
python3 -c "import secrets; print(secrets.token_hex(32))"
export REQUEST_STATE_SECRET=<valor gerado>
```

Em um terminal, o servidor MCP (o stderr dele registra método, id e `traceparent` de cada request):

```sh
uv run python servidor-mcp/main.py
```

Em outro, o agente (ele não usa o segredo; só o servidor MCP o lê):

```sh
uv run python agente/main.py
```

Todas as variáveis opcionais (portas, caminhos, `MCP_URL`) estão documentadas em `.env.example`.

MCP Inspector, com o servidor no ar:

```sh
npx @modelcontextprotocol/inspector --transport http --server-url http://localhost:7301/mcp
```

## Onde a ponte acontece

A ponte está em [agente/ponte.py](agente/ponte.py). O agente não usa o cliente do SDK MCP (que resolveria a elicitation por callback); [agente/mcp_cliente.py](agente/mcp_cliente.py) é um cliente HTTP fino que devolve o resultado cru. Em `PonteExecutor._aplicar`, quando `interpretar` devolve uma `Pausa` (o `input_required` do servidor), o `requestState` e a chave do `inputRequests` são guardados em `self._pausas[task_id]` e a Task vai para `TASK_STATE_INPUT_REQUIRED` com a mensagem `alternativas: ...`. O caminho de volta é `PonteExecutor._retomar`: o `SendMessage` com `taskId` e `escolha=<valor>` valida a escolha contra as alternativas guardadas e chama `_executar`, que repete o `tools/call` com id de JSON-RPC novo, `inputResponses` na mesma chave e o `requestState` ecoado sem ser aberto. `escolha=recusar` vira `action: decline` e a Task termina em `CANCELED`. O agente não tem regra de sala: conflito, política e alternativas (até 3, por capacidade crescente e depois `id`) são decisão do servidor MCP.

## Decisões técnicas

- **Proteção do `requestState`:** `RequestStateSecurity` do SDK, com AES-256-GCM (cifra autenticada, então qualquer alteração é detectada) e a chave vinda de `REQUEST_STATE_SECRET`, lida via `settings` (pydantic-settings; exige hex de exatamente 32 bytes, ou seja, 64 caracteres). O estado carrega o pedido inteiro, então o servidor não guarda nada entre o `input_required` e o retry, e o retry funciona depois de um restart com o mesmo segredo. Adulterado ou expirado, devolve `-32602`.
- **Validade:** 600 s (10 minutos) por padrão, configurável por `REQUEST_STATE_TTL` (em segundos, aceita 300 a 1800, a faixa que o enunciado exige).
- **Estado das Tasks:** em memória no agente. O `InMemoryTaskStore` do SDK guarda as Tasks, e o estado pausado (`PausaDaTask`, com o `requestState`) fica em um dicionário do `PonteExecutor` indexado por `task_id`. Fica fora do `Task` do SDK porque o `Task` é devolvido inteiro ao cliente A2A, e o `requestState` não pode vazar. Consequência: um restart do agente perde as Tasks e as pausas. O enunciado só exige que o `requestState` sobreviva a restart no servidor MCP.
- **Header `A2A-Version`:** o SDK assume v0.3 quando ele falta e recusa a chamada (`Version mismatch: actual='0.3', expected='1.0'`), mas o validador e os exemplos não o enviam. A classe `ContextoV1` em [agente/main.py](agente/main.py) usa o gancho oficial `context_builder` para tratar a ausência como `1.0`, a versão do card. O protocolo não foi reescrito.
- **`traceparent`:** o trace-id do header A2A é propagado a todos os requests MCP da Task, com span-id novo a cada request.
- **Formato visível ao cliente:** ids de Task e de contexto são UUIDs (os exemplos usam `task-<hex>`); o `status` traz `timestamp`; `SendMessage` em Task terminal é recusado com `-32004`, e com `taskId` desconhecido com `-32001`.
