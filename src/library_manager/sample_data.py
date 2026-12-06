"""Load the sample catalogue and members from the CSV files in ``data/``.

Every row goes through the service layer, so the sample data is validated by the same
rules as data typed into the application (ISBN check digits, unique names, ...).
"""

import csv
from pathlib import Path

from sqlalchemy.orm import Session

from library_manager.errors import ConflictError, ValidationError
from library_manager.services import authors, books, categories, members, publishers

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
FILES = ("categories.csv", "publishers.csv", "authors.csv", "books.csv", "members.csv")


def read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_sample_data(session: Session, data_dir: Path | str = DATA_DIR) -> dict[str, int]:
    """Fill an empty database with the sample data. Returns the number of rows per table."""
    data_dir = Path(data_dir)
    missing = [name for name in FILES if not (data_dir / name).is_file()]
    if missing:
        raise ValidationError(f"Sample data files not found in {data_dir}: {', '.join(missing)}.")
    existing = (
        categories.count_categories(session)
        + publishers.count_publishers(session)
        + authors.count_authors(session)
        + books.count_books(session)
        + members.count_members(session)
    )
    if existing:
        raise ConflictError("The database already contains data. Sample data is loaded only into an empty database.")

    category_ids = {
        row["name"]: categories.add_category(session, **row).id for row in read_csv(data_dir / "categories.csv")
    }
    publisher_ids = {
        row["name"]: publishers.add_publisher(session, **row).id for row in read_csv(data_dir / "publishers.csv")
    }
    author_ids = {row["name"]: authors.add_author(session, **row).id for row in read_csv(data_dir / "authors.csv")}

    book_rows = read_csv(data_dir / "books.csv")
    for line, row in enumerate(book_rows, start=2):
        books.add_book(
            session,
            row["title"],
            _lookup(author_ids, row["author"], "author", line),
            _lookup(publisher_ids, row["publisher"], "publisher", line),
            category_id=_lookup(category_ids, row["category"], "category", line) if row["category"] else None,
            isbn=row["isbn"],
            shelf_location=row["shelf_location"],
            total_copies=row["total_copies"],
            published_year=row["published_year"],
        )

    member_rows = read_csv(data_dir / "members.csv")
    for row in member_rows:
        members.add_member(session, **row)

    return {
        "categories": len(category_ids),
        "publishers": len(publisher_ids),
        "authors": len(author_ids),
        "books": len(book_rows),
        "members": len(member_rows),
    }


def _lookup(ids: dict[str, int], name: str, kind: str, line: int) -> int:
    try:
        return ids[name]
    except KeyError:
        raise ValidationError(f"books.csv line {line}: unknown {kind} '{name}'.") from None
