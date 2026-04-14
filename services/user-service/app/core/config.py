from typing import List, Union
from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from urllib.parse import quote_plus
from functools import lru_cache
import re
from pydantic import model_validator

class Settings(BaseSettings):
    PROJECT_NAME: str = "PitchGrid User Service"
    API_V1_STR: str = "/api/v1"
    
    # DATABASE
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_USER: str 
    POSTGRES_PASSWORD: str  
    POSTGRES_DB: str = "pitchgrid"
    DATABASE_URI: str | None = None

    # REDIS
    REDIS_URL: str = "redis://localhost:6379/0"

    @model_validator(mode="after")
    def assemble_db_connection(self) -> "Settings":
        if self.DATABASE_URI:
            return self

        if not all([self.POSTGRES_USER, self.POSTGRES_PASSWORD, self.POSTGRES_SERVER, self.POSTGRES_DB]):
            raise ValueError("Missing database configuration fields to build DATABASE_URI")

        encoded_user = quote_plus(self.POSTGRES_USER)
        encoded_password = quote_plus(self.POSTGRES_PASSWORD)

        self.DATABASE_URI = (
            f"postgresql://{encoded_user}:{encoded_password}@{self.POSTGRES_SERVER}/{self.POSTGRES_DB}"
        )

        return self

    @field_validator("POSTGRES_SERVER")
    @classmethod
    def validate_postgres_server(cls, v: str) -> str:
        if not v:
            raise ValueError("POSTGRES_SERVER must not be empty")

        if v == "localhost":
            return v

        domain_regex = r"^(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}$"
        ipv4_regex = r"^(?:\d{1,3}\.){3}\d{1,3}$"

        if not (re.match(domain_regex, v) or re.match(ipv4_regex, v)):
            raise ValueError("POSTGRES_SERVER must be a valid hostname or IPv4 address")

        return v

    @field_validator("POSTGRES_USER", "POSTGRES_PASSWORD")
    def validate_db_credentials(cls, v: str, info) -> str:
        if not v:
            raise ValueError(f"{info.field_name} must be set via environment variables")
        
        weak_values = {"postgres", "admin", "root", "password", "123456"}
        if v.lower() in weak_values:
            raise ValueError(f"{info.field_name} is too weak and not allowed in production")
    
        if len(v) < 6:
            raise ValueError(f"{info.field_name} must be at least 6 characters long")
    
        return v


    # SECURITY
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7  

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, v: str) -> str:
        if not v or v == "your-secret-key-change-me":
            raise ValueError("SECRET_KEY must be set securely via environment variables")
        if len(v) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters long")
        return v
    
    # CORS
    BACKEND_CORS_ORIGINS: List[AnyHttpUrl] = []

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, (list, str)):
            return v
        raise ValueError("Invalid CORS origins format")

#
    model_config = SettingsConfigDict(
        case_sensitive=True, 
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

@lru_cache
def get_settings() -> Settings:
    return Settings()
