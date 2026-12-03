"""Configuração do agente, lida por pydantic-settings (env > .env > padrão)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    mcp_url: str = "http://127.0.0.1:7301/mcp"


settings = Settings()
