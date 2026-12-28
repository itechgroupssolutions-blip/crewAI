"""Decision Layer backend configuration.

Environment-driven. All secrets come from the environment — nothing in this
file is a credential, and nothing reads credentials from the repository.
"""

from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Database. Defaults to a local SQLite file for development; production
    # uses PostgreSQL (Supabase) via DATABASE_URL.
    database_url: str = "sqlite:///./data/decision_layer.db"

    # Auth. "supabase" verifies JWTs through the Supabase Auth API; "test"
    # decodes a locally signed JWT (unit tests only).
    auth_mode: str = "test"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    test_jwt_secret: str = "change-me-local-test-secret"  # noqa: S105 - local dev default, not a real credential
    jwt_algorithm: str = "HS256"

    # Invitation tokens expire after this many days (spec requires 7).
    invitation_ttl_days: int = 7

    # CORS. Comma separated list of allowed frontend origins.
    cors_origins: str = "http://localhost:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @model_validator(mode="after")
    def _require_auth_config(self) -> "Settings":
        """Fail fast at boot rather than at first authenticated request."""
        if self.auth_mode == "supabase":
            if not self.supabase_url:
                raise ValueError("SUPABASE_URL is required when AUTH_MODE=supabase")
            if not self.supabase_anon_key:
                raise ValueError("SUPABASE_ANON_KEY is required when AUTH_MODE=supabase")
        if self.auth_mode == "test":
            # Test mode is for local development and unit tests — never for
            # anything exposed beyond the developer's machine. The default
            # documented secret must never silently stand in for a real one.
            if self.test_jwt_secret == "change-me-local-test-secret":  # noqa: S105
                raise ValueError(
                    "TEST_JWT_SECRET must be set to a secret (>= 32 bytes) when AUTH_MODE=test"
                )
            if len(self.test_jwt_secret) < 32:
                raise ValueError("TEST_JWT_SECRET must be at least 32 characters")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
