import secrets
from functools import lru_cache
from typing import Literal, Optional, Union

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "production"] = "development"
    log_level: str = "INFO"

    # AI provider selection (supports AI Studio key now, Vertex AI on GCP later)
    ai_provider: Literal["auto", "gemini_api", "vertexai"] = "auto"
    gemini_api_key: Optional[SecretStr] = None
    use_vertexai: bool = False
    google_cloud_project: Optional[str] = None
    vertex_location: str = "us-central1"

    gemini_live_model: str = "gemini-3.8-live"
    gemini_live_fallback_model: str = "gemini-2.5-flash-native-audio-preview-12-2025"
    gemini_vertex_fallback_model: str = "gemini-live-2.5-flash-native-audio"
    gemini_api_version: str = "v1alpha"
    gemini_voice_name: str = "Aoede"

    # Security
    session_secret: SecretStr = Field(default_factory=lambda: SecretStr(secrets.token_hex(32)))
    session_secret_explicit: bool = False
    session_ttl_seconds: int = 28800  # 8-hour branch shift
    require_manager_pin: bool = False
    manager_pin: SecretStr = Field(default_factory=lambda: SecretStr("2580"))

    allowed_origins: Union[str, list[str]] = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080,http://127.0.0.1:8080"
    )

    # Storage & Limits
    db_path: str = "./data/sahayak_cbs.db"
    enable_sandbox_replay: bool = True

    max_ws_binary_bytes: int = 65536
    max_ws_text_bytes: int = 16384
    max_ws_connections_per_user: int = 8
    rate_limit_http_per_min: int = 180
    rate_limit_ws_frames_per_sec: int = 100

    @field_validator("allowed_origins", mode="after")
    @classmethod
    def _parse_origins(cls, v):
        if isinstance(v, str):
            return [item.strip().rstrip("/") for item in v.split(",") if item.strip()]
        return [str(item).strip().rstrip("/") for item in v if str(item).strip()]

    @field_validator("session_secret", mode="before")
    @classmethod
    def _default_secret_if_empty(cls, v):
        if v is None or (isinstance(v, str) and not v.strip()):
            return secrets.token_hex(32)
        return v

    @field_validator("gemini_api_key", "google_cloud_project", mode="before")
    @classmethod
    def _empty_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v

    def model_post_init(self, __context) -> None:
        import os
        from pathlib import Path

        # On Vercel Serverless Functions, the deployment bundle is read-only; use /tmp for SQLite
        if os.environ.get("VERCEL") and not os.environ.get("DB_PATH"):
            self.db_path = "/tmp/sahayak_cbs.db"

        # Automatically trust Vercel preview/production hostnames if provided
        origins = list(self.allowed_origins) if isinstance(self.allowed_origins, list) else []
        for env_host in (os.environ.get("VERCEL_URL"), os.environ.get("VERCEL_PROJECT_PRODUCTION_URL")):
            if env_host:
                url = f"https://{env_host.strip().rstrip('/')}"
                if url not in origins:
                    origins.append(url)
        self.allowed_origins = origins

        # Track whether SESSION_SECRET was intentionally supplied vs auto-generated
        raw_env = os.environ.get("SESSION_SECRET", "").strip()
        if raw_env:
            self.session_secret_explicit = True
        else:
            for env_file in (Path(".env"), Path("../.env")):
                if env_file.exists():
                    for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                        if line.strip().startswith("SESSION_SECRET="):
                            val = line.split("=", 1)[1].strip()
                            if val:
                                self.session_secret_explicit = True
                            break

    def resolved_ai_mode(self) -> Literal["vertexai", "gemini_api", "sandbox_only"]:
        if self.ai_provider == "vertexai" or (self.ai_provider == "auto" and self.use_vertexai):
            if self.google_cloud_project:
                return "vertexai"
        if self.ai_provider in ("auto", "gemini_api") and self.gemini_api_key is not None:
            key = self.gemini_api_key.get_secret_value().strip()
            if key:
                return "gemini_api"
        if self.use_vertexai and self.google_cloud_project:
            return "vertexai"
        return "sandbox_only"


@lru_cache
def get_settings() -> Settings:
    return Settings()
