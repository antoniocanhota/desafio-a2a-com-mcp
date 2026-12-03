"""Configuração do agente, lida por pydantic-settings (env > .env > padrão)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    mcp_url: str = "http://127.0.0.1:7301/mcp"
    agente_host: str = "127.0.0.1"
    agente_port: int = 7300
    agente_path: str = "/a2a"
    # URL pública do endpoint A2A, publicada no Agent Card. Vazia = derivada de host/porta/path.
    agente_url_publica: str = ""


settings = Settings()
