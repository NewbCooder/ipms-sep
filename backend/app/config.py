from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings, read from IPMS_* environment variables or backend/.env."""

    model_config = SettingsConfigDict(env_prefix="IPMS_", env_file=".env", extra="ignore")

    # SQLite for v1. Switch to Postgres by changing this URL only.
    database_url: str = "sqlite:///./ipms_sep.db"

    # "mock" until the corporate IPMS API is available.
    corp_ip_mode: str = "mock"

    # Stand-in identity until real login exists (sent as the X-User header).
    dev_default_user: str = "dev.user"

    # Uploaded documents are stored here (relative to backend/). Not in git.
    attachments_dir: str = "./storage/attachments"
    max_attachment_mb: int = 25

    # Address users open the tool at (e.g. https://ipms-sep.example). When set, file names
    # in Excel exports become download links. Leave empty until there is a shared server.
    public_base_url: str | None = None

    # Built screens served by the backend (desktop/test mode). Empty = don't serve them.
    ui_dir: str | None = str(Path(__file__).resolve().parents[2] / "desktop" / "ui")

    # Origins allowed to call the API from a browser (the React dev server).
    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
