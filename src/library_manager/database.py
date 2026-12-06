"""Engine, sessions and schema creation.

The database is chosen by a SQLAlchemy URL. Without configuration the application uses
a SQLite file, ``library.db``, in the current folder. To use PostgreSQL, set the
``LIBRARY_DATABASE_URL`` environment variable, for example
``postgresql+psycopg://user:password@localhost:5432/library``. The password is read
from the environment and never stored in the code.
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from library_manager.models import Base

DATABASE_URL_ENV = "LIBRARY_DATABASE_URL"
DEFAULT_DATABASE_URL = "sqlite:///library.db"
IN_MEMORY_URL = "sqlite://"


def get_database_url(url: str | None = None) -> str:
    """The URL to use: the argument, else the environment variable, else the SQLite file."""
    return url or os.environ.get(DATABASE_URL_ENV) or DEFAULT_DATABASE_URL


def make_engine(url: str | None = None, *, echo: bool = False) -> Engine:
    """Create an engine for ``url`` (see ``get_database_url``).

    For SQLite, foreign keys are switched on for every connection (SQLite ignores them
    by default). An in-memory SQLite database lives in a single connection, so it is
    shared through a ``StaticPool``; otherwise every session would see an empty database.
    """
    parsed = make_url(get_database_url(url))
    options = {}
    if parsed.get_backend_name() == "sqlite" and parsed.database in (None, "", ":memory:"):
        options = {"poolclass": StaticPool, "connect_args": {"check_same_thread": False}}
    engine = create_engine(parsed, echo=echo, **options)
    if engine.dialect.name == "sqlite":
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    return engine


def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.close()


def create_schema(engine: Engine) -> None:
    """Create every table that does not exist yet. Existing tables are left as they are."""
    Base.metadata.create_all(engine)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine)


@contextmanager
def atomic(session: Session) -> Iterator[Session]:
    """Commit the changes made in the block, or roll all of them back if it raises.

    Every write in the service layer goes through this, so an operation that touches
    several rows (a loan and a reservation, for example) is saved completely or not at
    all, and a failed operation never leaves the session in a broken state.
    """
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
