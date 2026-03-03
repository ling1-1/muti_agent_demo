from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Optional
import os


class Settings(BaseSettings):
    """Application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # Application
    app_name: str = "Engineering Agent Team"
    app_env: str = "development"
    debug: bool = True
    secret_key: str = "your-secret-key-change-in-production"

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: List[str] = ["http://localhost:3000"]

    # Database
    database_url: str = "sqlite:///./muti_agent.db"

    # Anthropic API
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-sonnet-20241022"
    anthropic_max_tokens: int = 4000
    anthropic_temperature: float = 0.7

    # Workflow
    max_iterations: int = 10
    default_timeout: int = 300  # seconds
    max_retries: int = 3

    # Git
    git_repo_path: str = "./projects"
    git_user_name: str = "Agent Team"
    git_user_email: str = "agent@example.com"

    # Paths
    project_root: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"


settings = Settings()