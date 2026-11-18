"""Synchronous SQLAlchemy 2.0 engine, session factory, and Base declarative class."""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import Settings, get_settings


class Base(DeclarativeBase):
    """Base ORM declarative class for all ChurnBrief models."""


def create_db_engine(database_url: str) -> Engine:
    """Create a sync SQLAlchemy engine with pre-ping enabled."""
    return create_engine(database_url, pool_pre_ping=True, future=True)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a session factory bound to an engine."""
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


_ENGINE: Engine | None = None
_SESSION_FACTORY: sessionmaker[Session] | None = None


def init_db(settings: Settings | None = None) -> sessionmaker[Session]:
    """Initialize or reuse the process-wide engine and sessionmaker."""
    global _ENGINE, _SESSION_FACTORY
    cfg = settings or get_settings()
    if _ENGINE is None or str(_ENGINE.url) != cfg.database_url:
        if _ENGINE is not None:
            _ENGINE.dispose()
        _ENGINE = create_db_engine(cfg.database_url)
        _SESSION_FACTORY = make_session_factory(_ENGINE)
    assert _SESSION_FACTORY is not None
    return _SESSION_FACTORY


def reset_db_engine() -> None:
    """Dispose the cached engine (used when settings change in tests)."""
    global _ENGINE, _SESSION_FACTORY
    if _ENGINE is not None:
        _ENGINE.dispose()
    _ENGINE = None
    _SESSION_FACTORY = None


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding one DB session per request."""
    session_factory = init_db()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
