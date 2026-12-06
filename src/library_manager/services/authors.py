"""Authors: add, find, edit and delete."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from library_manager.database import atomic
from library_manager.errors import ConflictError
from library_manager.models import Author, Book
from library_manager.services._common import check_fields, contains, get_or_raise, name_taken, search_text
from library_manager.validation import clean_text, require_text

EDITABLE_FIELDS = {"name", "nationality", "bio"}
MIN_NAME_LENGTH = 2


def add_author(session: Session, name: str, nationality: str | None = None, bio: str | None = None) -> Author:
    name = require_text(name, "Name", min_length=MIN_NAME_LENGTH)
    if name_taken(session, Author.name, name):
        raise ConflictError(f"Author '{name}' already exists.")
    author = Author(name=name, nationality=clean_text(nationality), bio=clean_text(bio))
    with atomic(session):
        session.add(author)
    return author


def get_author(session: Session, author_id) -> Author:
    return get_or_raise(session, Author, author_id, "Author")


def search_authors(session: Session, text: str | None = None) -> list[Author]:
    """Authors whose name contains ``text`` (all authors if it is empty), sorted by name.

    Their books are loaded in one extra query (``selectinload``), not one query per author.
    """
    stmt = select(Author).options(selectinload(Author.books)).order_by(Author.name)
    text = search_text(text)
    if text:
        stmt = stmt.where(contains(Author.name, text))
    return list(session.scalars(stmt))


def list_authors(session: Session) -> list[Author]:
    return search_authors(session)


def update_author(session: Session, author_id, **changes) -> Author:
    check_fields(changes, EDITABLE_FIELDS)
    author = get_author(session, author_id)
    if "name" in changes:
        name = require_text(changes["name"], "Name", min_length=MIN_NAME_LENGTH)
        if name_taken(session, Author.name, name, exclude_id=author.id):
            raise ConflictError(f"Author '{name}' already exists.")
        changes["name"] = name
    for field in ("nationality", "bio"):
        if field in changes:
            changes[field] = clean_text(changes[field])
    with atomic(session):
        for field, value in changes.items():
            setattr(author, field, value)
    return author


def delete_author(session: Session, author_id) -> None:
    """Delete an author who has no books. Books must be deleted or reassigned first."""
    author = get_author(session, author_id)
    if author.books:
        raise ConflictError(
            f"Author '{author.name}' has {len(author.books)} book(s) in the catalogue. Delete or reassign them first."
        )
    with atomic(session):
        session.delete(author)


def count_books_by_author(session: Session, author_id) -> int:
    author = get_author(session, author_id)
    return session.scalar(select(func.count(Book.id)).where(Book.author_id == author.id))


def count_authors(session: Session) -> int:
    return session.scalar(select(func.count(Author.id)))
