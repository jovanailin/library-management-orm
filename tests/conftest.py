"""Fixtures: a fresh database per test.

Tests run on in-memory SQLite. Set ``LIBRARY_TEST_DATABASE_URL`` to run the same tests
against another database, for example an empty PostgreSQL database:

    LIBRARY_TEST_DATABASE_URL=postgresql+psycopg://user:password@localhost/library_test pytest
"""

import os
from datetime import date

import pytest
from sqlalchemy import select

from library_manager import Base, create_schema, load_sample_data, make_engine, make_session_factory
from library_manager.models import Book, Member

TEST_DATABASE_URL = os.environ.get("LIBRARY_TEST_DATABASE_URL", "sqlite://")

# A fixed "today" so that results do not depend on the day the tests run.
TODAY = date(2025, 3, 3)


@pytest.fixture
def engine():
    engine = make_engine(TEST_DATABASE_URL)
    Base.metadata.drop_all(engine)
    create_schema(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def session(engine):
    with make_session_factory(engine)() as session:
        yield session


@pytest.fixture
def library(session):
    """A session on a database filled with the sample data in data/."""
    load_sample_data(session)
    return session


def book_id(session, title: str) -> int:
    return session.scalars(select(Book.id).where(Book.title == title)).one()


def member_id(session, name: str) -> int:
    return session.scalars(select(Member.id).where(Member.name == name)).one()
