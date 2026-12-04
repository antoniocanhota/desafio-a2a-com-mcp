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

Validador de conformidade (só stdlib; precisa dos dois processos acima no ar). Sai com código 0 só se as 36 verificações passarem:

```sh
python3 validador/validar.py --agente http://localhost:7300 --mcp http://localhost:7301
```

MCP Inspector, com o servidor no ar:

```sh
npx @modelcontextprotocol/inspector --transport http --server-url http://localhost:7301/mcp
```

## Onde a ponte acontece

A ponte está em [agente/ponte.py](agente/ponte.py). O agente não usa o cliente do SDK MCP (que resolveria a elicitation por callback); [agente/mcp_cliente.py](agente/mcp_cliente.py) é um cliente HTTP fino que devolve o resultado cru. Em `PonteExecutor._aplicar`, quando `interpretar` devolve uma `Pausa` (o `input_required` do servidor), o `requestState` e a chave do `inputRequests` são guardados em `self._pausas[task_id]` e a Task vai para `TASK_STATE_INPUT_REQUIRED` com a mensagem `alternativas: ...`. O caminho de volta é `PonteExecutor._retomar`: o `SendMessage` com `taskId` e `escolha=<valor>` valida a escolha contra as alternativas guardadas e chama `_executar`, que repete o `tools/call` com id de JSON-RPC novo, `inputResponses` na mesma chave e o `requestState` ecoado sem ser aberto. `escolha=recusar` vira `action: decline` e a Task termina em `CANCELED`. O agente não tem regra de sala: conflito, política e alternativas (até 3, por capacidade crescente e depois `id`) são decisão do servidor MCP.

## Decisões técnicas

- **Proteção do `requestState`:** `RequestStateSecurity` do SDK, com AES-256-GCM (cifra autenticada, então qualquer alteração é detectada) e a chave vinda de `REQUEST_STATE_SECRET`, lida via `settings` (pydantic-settings; exige hex de exatamente 32 bytes, ou seja, 64 caracteres). `reservar_sala` devolve o `InputRequiredResult` à mão (em vez do `Resolve` do SDK) e põe no estado o pedido original e as alternativas oferecidas; o `RequestStateBoundary` do SDK sela isso na saída, junto da expiração e de um digest SHA-256 dos argumentos, e verifica e abre na volta. No retry o servidor reconstrói o pedido a partir do próprio estado e aceita só uma escolha entre as alternativas seladas, sem recalcular nada. Por isso o retry conclui depois de um restart com o mesmo segredo, mesmo que as reservas em memória tenham mudado. (O `Resolve` recalculava as alternativas no retry e, se a pergunta tivesse mudado, perguntava de novo em vez de concluir.) Argumentos reenviados que divergem do digest selado são rejeitados (verificação 18). Adulterado ou expirado, devolve `-32602`.
- **Validade:** 600 s (10 minutos) por padrão, configurável por `REQUEST_STATE_TTL` (em segundos, aceita 300 a 1800, a faixa que o enunciado exige).
- **Estado das Tasks:** em memória no agente. O `InMemoryTaskStore` do SDK guarda as Tasks, e o estado pausado (`PausaDaTask`, com o `requestState`) fica em um dicionário do `PonteExecutor` indexado por `task_id`. Fica fora do `Task` do SDK porque o `Task` é devolvido inteiro ao cliente A2A, e o `requestState` não pode vazar. Consequência: um restart do agente perde as Tasks e as pausas. O enunciado só exige que o `requestState` sobreviva a restart no servidor MCP.
- **Header `A2A-Version`:** o SDK assume v0.3 quando ele falta e recusa a chamada (`Version mismatch: actual='0.3', expected='1.0'`), mas o validador e os exemplos não o enviam. A classe `ContextoV1` em [agente/main.py](agente/main.py) usa o gancho oficial `context_builder` para tratar a ausência como `1.0`, a versão do card. O protocolo não foi reescrito. Sem esse gancho, os 11 checks A2A que enviam mensagem falham.
- **`traceparent`:** fica preso à Task. Usa-se o do header da mensagem que a abriu, ou um gerado pelo agente se o cliente não mandou nenhum, e ele é guardado na `PausaDaTask`. Todos os requests MCP da Task, inclusive o retry depois da pausa, levam o mesmo trace-id, com span-id novo a cada request; o header da mensagem de continuação é ignorado.
- **Pedido fora do formato:** a Task termina em `TASK_STATE_REJECTED`, sem passar por `WORKING`, porque a recusa acontece antes de qualquer execução.
- **Histórico da Task:** o SDK só move o `status.message` para o `history` quando chega o status seguinte, então a última mensagem do agente (as alternativas, o erro da tool, a confirmação) ficaria só em `status.message`. O `TaskStoreComHistorico`, em [agente/main.py](agente/main.py), põe a mensagem corrente também no `history`, como em `exemplos/wire/09-a2a-get-task-input-required.json`, e descarta pelo `messageId` a cópia que o SDK acrescenta depois. Assim o `history` traz a conversa inteira, na ordem.
- **Formato visível ao cliente:** ids de Task e de contexto são UUIDs (os exemplos usam `task-<hex>`); o `status` traz `timestamp`; `SendMessage` em Task terminal é recusado com `-32004`, e com `taskId` desconhecido com `-32001`.

