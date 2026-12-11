from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from app.config import get_database_url

engine = create_engine(get_database_url())
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_session():
    return SessionLocal()


def ensure_schema_updates():
    """Apply safe additive column migrations for existing Postgres tables."""
    if engine.dialect.name != "postgresql":
        return
    statements = [
        "ALTER TABLE digests ADD COLUMN IF NOT EXISTS published_at TIMESTAMP;",
        "ALTER TABLE subscribers ADD COLUMN IF NOT EXISTS youtube_channels TEXT;",
        "ALTER TABLE subscribers ADD COLUMN IF NOT EXISTS site_links TEXT;",
    ]
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))
