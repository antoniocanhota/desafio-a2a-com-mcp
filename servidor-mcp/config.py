"""Configuração centralizada do servidor MCP.

Lida e validada por pydantic-settings: variáveis de ambiente têm precedência
sobre o `.env` (lido do diretório de execução), que tem precedência sobre os
padrões. Caminhos relativos são relativos ao diretório de execução.
"""

from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    salas_arquivo: Path = Path("dados/salas.json")
    reservas_arquivo: Path = Path("dados/reservas.json")
    politica_arquivo: Path = Path("dados/politica-de-uso.md")
    mcp_host: str = "127.0.0.1"
    mcp_port: int = Field(7301, ge=1, le=65535)
    mcp_path: str = "/mcp"
    request_state_secret: SecretStr
    request_state_ttl: float = Field(600.0, ge=300, le=1800)

    @field_validator("request_state_secret")
    @classmethod
    def _segredo_de_ao_menos_32_bytes(cls, v: SecretStr) -> SecretStr:
        """Hex de no mínimo 32 bytes reais (64 caracteres); contar caracteres aceitaria só 16 bytes."""
        try:
            n = len(bytes.fromhex(v.get_secret_value()))
        except ValueError:
            raise ValueError("deve ser hexadecimal (python3 -c 'import secrets; print(secrets.token_hex(32))')") from None
        if n < 32:
            raise ValueError(f"deve ter no mínimo 32 bytes (64 caracteres hex), tem {n}")
        return v


settings = Settings()
