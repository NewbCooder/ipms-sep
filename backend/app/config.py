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

    # Send the sign-in cookie only over HTTPS. Turn on for a shared server with HTTPS.
    cookie_secure: bool = False

    # The one-time "create admin account" screen, offered only while no admin exists
    # and only to requests from this PC. Turn OFF on a shared server behind a proxy
    # (create the admin there with: python -m app.admin grant <username>).
    allow_setup_screen: bool = True

    # Uploaded documents are stored here (relative to backend/). Not in git.
    attachments_dir: str = "./storage/attachments"
    max_attachment_mb: int = 25

    # Address users open the tool at (e.g. https://ipms-sep.example). When set, file names
    # in Excel exports become download links. Leave empty until there is a shared server.
    public_base_url: str | None = None

    # Built screens served by the backend (desktop/test mode). Empty = don't serve them.
    ui_dir: str | None = str(Path(__file__).resolve().parents[2] / "desktop" / "ui")

    # Shared folder (e.g. a Teams/SharePoint folder synced with OneDrive). When set, this copy
    # shares its changes and documents with the other copies through it (see app/sync).
    shared_folder: str | None = None
    sync_interval_seconds: int = 60

    # Origins allowed to call the API from a browser (the React dev server).
    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
