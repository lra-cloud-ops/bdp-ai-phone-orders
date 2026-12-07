from functools import lru_cache

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "sqlite:///./bdp_orders.db"
    api_key: SecretStr | None = None
    admin_api_key: SecretStr | None = None
    retell_api_key: SecretStr | None = None
    app_env: str = "development"
    log_level: str = "INFO"
    rate_limit_ip_per_minute: int = 120
    rate_limit_tenant_per_minute: int = 300
    max_request_body_bytes: int = 1_048_576

    @model_validator(mode="after")
    def validate_production_configuration(self):
        if self.app_env.lower() == "production":
            if "database_url" not in self.model_fields_set:
                raise ValueError("DATABASE_URL must be explicit in production")
            if not self.database_url.startswith(
                ("postgresql+psycopg://", "postgresql+psycopg2://")
            ):
                raise ValueError(
                    "Production DATABASE_URL must use the psycopg PostgreSQL driver"
                )
            if self.admin_api_key is None or len(
                self.admin_api_key.get_secret_value()
            ) < 32:
                raise ValueError("ADMIN_API_KEY must contain at least 32 characters")
            if self.api_key and len(self.api_key.get_secret_value()) < 32:
                raise ValueError("Legacy API_KEY must contain at least 32 characters")
            if self.rate_limit_ip_per_minute < 1:
                raise ValueError("RATE_LIMIT_IP_PER_MINUTE must be positive")
            if self.rate_limit_tenant_per_minute < 1:
                raise ValueError("RATE_LIMIT_TENANT_PER_MINUTE must be positive")
            if self.max_request_body_bytes < 1024:
                raise ValueError("MAX_REQUEST_BODY_BYTES must be at least 1024")
        if self.api_key and self.admin_api_key and self.api_key == self.admin_api_key:
            raise ValueError("API_KEY and ADMIN_API_KEY must be different")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