## Saída do validador

Com os dois processos no ar (`python3 validador/validar.py --agente http://localhost:7300 --mcp http://localhost:7301`), exit code 0:

```text
trace-id desta execucao: 3953b417b3f4d823c7becb7e479bb6ab
procure esse valor no stderr do servidor MCP para conferir a propagacao do traceparent.

PASS 01 tools/list traz as tres tools
PASS 02 toda tool tem inputSchema de objeto
PASS 03 listar_salas devolve structuredContent e o mesmo JSON em texto
PASS 04 _meta sem protocolVersion devolve -32602 e HTTP 400
PASS 05 _meta sem clientCapabilities devolve -32602 e HTTP 400
PASS 06 tool inexistente e recusada, por -32602 ou por isError
PASS 07 resources/read de politica://uso devolve a politica
PASS 08 resources/read de URI inexistente devolve -32602
PASS 09 sala inexistente devolve isError com a mensagem exata
PASS 10 fora da janela devolve isError com a mensagem exata
PASS 11 duracao acima de 2h devolve isError com a mensagem exata
PASS 12 intervalo invertido devolve isError com a mensagem exata
PASS 13 conflito devolve input_required com inputRequests e requestState
PASS 14 a elicitation e form mode e oferece as alternativas na ordem certa
PASS 15 conflito sem a capability elicitation devolve -32021 e HTTP 400
PASS 16 retry com inputResponses e requestState conclui a reserva
PASS 17 requestState adulterado e rejeitado com -32602
PASS 18 argumentos adulterados no retry nao tomam efeito
PASS 19 recusa conclui sem reservar e sem isError
PASS 20 conflito sem alternativa possivel devolve isError com a mensagem exata

PASS 21 agent card responde 200 no well-known com JSON
PASS 22 o card declara a interface JSON-RPC com url e versao 1.0
PASS 23 o card declara a skill reservar-sala
PASS 24 SendMessage com sala livre conclui a Task
PASS 25 o artifact chama reserva e traz a versao da politica
PASS 26 GetTask devolve id, contextId e estado corrente
PASS 27 SendMessage com sala ocupada pausa a Task
PASS 28 a Task pausada lista as alternativas na ordem certa
PASS 29 escolha fora do enum mantem a Task pausada
PASS 30 a continuacao conclui a Task na sala escolhida
PASS 31 SendMessage em Task terminal e recusado
PASS 32 a recusa termina a Task em CANCELED
PASS 33 duas Tasks pausadas ao mesmo tempo concluem cada uma com a sua reserva
PASS 34 nenhuma resposta A2A carrega o requestState
PASS 35 sala inexistente termina a Task em FAILED com a mensagem da tool
PASS 36 o agente e deterministico: o mesmo pedido produz a mesma pausa

resumo: 36 passaram, 0 falharam, de 36 verificacoes
```
