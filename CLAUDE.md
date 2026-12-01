# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

MBA course challenge: build an MCP server for meeting-room booking plus an A2A agent that is an MCP host internally and an A2A server externally. Focus is protocol correctness, not the domain (5 rooms, JSON data). No LLM may be used in the agent's execution path; behavior must be deterministic.

## Structure

- `agente/`: A2A agent that is also an MCP host (port 7300, JSON-RPC at `/a2a`).
- `dados/`: domain data. Read-only.
- `exemplos/wire/`: reference request/response JSON for each MCP and A2A step. Read-only.
- `servidor-mcp/`: MCP server (port 7301, Streamable HTTP at `/mcp`).
- `validador/`: conformance client (`validar.py`). Read-only.

## Commands

- Inspect the MCP server: `uv run mcp dev servidor-mcp/main.py`
- Run the validator (stdlib only, needs both processes up): `python3 validador/validar.py --agente http://localhost:7300 --mcp http://localhost:7301`
  - 36 checks: first 20 hit the MCP server directly, last 16 hit the A2A agent. Exit code 0 only if all pass.
- Generate the signing secret: `python3 -c "import secrets; print(secrets.token_hex(32))"` and export it as `REQUEST_STATE_SECRET` (never commit the value; `.env` is gitignored).
- No test or lint tooling is configured; the validator is the conformance test.

## Hard constraints

- Do NOT modify `dados/`, `exemplos/` or `validador/`. `exemplos/wire/*.json` hold the exact request/response wire shapes for both protocols; use them as the reference.
- Ports/paths (defaults, env-overridable): MCP server `7301` at `/mcp` (Streamable HTTP); A2A agent `7300`, JSON-RPC at `/a2a`, card at `/.well-known/agent-card.json`. A2A v1.0, JSON-RPC binding.
- Dependencies must be pinned to exact versions in `pyproject.toml`.
- Any value read from an environment variable must come from `settings` (pydantic-settings, `servidor-mcp/config.py`). Never call `os.environ`/`os.getenv` elsewhere; add a typed field to `Settings` instead.
- When adding or changing a setting, update `.env.example` (documented; copied to `.env` per the README).
- Run `git commit` (or `git commit --amend`) only when the user explicitly asks for it in the current request. Never commit automatically.
