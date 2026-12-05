"""Environment settings loaded only when the application starts."""

from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    neo4j_uri: str = "bolt://127.0.0.1:7687"
    neo4j_username: str = "neo4j"
    neo4j_password: SecretStr = Field(min_length=8)
    neo4j_database: str = "neo4j"
    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-20b"

    @field_validator("neo4j_uri")
    @classmethod
    def valid_uri(cls, value: str) -> str:
        if not value.startswith(
            ("bolt://", "bolt+s://", "bolt+ssc://", "neo4j://", "neo4j+s://", "neo4j+ssc://")
        ):
            raise ValueError("NEO4J_URI must use a supported Bolt or Neo4j scheme")
        return value
