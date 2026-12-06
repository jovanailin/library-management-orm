"""Books: the catalogue and the number of copies."""

from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from library_manager.database import atomic
from library_manager.errors import ConflictError, ValidationError
from library_manager.models import Author, Book, Category, Loan, Publisher
from library_manager.services._common import check_fields, contains, get_or_raise, search_text
from library_manager.validation import clean_text, normalize_isbn, parse_id, parse_int, require_text

EDITABLE_FIELDS = {
    "title",
    "author_id",
    "publisher_id",
    "category_id",
    "isbn",
    "shelf_location",
    "total_copies",
    "published_year",
}


def add_book(
    session: Session,
    title: str,
    author_id,
    publisher_id,
    *,
    category_id=None,
    isbn: str | None = None,
    shelf_location: str | None = None,
    total_copies=1,
    published_year=None,
) -> Book:
    """Add a title to the catalogue. Author and publisher are required, the category is optional."""
    title = require_text(title, "Title")
    author = get_or_raise(session, Author, author_id, "Author")
    publisher = get_or_raise(session, Publisher, publisher_id, "Publisher")
    category = _optional_category(session, category_id)
    isbn = _unique_isbn(session, isbn)
    book = Book(
        title=title,
        author=author,
        publisher=publisher,
        category=category,
        isbn=isbn,
        shelf_location=clean_text(shelf_location),
        total_copies=parse_int(total_copies, "Number of copies", minimum=0),
        published_year=_parse_year(published_year),
    )
    with atomic(session):
        session.add(book)
    return book


def get_book(session: Session, book_id) -> Book:
    return get_or_raise(session, Book, book_id, "Book")


def search_books(session: Session, text: str | None = None) -> list[Book]:
    """Books whose title, author name or ISBN contains ``text`` (all if empty), sorted by title."""
    stmt = (
        select(Book)
        .options(joinedload(Book.author), joinedload(Book.publisher), joinedload(Book.category))
        .order_by(Book.title, Book.id)
    )
    text = search_text(text)
    if text:
        stmt = stmt.where(
            or_(
                contains(Book.title, text),
                Book.author.has(contains(Author.name, text)),
                contains(Book.isbn, text.replace("-", "").replace(" ", "")),
            )
        )
    return list(session.scalars(stmt))


def list_books(session: Session) -> list[Book]:
    return search_books(session)


def update_book(session: Session, book_id, **changes) -> Book:
    check_fields(changes, EDITABLE_FIELDS)
    book = get_book(session, book_id)
    values = {}
    if "title" in changes:
        values["title"] = require_text(changes["title"], "Title")
    if "author_id" in changes:
        values["author"] = get_or_raise(session, Author, changes["author_id"], "Author")
    if "publisher_id" in changes:
        values["publisher"] = get_or_raise(session, Publisher, changes["publisher_id"], "Publisher")
    if "category_id" in changes:
        values["category"] = _optional_category(session, changes["category_id"])
    if "isbn" in changes:
        values["isbn"] = _unique_isbn(session, changes["isbn"], exclude_id=book.id)
    if "shelf_location" in changes:
        values["shelf_location"] = clean_text(changes["shelf_location"])
    if "total_copies" in changes:
        values["total_copies"] = _checked_total(session, book, changes["total_copies"])
    if "published_year" in changes:
        values["published_year"] = _parse_year(changes["published_year"])
    with atomic(session):
        for field, value in values.items():
            setattr(book, field, value)
    return book


def set_total_copies(session: Session, book_id, total_copies) -> Book:
    """Change how many copies the library owns (after buying or discarding copies)."""
    return update_book(session, book_id, total_copies=total_copies)


def copies_on_loan(session: Session, book_id) -> int:
    """Copies of the book that are currently lent out, counted from the loans table."""
    book_id = parse_id(book_id, "Book ID")
    return session.scalar(select(func.count(Loan.id)).where(Loan.book_id == book_id, Loan.is_active))


def available_copies(session: Session, book_id) -> int:
    book = get_book(session, book_id)
    return book.total_copies - copies_on_loan(session, book.id)


def is_available(session: Session, book_id) -> bool:
    return available_copies(session, book_id) > 0


def delete_book(session: Session, book_id) -> None:
    """Delete a book and its loan and reservation history. Not allowed while a copy is out."""
    book = get_book(session, book_id)
    out = copies_on_loan(session, book.id)
    if out:
        raise ConflictError(f"'{book.title}' cannot be deleted: {out} copy(ies) are on loan.")
    with atomic(session):
        session.delete(book)


def count_books(session: Session) -> int:
    """Number of titles in the catalogue."""
    return session.scalar(select(func.count(Book.id)))


def count_copies(session: Session) -> int:
    """Number of copies the library owns, over all titles."""
    return session.scalar(select(func.coalesce(func.sum(Book.total_copies), 0)))


def _optional_category(session: Session, category_id) -> Category | None:
    if category_id is None or (isinstance(category_id, str) and not category_id.strip()):
        return None
    return get_or_raise(session, Category, category_id, "Category")


def _unique_isbn(session: Session, isbn, exclude_id: int | None = None) -> str | None:
    isbn = normalize_isbn(isbn)
    if isbn is None:
        return None
    stmt = select(Book).where(Book.isbn == isbn)
    if exclude_id is not None:
        stmt = stmt.where(Book.id != exclude_id)
    other = session.scalars(stmt).first()
    if other is not None:
        raise ConflictError(f"ISBN {isbn} is already used by '{other.title}' (ID {other.id}).")
    return isbn


def _checked_total(session: Session, book: Book, total_copies) -> int:
    total = parse_int(total_copies, "Number of copies", minimum=0)
    out = copies_on_loan(session, book.id)
    if total < out:
        raise ConflictError(f"'{book.title}' has {out} copy(ies) on loan, so it must keep at least {out}.")
    return total


def _parse_year(value) -> int | None:
    year = parse_int(value, "Publication year", required=False, minimum=1)
    if year is not None and year > date.today().year + 1:
        raise ValidationError(f"Publication year {year} is in the future.")
    return year
