from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.config import get_database_url

engine = create_engine(get_database_url())
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_session():
    return SessionLocal()
