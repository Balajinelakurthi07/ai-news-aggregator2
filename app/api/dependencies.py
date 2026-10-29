"""
FastAPI dependency: provides a database session per request.
Think of this like Express middleware that opens a DB connection
and closes it automatically when the request is done.
"""
from app.database.connection import SessionLocal


def get_db():
    """
    Yield a SQLAlchemy session, then close it after the request finishes.
    Used with FastAPI's Depends() system — equivalent to Express middleware.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

