## Como rodar

### Configuração

As variáveis de ambiente estão documentadas em `.env.example`, com seus valores padrão. Copie o arquivo para `.env` e ajuste o que precisar:

```sh
cp .env.example .env
```

### Servidor MCP

```sh
uv run python servidor-mcp/main.py
```

#### MCP Inspector

Com o servidor rodando, em outro terminal:

```sh
npx @modelcontextprotocol/inspector --transport http --server-url http://localhost:7301/mcp
```
