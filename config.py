import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _normalize_url(raw_url: str, default_scheme: str = "https") -> str:
    url = raw_url.strip().rstrip("/")
    if not url:
        return "http://localhost:8000"
    if not url.startswith(("http://", "https://")):
        scheme = "http" if ("localhost" in url or "127.0.0.1" in url or ":" in url) else default_scheme
        url = f"{scheme}://{url}"
    return url


def _resolve_project_path(env_key: str, default_name: str) -> str:
    configured = os.getenv(env_key, default_name)
    if os.path.isabs(configured) or os.path.exists(configured):
        return configured
    candidate = os.path.join(BASE_DIR, configured)
    return candidate if os.path.exists(candidate) else configured


def _resolve_video_dir() -> str:
    configured = os.getenv("VIDEO_DIR")
    if configured:
        if os.path.isabs(configured) or os.path.exists(configured):
            return configured
        candidate = os.path.join(BASE_DIR, configured)
        return candidate if os.path.exists(candidate) else configured

    for rel_dir in (os.path.join("videos", "CCTV Footage"), "videos"):
        candidate = os.path.join(BASE_DIR, rel_dir)
        if os.path.isdir(candidate):
            return candidate
    return os.path.join(BASE_DIR, "videos")


class Settings:
    PROJECT_NAME: str = "Store Intelligence System"
    API_V1_STR: str = "/api/v1"

    # API & Store Settings
    API_KEY: str = os.getenv("API_KEY", "081b2616e4ef414383c077b94ae9c969")
    API_BASE_URL: str = _normalize_url(os.getenv("API_BASE_URL", "http://localhost:8000"))
    STORE_ID: str = os.getenv("STORE_ID", "9a1f2b6e-4c8d-4e92-ba78-9e5c6a1b2c3d")

    # Database Settings - defaults to postgresql locally or on Render, falls back to SQLite for easy development
    POSTGRES_USER: str = os.getenv("POSTGRES_USER", "postgres")
    POSTGRES_PASSWORD: str = os.getenv("POSTGRES_PASSWORD", "postgres")
    POSTGRES_HOST: str = os.getenv("POSTGRES_HOST", "localhost")
    POSTGRES_PORT: str = os.getenv("POSTGRES_PORT", "5432")
    POSTGRES_DB: str = os.getenv("POSTGRES_DB", "store_intelligence")

    @property
    def DATABASE_URL(self) -> str:
        # Check if DATABASE_URL is directly provided in env (e.g., Render Managed PostgreSQL)
        direct_url = os.getenv("DATABASE_URL")
        if direct_url:
            if direct_url.startswith("postgres://"):
                return direct_url.replace("postgres://", "postgresql://", 1)
            return direct_url

        # Build standard URL or fallback to SQLite if postgres host is not set
        if os.getenv("USE_SQLITE", "true").lower() == "true" or self.POSTGRES_HOST == "none":
            return "sqlite:///./store_intelligence.db"
        return f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"

    # CV & Simulation configurations
    STAFF_DWELL_LIMIT_SECONDS: float = float(os.getenv("STAFF_DWELL_LIMIT_SECONDS", 7200)) # 2 hours
    ABANDONMENT_DWELL_LIMIT_SECONDS: float = float(os.getenv("ABANDONMENT_DWELL_LIMIT_SECONDS", 180.0)) # 3 mins

    # Store Layout & Media Settings
    LAYOUT_FILE_PATH: str = _resolve_project_path("LAYOUT_FILE_PATH", "store_layout.json")
    POS_TRANSACTIONS_PATH: str = _resolve_project_path("POS_TRANSACTIONS_PATH", "pos_transactions.csv")
    VIDEO_DIR: str = _resolve_video_dir()


settings = Settings()
