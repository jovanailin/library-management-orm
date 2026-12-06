"""Helpers shared by the service modules."""

from typing import TypeVar

from sqlalchemy import func, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from library_manager.errors import NotFoundError, ValidationError
from library_manager.models import Base
from library_manager.validation import clean_text, parse_id

M = TypeVar("M", bound=Base)


def get_or_raise(session: Session, model: type[M], record_id, label: str, *, for_update: bool = False) -> M:
    """Load a record by primary key or raise ``NotFoundError``.

    ``for_update`` adds ``FOR UPDATE`` to the SELECT, which locks the row until the
    transaction ends on databases that support it (PostgreSQL). SQLite ignores it.
    """
    record_id = parse_id(record_id, f"{label} ID")
    if for_update:
        # Lock with a minimal SELECT id ... FOR UPDATE, then load the object with fresh values.
        session.execute(select(model.id).where(model.id == record_id).with_for_update())
        record = session.get(model, record_id, populate_existing=True)
    else:
        record = session.get(model, record_id)
    if record is None:
        raise NotFoundError(f"There is no {label.lower()} with ID {record_id}.")
    return record


def contains(column: InstrumentedAttribute, text: str):
    """Case-insensitive "contains" filter. ``%`` and ``_`` typed by the user match literally."""
    return column.icontains(text, autoescape=True)


def search_text(text: str | None) -> str | None:
    """Normalise a search box value: ``None`` means "no filter"."""
    return clean_text(text)


def name_taken(session: Session, column: InstrumentedAttribute, name: str, exclude_id: int | None = None) -> bool:
    """True if another row already has this name, ignoring case.

    Both sides go through the database's ``lower()``, so the comparison is consistent
    within one database. (SQLite's ``lower()`` folds ASCII letters only.)
    """
    model = column.class_
    stmt = select(model.id).where(func.lower(column) == func.lower(name))
    if exclude_id is not None:
        stmt = stmt.where(model.id != exclude_id)
    return session.scalars(stmt.limit(1)).first() is not None


def check_fields(changes: dict, editable: set[str]) -> None:
    """Reject an update that names no field or a field that may not be edited."""
    if not changes:
        raise ValidationError("No changes were given.")
    unknown = sorted(set(changes) - editable)
    if unknown:
        raise ValidationError(f"These fields cannot be changed: {', '.join(unknown)}.")
