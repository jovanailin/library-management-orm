"""Categories: add, find, edit and delete."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from library_manager.database import atomic
from library_manager.errors import ConflictError
from library_manager.models import Category
from library_manager.services._common import check_fields, contains, get_or_raise, name_taken, search_text
from library_manager.validation import clean_text, require_text

EDITABLE_FIELDS = {"name", "description"}


def add_category(session: Session, name: str, description: str | None = None) -> Category:
    name = require_text(name, "Category name")
    if name_taken(session, Category.name, name):
        raise ConflictError(f"Category '{name}' already exists.")
    category = Category(name=name, description=clean_text(description))
    with atomic(session):
        session.add(category)
    return category


def get_category(session: Session, category_id) -> Category:
    return get_or_raise(session, Category, category_id, "Category")


def search_categories(session: Session, text: str | None = None) -> list[Category]:
    """Categories whose name contains ``text`` (all if it is empty), with their books."""
    stmt = select(Category).options(selectinload(Category.books)).order_by(Category.name)
    text = search_text(text)
    if text:
        stmt = stmt.where(contains(Category.name, text))
    return list(session.scalars(stmt))


def list_categories(session: Session) -> list[Category]:
    return search_categories(session)


def update_category(session: Session, category_id, **changes) -> Category:
    check_fields(changes, EDITABLE_FIELDS)
    category = get_category(session, category_id)
    if "name" in changes:
        name = require_text(changes["name"], "Category name")
        if name_taken(session, Category.name, name, exclude_id=category.id):
            raise ConflictError(f"Category '{name}' already exists.")
        changes["name"] = name
    if "description" in changes:
        changes["description"] = clean_text(changes["description"])
    with atomic(session):
        for field, value in changes.items():
            setattr(category, field, value)
    return category


def delete_category(session: Session, category_id) -> int:
    """Delete a category. Its books stay in the catalogue without a category.

    Returns the number of books that lost their category.
    """
    category = get_category(session, category_id)
    n_books = len(category.books)
    with atomic(session):
        # The ORM sets category_id to NULL on the loaded books before deleting the row.
        session.delete(category)
    return n_books


def count_categories(session: Session) -> int:
    return session.scalar(select(func.count(Category.id)))
