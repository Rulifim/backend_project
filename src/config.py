import base64
import binascii
import os
from typing import Literal

from pydantic import BaseModel, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

settings_config = SettingsConfigDict(
    env_file=os.getenv("ENV_FILE", ".env.test"), extra="ignore"
)


class DbConfig(BaseSettings):
    model_config = settings_config

    DATABASE_URL: str


class AuthConfig(BaseSettings):
    model_config = SettingsConfigDict(**settings_config, env_ignore_empty=True)

    ALGORITHM: Literal["HS256"] = "HS256"
    SECRET_KEY: SecretStr = Field(min_length=32)
    ENCRYPTION_KEY: SecretStr
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, gt=0, le=1440)
    JWT_ISSUER: str = "winpizza"
    JWT_AUDIENCE: str = "winpizza-api"
    ADMIN_USER_IDS: list[int] = Field(default_factory=list)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=30, ge=1, le=365)
    COOKIE_SECURE: bool = False

    @field_validator("ENCRYPTION_KEY")
    @classmethod
    def validate_encryption_key(cls, value: SecretStr) -> SecretStr:
        try:
            key = base64.b64decode(
                value.get_secret_value(), altchars=b"-_", validate=True
            )
        except (ValueError, binascii.Error):
            raise ValueError("ENCRYPTION_KEY must be a base64url-encoded 32-byte key") from None
        if len(key) != 32:
            raise ValueError("ENCRYPTION_KEY must encode exactly 32 bytes")
        return value


class MonitoringConfig(BaseSettings):
    model_config = settings_config

    MAINTENANCE_MODE: bool = False
    BLOCKED_IPS: list[str] = Field(default_factory=list)
    RATE_LIMIT_REQUESTS: int = Field(default=100, ge=0, le=10000)
    RATE_LIMIT_SECONDS: int = Field(default=60, ge=1, le=3600)
    REDIS_URL: str = "redis://localhost:6379/0"
    LOGIN_LIMIT: int = Field(default=10, ge=1)
    LOGIN_WINDOW_SECONDS: int = Field(default=60, ge=1)


class Config(BaseModel):
    db_config: DbConfig = Field(default_factory=DbConfig)
    auth_config: AuthConfig = Field(default_factory=AuthConfig)
    monitoring_config: MonitoringConfig = Field(default_factory=MonitoringConfig)


config = Config()
