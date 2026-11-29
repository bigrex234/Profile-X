import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _int_env(name, default, minimum, maximum=None):
    try:
        value = int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        value = default
    value = max(minimum, value)
    return min(value, maximum) if maximum is not None else value


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-this-before-deploying")
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
    # Vercel's filesystem is read-only except for /tmp. SQLite is therefore
    # usable for a demo/deployment smoke test, but its contents are ephemeral
    # and may differ between serverless instances. Use a managed database for
    # durable production history/cache.
    _default_db = "/tmp/profilex.sqlite3" if os.getenv("VERCEL") else str(BASE_DIR / "profilex.sqlite3")
    DATABASE_PATH = os.getenv("DATABASE_PATH", _default_db)

    UPSCRAPE_API_KEY = os.getenv("UPSCRAPE_API_KEY", "").strip()
    UPSCRAPE_BASE_URL = os.getenv("UPSCRAPE_BASE_URL", "https://data.upscrape.com").strip()
    UPSCRAPE_TIMEOUT = _int_env("UPSCRAPE_TIMEOUT", 45, 5, 120)
    UPSCRAPE_MAX_WAIT = _int_env("UPSCRAPE_MAX_WAIT", 90, 10, 180)
    UPSCRAPE_FETCH_VIDEOS = _int_env("UPSCRAPE_FETCH_VIDEOS", 8, 0, 20)
    PROFILE_CACHE_SECONDS = _int_env("PROFILE_CACHE_SECONDS", 900, 0)
