"""Configuration management for COSMOS INTELLIGENCE using Pydantic Settings."""

from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """Database configuration."""
    url: str = Field(..., validation_alias="DATABASE_URL")
    pool_size: int = 10
    max_overflow: int = 20
    pool_pre_ping: bool = True

    model_config = SettingsConfigDict(env_prefix="DB_")


class LLMSettings(BaseSettings):
    """LLM/OpenRouter configuration."""
    openrouter_api_key: str = Field(..., validation_alias="OPENROUTER_API_KEY")
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    embedding_model: str = "text-embedding-3-large"
    extraction_model: str = "nvidia/nemotron-3-ultra-550b-a55b"
    hypothesis_model: str = "nvidia/nemotron-3-ultra-550b-a55b"
    daily_token_budget: int = 500000
    extraction_budget: int = 200000
    hypothesis_budget: int = 100000
    report_budget: int = 200000
    embeddings_budget: int = 50000
    alert_threshold: float = 0.8

    model_config = SettingsConfigDict(env_prefix="LLM_")


class SchedulerSettings(BaseSettings):
    """Scheduler configuration."""
    timezone: str = "Asia/Kolkata"
    daily_report_time: str = "07:00"
    max_job_runtime_hours: int = 4
    checkpoint_interval_minutes: int = 5
    job_lock_timeout_seconds: int = 30

    model_config = SettingsConfigDict(env_prefix="SCHED_")


class IngestionSettings(BaseSettings):
    """Data ingestion configuration."""
    nasa_api_key: Optional[str] = None
    ads_api_token: Optional[str] = None
    rate_limit_default_rpm: int = 1000
    request_timeout_seconds: int = 30
    max_retries: int = 3
    backoff_factor: float = 1.5
    batch_size: int = 100
    checkpoint_interval_seconds: int = 30
    raw_storage_path: str = "data/raw"
    manifest_compression: str = "snappy"

    model_config = SettingsConfigDict(env_prefix="INGEST_")


class ReportingSettings(BaseSettings):
    """Report generation configuration."""
    output_dir: str = "data/reports"
    retention_days: int = 90
    confidence_levels: list[str] = [
        "established",
        "strongly_supported",
        "preliminary",
        "exploratory",
        "speculative",
        "rejected",
    ]

    model_config = SettingsConfigDict(env_prefix="REPORT_")


class DashboardSettings(BaseSettings):
    """Dashboard/API configuration."""
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    model_config = SettingsConfigDict(env_prefix="DASH_")


class Settings(BaseSettings):
    """Main application settings composed from nested models."""
    database: DatabaseSettings = DatabaseSettings()
    llm: LLMSettings = LLMSettings()
    scheduler: SchedulerSettings = SchedulerSettings()
    ingestion: IngestionSettings = IngestionSettings()
    reporting: ReportingSettings = ReportingSettings()
    dashboard: DashboardSettings = DashboardSettings()

    log_level: str = "INFO"
    environment: str = "development"
    timezone: str = "Asia/Kolkata"

    model_config = SettingsConfigDict(
        env_file=[".env", ".env.local"],
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


# Global settings instance
settings = Settings()