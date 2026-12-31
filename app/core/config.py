"""Read validated runtime settings from the environment."""

import json
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    database_url: SecretStr
    jwt_secret: SecretStr
    jwt_expires_minutes: int = Field(480, ge=1, le=1440)
    storage_root: Path = Path("storage")
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    app_timezone: str = "Africa/Cairo"
    upload_max_mb: int = Field(10, ge=1, le=15)
    upload_allowed_types: Annotated[list[str], NoDecode] = [
        "image/jpeg",
        "image/png",
        "application/pdf",
    ]
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = ""
    gemini_model_fallback: str = ""
    gemini_embedding_model: str = "gemini-embedding-001"
    llm_timeout_seconds: int = Field(30, ge=1, le=90)
    llm_max_retries: int = Field(3, ge=0, le=5)
    llm_max_tool_steps: int = Field(4, ge=1, le=8)
    extraction_max_attempts: int = Field(3, ge=1, le=5)
    chat_history_messages: int = Field(10, ge=1, le=50)
    tool_max_rows: int = Field(50, ge=1, le=100)
    rate_limit_enabled: bool = True
    api_docs_enabled: bool = True
    log_level: str = "INFO"

    @field_validator("cors_origins", "upload_allowed_types", mode="before")
    @classmethod
    def parse_list(cls, value):
        if isinstance(value, str):
            content = value.strip()
            return (
                json.loads(content)
                if content.startswith("[")
                else [item.strip() for item in content.split(",") if item.strip()]
            )
        return value

    @model_validator(mode="after")
    def check_configuration(self) -> "Settings":
        if len(self.jwt_secret.get_secret_value().encode()) < 32:
            raise ValueError("JWT_SECRET must be at least 32 bytes")
        if make_url(self.database_url.get_secret_value()).drivername != "postgresql+psycopg":
            raise ValueError("DATABASE_URL must use postgresql+psycopg")
        if bool(self.gemini_api_key.get_secret_value()) != bool(self.gemini_model):
            raise ValueError("Set both GEMINI_API_KEY and GEMINI_MODEL to enable Gemini")
        ZoneInfo(self.app_timezone)
        return self
