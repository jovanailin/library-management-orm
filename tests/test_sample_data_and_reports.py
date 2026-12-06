from datetime import date

import pytest

from library_manager.errors import ConflictError, ValidationError
from library_manager.sample_data import DATA_DIR, load_sample_data, read_csv
from library_manager.services import authors, books, loans, reports
from library_manager.validation import normalize_isbn

from conftest import TODAY, book_id, member_id


def test_sample_data_matches_the_csv_files(session):
    counts = load_sample_data(session)
    for table, n in counts.items():
        assert n == len(read_csv(DATA_DIR / f"{table}.csv"))
    assert counts == {"categories": 4, "publishers": 3, "authors": 9, "books": 12, "members": 5}


def test_every_sample_book_is_linked_and_has_a_valid_isbn(library):
    for row in read_csv(DATA_DIR / "books.csv"):
        book = books.get_book(library, book_id(library, row["title"]))
        assert book.author.name == row["author"]
        assert book.publisher.name == row["publisher"]
        assert book.category.name == row["category"]
        assert book.isbn == normalize_isbn(row["isbn"])
        assert book.total_copies == int(row["total_copies"])


def test_non_ascii_names_survive_the_round_trip(library):
    assert authors.search_authors(library, "Andrić")[0].books[0].title == "The Bridge on the Drina"


def test_sample_data_is_loaded_only_into_an_empty_database(library, tmp_path):
    with pytest.raises(ConflictError):
        load_sample_data(library)


def test_missing_sample_files_are_reported(session, tmp_path):
    with pytest.raises(ValidationError, match="not found"):
        load_sample_data(session, tmp_path)


def test_unknown_author_in_books_csv_is_reported(session, tmp_path):
    for name in ("categories.csv", "publishers.csv", "authors.csv", "members.csv"):
        (tmp_path / name).write_text((DATA_DIR / name).read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "books.csv").write_text(
        "title,author,publisher,category,isbn,published_year,shelf_location,total_copies\n"
        "Emma,Nobody,Penguin Classics,Classic fiction,,2003,A,1\n",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="line 2: unknown author 'Nobody'"):
        load_sample_data(session, tmp_path)


def test_summary_and_reports(library):
    ana, luka = member_id(library, "Ana Marković"), member_id(library, "Luka Petrović")
    emma, pride, origin = (
        book_id(library, "Emma"),
        book_id(library, "Pride and Prejudice"),
        book_id(library, "The Origin of Species"),
    )
    loans.borrow_book(library, emma, ana, "2025-01-02")  # overdue on TODAY
    first = loans.borrow_book(library, emma, luka, "2025-01-05")
    loans.return_book(library, first.id, "2025-01-15")
    loans.borrow_book(library, pride, luka, "2025-02-25")
    loans.borrow_book(library, origin, luka, "2025-02-26")

    summary = reports.library_summary(library, today=TODAY)
    assert (summary.titles, summary.copies, summary.members) == (12, 22, 5)
    assert (summary.loans_total, summary.loans_active, summary.loans_overdue) == (4, 3, 1)
    assert summary.copies_available == 19

    assert reports.loans_per_category(library) == [("Classic fiction", 3), ("Natural science", 1)]
    assert reports.most_borrowed_books(library, limit=2) == [
        ("Emma", "Jane Austen", 2),
        ("Pride and Prejudice", "Jane Austen", 1),
    ]
    assert reports.busiest_members(library) == [("Luka Petrović", 3), ("Ana Marković", 1)]
    overdue = reports.overdue_report(library, TODAY)
    assert [(row["member"], row["book"], row["due_on"], row["days_overdue"]) for row in overdue] == [
        ("Ana Marković", "Emma", date(2025, 1, 16), 46)
    ]
