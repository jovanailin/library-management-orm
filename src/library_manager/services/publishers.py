"""Publishers: add, find, edit and delete."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from library_manager.database import atomic
from library_manager.errors import ConflictError
from library_manager.models import Publisher
from library_manager.services._common import check_fields, contains, get_or_raise, name_taken, search_text
from library_manager.validation import clean_text, require_text

EDITABLE_FIELDS = {"name", "address", "contact_info"}


def add_publisher(
    session: Session, name: str, address: str | None = None, contact_info: str | None = None
) -> Publisher:
    name = require_text(name, "Publisher name")
    if name_taken(session, Publisher.name, name):
        raise ConflictError(f"Publisher '{name}' already exists.")
    publisher = Publisher(name=name, address=clean_text(address), contact_info=clean_text(contact_info))
    with atomic(session):
        session.add(publisher)
    return publisher


def get_publisher(session: Session, publisher_id) -> Publisher:
    return get_or_raise(session, Publisher, publisher_id, "Publisher")


def search_publishers(session: Session, text: str | None = None) -> list[Publisher]:
    """Publishers whose name contains ``text`` (all if it is empty), with their books."""
    stmt = select(Publisher).options(selectinload(Publisher.books)).order_by(Publisher.name)
    text = search_text(text)
    if text:
        stmt = stmt.where(contains(Publisher.name, text))
    return list(session.scalars(stmt))


def list_publishers(session: Session) -> list[Publisher]:
    return search_publishers(session)


def update_publisher(session: Session, publisher_id, **changes) -> Publisher:
    check_fields(changes, EDITABLE_FIELDS)
    publisher = get_publisher(session, publisher_id)
    if "name" in changes:
        name = require_text(changes["name"], "Publisher name")
        if name_taken(session, Publisher.name, name, exclude_id=publisher.id):
            raise ConflictError(f"Publisher '{name}' already exists.")
        changes["name"] = name
    for field in ("address", "contact_info"):
        if field in changes:
            changes[field] = clean_text(changes[field])
    with atomic(session):
        for field, value in changes.items():
            setattr(publisher, field, value)
    return publisher


def delete_publisher(session: Session, publisher_id) -> None:
    """Delete a publisher that has no books in the catalogue."""
    publisher = get_publisher(session, publisher_id)
    if publisher.books:
        raise ConflictError(
            f"Publisher '{publisher.name}' has {len(publisher.books)} book(s) in the catalogue. "
            "Delete or reassign them first."
        )
    with atomic(session):
        session.delete(publisher)


def count_publishers(session: Session) -> int:
    return session.scalar(select(func.count(Publisher.id)))
