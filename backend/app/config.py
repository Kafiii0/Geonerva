import os
from functools import lru_cache
from pathlib import Path
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    cors_origins: str = "http://localhost:5173"

    magma_api_base_url: str = ""
    magma_api_login_path: str = "/api/login/stakeholder"
    magma_api_latest_path: str = "/api/v2/volcano/var"
    magma_public_web_enabled: bool = True
    osrm_enabled: bool = True
    magma_volcano_code: str = "MERAPI"
    nasa_firms_map_key: str = ""
    magma_username: str = ""
    magma_password: str = ""
    magma_bearer_token: str = ""

    magma_poll_interval_seconds: int = Field(default=3, ge=3)
    magma_token_refresh_min_seconds: int = Field(default=3600, ge=3600)
    magma_cache_ttl_seconds: int = Field(default=60, ge=3)
    magma_request_timeout_seconds: float = Field(default=8.0, gt=0)

    database_path: str = Field(
        default_factory=lambda: (
            "/tmp/geonerva.db"
            if os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV")
            else "./data/geonerva.db"
        )
    )
    study_graph_path: str = "./data/merapi_graph.geojson"
    shelters_path: str = "./data/merapi_shelters.geojson"
    vulnerability_path: str = "./data/merapi_vulnerability.json"

    @field_validator("cors_origins")
    @classmethod
    def normalize_cors(cls, value: str) -> str:
        return value.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def base_dir(self) -> Path:
        return Path(__file__).resolve().parent.parent

    def resolve_path(self, raw_path: str) -> Path:
        path = Path(raw_path)
        if path.is_absolute():
            return path
        return (self.base_dir / path).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
