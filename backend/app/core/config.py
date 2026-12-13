"""
Central application settings.

All configurable values live here. Values are read in this order:
  1. Real environment variables
  2. The backend/.env file
  3. The default values written below

Other files should import the ready-made `settings` object:
    from app.core.config import settings

Quick check (run from the backend folder):
    python -m app.core.config
"""

import re
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import (
    Field,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

# This file is backend/app/core/config.py, so parents[2] is the backend folder.
# Using an absolute path means .env is found no matter where you run uvicorn from.
BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    """Each attribute can be overridden by an environment variable of the same
    name (case-insensitive). Example: APP_VERSION=0.2.0 overrides app_version."""

    # --- Application info ---
    app_name: str = "Universal AI Knowledge & Intelligence Platform"
    app_description: str = (
        "Backend API for the Universal AI Knowledge & Intelligence Platform."
    )
    app_version: str = "0.1.0"

    # --- Runtime mode ---
    environment: Literal["development", "testing", "production"] = "development"
    debug: bool = False

    # --- Backend server ---
    backend_host: str = "127.0.0.1"
    backend_port: int = Field(default=8000, ge=1, le=65535)
    backend_reload: bool = False  # auto-restart on code changes (development only)

    # --- API ---
    enable_docs: bool = True  # serves /docs and /redoc; consider False in production

    # --- CORS ---
    # Comma-separated list of frontend addresses allowed to call this API.
    cors_origins: str = (
        "http://127.0.0.1:5500,"
        "http://localhost:5500,"
        "http://127.0.0.1:5501,"
        "http://localhost:5501"
    )

    # --- Database ---
    # Default is a local SQLite file (free, no server needed).
    # PostgreSQL example: postgresql://user:password@localhost:5432/dbname
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'app.db').as_posix()}"
    database_echo: bool = False  # print every SQL statement (debugging only)

    # --- LLM provider ---
    # "none" means no AI provider is configured yet; the app still starts.
    llm_provider: Literal["none", "openai", "anthropic", "gemini", "ollama"] = "none"
    llm_model: str = ""  # empty = let the AI module pick the provider's default
    llm_temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    llm_max_tokens: int = Field(default=1024, ge=1, le=200000)
    llm_timeout_seconds: int = Field(default=60, ge=1, le=600)

    # Optional provider credentials (leave empty until you have them)
    openai_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    google_api_key: SecretStr | None = None
    ollama_base_url: str = "http://localhost:11434"  # Ollama is free and local

    # --- Embedding model ---
    embedding_provider: Literal["local", "openai", "ollama", "none"] = "local"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimension: int = Field(default=384, ge=1)
    embedding_batch_size: int = Field(default=32, ge=1, le=1024)

    # --- RAG (Retrieval-Augmented Generation) ---
    vector_store_provider: Literal["chroma", "faiss"] = "chroma"
    vector_store_dir: Path = BACKEND_DIR / "data" / "vector_store"
    rag_chunk_size: int = Field(default=1000, ge=50)
    rag_chunk_overlap: int = Field(default=200, ge=0)
    rag_top_k: int = Field(default=4, ge=1, le=50)
    rag_score_threshold: float = Field(default=0.0, ge=0.0, le=1.0)

    # --- File uploads ---
    upload_dir: Path = BACKEND_DIR / "uploads"
    max_upload_size_mb: int = Field(default=20, ge=1, le=1024)
    allowed_upload_extensions: str = "pdf,docx,txt,csv,xlsx,png,jpg,jpeg"

    # --- Logging ---
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["simple", "detailed"] = "simple"
    log_to_file: bool = False
    log_file: Path = BACKEND_DIR / "logs" / "app.log"

    # --- Security ---
    # If SECRET_KEY is empty, a temporary random key is created for development.
    # It is REQUIRED when ENVIRONMENT=production.
    secret_key: SecretStr | None = None
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_expire_minutes: int = Field(default=60, ge=1, le=525600)
    secret_key_generated: bool = Field(default=False, exclude=True)  # internal flag
    
    # --- Email (room invitations) ---
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str = ""
    smtp_password: SecretStr | None = None
    smtp_from_name: str = "Campus Connect"
    frontend_url: str = "http://127.0.0.1:5500/frontend"

    # Tells pydantic-settings where to find the .env file.
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",  # ignore unknown variables in .env instead of crashing
    )

    # ------------------------------------------------------------------
    # Validators (clean up values before they are checked)
    # ------------------------------------------------------------------

    @field_validator(
        "environment",
        "llm_provider",
        "embedding_provider",
        "vector_store_provider",
        "log_format",
        mode="before",
    )
    @classmethod
    def _lowercase_choice(cls, value):
        # Lets .env say "Production" or "OpenAI" without failing.
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("log_level", "jwt_algorithm", mode="before")
    @classmethod
    def _uppercase_choice(cls, value):
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator(
        "openai_api_key",
        "anthropic_api_key",
        "google_api_key",
        "secret_key",
        mode="before",
    )
    @classmethod
    def _blank_secret_is_none(cls, value):
        # "OPENAI_API_KEY=" (empty) in .env means "not provided".
        if isinstance(value, SecretStr):
            value = value.get_secret_value()
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("vector_store_dir", "upload_dir", "log_file", mode="after")
    @classmethod
    def _make_path_absolute(cls, value: Path) -> Path:
        # Relative paths in .env are treated as relative to the backend folder.
        return value if value.is_absolute() else (BACKEND_DIR / value).resolve()

    @model_validator(mode="after")
    def _check_settings_together(self):
        problems: list[str] = []

        if self.rag_chunk_overlap >= self.rag_chunk_size:
            problems.append(
                "RAG_CHUNK_OVERLAP must be smaller than RAG_CHUNK_SIZE "
                f"(got overlap={self.rag_chunk_overlap}, size={self.rag_chunk_size})."
            )

        scheme = self.database_url.split(":", 1)[0].split("+", 1)[0].lower()
        if scheme not in ("sqlite", "postgresql", "mysql"):
            problems.append(
                "DATABASE_URL must start with sqlite://, postgresql:// or mysql:// "
                f"(got '{scheme}')."
            )

        if not self.allowed_extensions_list:
            problems.append("ALLOWED_UPLOAD_EXTENSIONS must not be empty.")

        if self.environment == "production":
            if self.debug:
                problems.append("DEBUG must be false when ENVIRONMENT=production.")
            if self.secret_key is None:
                problems.append(
                    "SECRET_KEY is required when ENVIRONMENT=production. Generate one "
                    'with: python -c "import secrets; print(secrets.token_urlsafe(32))"'
                )
            elif len(self.secret_key.get_secret_value()) < 32:
                problems.append("SECRET_KEY must be at least 32 characters in production.")
            if "*" in self.cors_origins_list:
                problems.append(
                    "CORS_ORIGINS must not contain '*' when ENVIRONMENT=production."
                )

        if problems:
            raise ValueError(" | ".join(problems))

        if self.secret_key is None:
            # Development/testing only: temporary key, never written to disk.
            self.secret_key = SecretStr(secrets.token_urlsafe(32))
            self.secret_key_generated = True

        return self

    # ------------------------------------------------------------------
    # Helpers other modules can use
    # ------------------------------------------------------------------

    @property
    def api_prefix(self) -> str:
        """Base path of the API. Fixed because existing routers already use /api."""
        return "/api"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cors_origins_list(self) -> list[str]:
        """Turns the comma-separated CORS string into a clean Python list."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowed_extensions_list(self) -> list[str]:
        """Allowed upload extensions as ['pdf', 'docx', ...] (lowercase, no dots)."""
        return [
            e.strip().lower().lstrip(".")
            for e in self.allowed_upload_extensions.split(",")
            if e.strip()
        ]

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def llm_ready(self) -> bool:
        """True when the chosen LLM provider has what it needs to be called."""
        return {
            "none": False,
            "openai": self.openai_api_key is not None,
            "anthropic": self.anthropic_api_key is not None,
            "gemini": self.google_api_key is not None,
            "ollama": bool(self.ollama_base_url),
        }[self.llm_provider]

    @property
    def active_llm_api_key(self) -> str | None:
        """The real API key for the selected provider, or None if not set.
        Only call this where the key is actually needed - never log it."""
        key = {
            "openai": self.openai_api_key,
            "anthropic": self.anthropic_api_key,
            "gemini": self.google_api_key,
        }.get(self.llm_provider)
        return key.get_secret_value() if key else None

    def ensure_directories(self) -> None:
        """Creates the folders the app writes to (safe to call repeatedly)."""
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.vector_store_dir.mkdir(parents=True, exist_ok=True)
        if self.log_to_file:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
        if self.database_url.startswith("sqlite:///") and ":memory:" not in self.database_url:
            Path(self.database_url[len("sqlite:///"):]).parent.mkdir(
                parents=True, exist_ok=True
            )

    def get_warnings(self) -> list[str]:
        """Non-fatal problems. The app still starts; these are just reminders."""
        warnings: list[str] = []
        if not ENV_FILE.exists():
            warnings.append(
                f"No .env file found at {ENV_FILE}. Using defaults. "
                "Copy .env.example to .env to customise settings."
            )
        if self.secret_key_generated:
            warnings.append(
                "SECRET_KEY is not set. A temporary random key is in use "
                "(fine for development; login tokens reset on every restart)."
            )
        if self.llm_provider == "none":
            warnings.append(
                "LLM_PROVIDER is 'none'. AI answers stay disabled until you choose "
                "a provider in .env."
            )
        elif not self.llm_ready:
            warnings.append(
                f"LLM_PROVIDER is '{self.llm_provider}' but its API key is missing. "
                "AI features will not work until it is added to .env."
            )
        if self.embedding_provider == "openai" and self.openai_api_key is None:
            warnings.append(
                "EMBEDDING_PROVIDER is 'openai' but OPENAI_API_KEY is missing."
            )
        return warnings

    def safe_summary(self) -> dict:
        """All settings as a dict with secrets and passwords hidden (safe to print)."""
        data = self.model_dump()
        for name, value in data.items():
            if isinstance(value, SecretStr):
                data[name] = "***set***"
            elif value is None:
                data[name] = "not set"
            elif isinstance(value, Path):
                data[name] = str(value)
        data["database_url"] = re.sub(r"(://[^:/@]+:)[^@]+(@)", r"\1***\2", data["database_url"])
        return data


def _format_validation_error(exc: ValidationError) -> str:
    """Turns pydantic's technical error into a short, readable message."""
    lines = [
        "",
        "=" * 70,
        "CONFIGURATION ERROR - the application cannot start.",
        "=" * 70,
    ]
    for err in exc.errors():
        name = ".".join(str(p) for p in err["loc"]).upper() or "(several settings)"
        message = err["msg"].removeprefix("Value error, ")
        lines.append(f"  - {name}: {message}")
    lines += [
        "",
        f"Fix the value(s) above in: {ENV_FILE}",
        "See backend/.env.example for every available setting.",
        "=" * 70,
    ]
    return "\n".join(lines)


@lru_cache
def get_settings() -> Settings:
    """Creates the settings once and reuses them (cached)."""
    try:
        return Settings()
    except ValidationError as exc:
        # SystemExit prints the message and stops without a long traceback.
        raise SystemExit(_format_validation_error(exc)) from None


# The object the rest of the app imports.
settings = get_settings()


if __name__ == "__main__":
    # `python -m app.core.config` prints the loaded settings (secrets hidden).
    print("Configuration loaded successfully.\n")
    for key, value in settings.safe_summary().items():
        print(f"  {key:30} {value}")
    print()
    for warning in settings.get_warnings():
        print(f"  WARNING: {warning}")