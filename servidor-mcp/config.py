"""Configuração centralizada do servidor MCP.

Lida e validada por pydantic-settings: variáveis de ambiente têm precedência
sobre o `.env` (lido do diretório de execução), que tem precedência sobre os
padrões. Caminhos relativos são relativos ao diretório de execução.
"""

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    salas_arquivo: Path = Path("dados/salas.json")
    reservas_arquivo: Path = Path("dados/reservas.json")
    politica_arquivo: Path = Path("dados/politica-de-uso.md")
    mcp_host: str = "127.0.0.1"
    mcp_port: int = Field(7301, ge=1, le=65535)
    mcp_path: str = "/mcp"
    request_state_secret: SecretStr = Field(min_length=32)
    request_state_ttl: float = Field(600.0, ge=300, le=1800)


settings = Settings()
