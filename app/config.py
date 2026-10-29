"""
Central Application Configuration & Settings.

Loads environment variables consistently from both project root and app/ directories.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Project directory paths
APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent

# 1. Load environment variables (root .env first, then app/.env)
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(APP_DIR / ".env")

# 2. AI & LLM Providers
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "https://ollama.com/v1")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma4:31b")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# 3. Content Scraping
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
PROXY_USERNAME = os.getenv("PROXY_USERNAME")
PROXY_PASSWORD = os.getenv("PROXY_PASSWORD")

YOUTUBE_CHANNELS = [
    # "UCn8ujwUInbJkBhffxqAPBVQ", # Dave Ebbelaar
    "UCawZsQWqfGSbCI5yjkdVkTA",   # Matthew Berman
]

# 4. Email Dispatch Credentials (Gmail SMTP SSL)
MY_EMAIL = os.getenv("MY_EMAIL")
APP_PASSWORD = os.getenv("APP_PASSWORD")

# 5. Server & URLs
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
SCHEDULE_HOUR = int(os.getenv("SCHEDULE_HOUR", "8"))
SCHEDULE_MINUTE = int(os.getenv("SCHEDULE_MINUTE", "0"))

# 6. Database Configuration
POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "postgres")
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5432")
POSTGRES_DB = os.getenv("POSTGRES_DB", "ai_news_aggregator")

# Support both individual variables and unified cloud DATABASE_URL (Render/Railway/Supabase)
def get_database_url() -> str:
    db_url = os.getenv("DATABASE_URL")
    if db_url:
        # Render / Heroku compatibility (SQLAlchemy 2 requires postgresql:// instead of postgres://)
        if db_url.startswith("postgres://"):
            db_url = db_url.replace("postgres://", "postgresql://", 1)
        return db_url
    return f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
