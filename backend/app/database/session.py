"""Database engine and session factory.

* `engine`        - one connection pool per process.
* `SessionLocal`  - creates a session (a unit of work / transaction).
* `get_db`        - FastAPI dependency: one session per HTTP request, always closed.
"""
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Parent class of every ORM model; Alembic reads Base.metadata."""


def make_engine(url: str):
    kwargs: dict = {"pool_pre_ping": True}  # drop dead connections (e.g. after DB restart)
    if url.startswith("sqlite"):
        kwargs = {"connect_args": {"check_same_thread": False}}
    return create_engine(url, **kwargs)


engine = make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
