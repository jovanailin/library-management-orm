"""Authors, publishers, categories and books."""

from datetime import date

import pytest
from sqlalchemy import func, select

from library_manager.errors import ConflictError, NotFoundError, ValidationError
from library_manager.models import Book, Loan
from library_manager.services import authors, books, categories, loans, publishers

from conftest import TODAY, book_id, member_id


# --- authors ----------------------------------------------------------------------


def test_add_author_validates_the_name(session):
    with pytest.raises(ValidationError):
        authors.add_author(session, "  ")
    with pytest.raises(ValidationError):
        authors.add_author(session, "J")
    author = authors.add_author(session, "  Jane Austen ", nationality="", bio="Novelist")
    assert (author.name, author.nationality, author.bio) == ("Jane Austen", None, "Novelist")


def test_duplicate_author_names_are_compared_exactly_ignoring_case(session):
    authors.add_author(session, "Jane Austen")
    with pytest.raises(ConflictError):
        authors.add_author(session, "JANE AUSTEN")
    # A name that is only part of an existing name is a different author.
    assert authors.add_author(session, "Jane").name == "Jane"
    assert authors.count_authors(session) == 2


def test_search_authors_is_case_insensitive_and_literal(library):
    assert [a.name for a in authors.search_authors(library, "TOLST")] == ["Leo Tolstoy"]
    assert len(authors.search_authors(library, "")) == 9
    assert authors.search_authors(library, "%") == []  # % is a character, not a wildcard


def test_update_author(library):
    tolstoy = authors.search_authors(library, "Tolstoy")[0]
    authors.update_author(library, tolstoy.id, name="leo tolstoy", bio="")
    assert (tolstoy.name, tolstoy.bio) == ("leo tolstoy", None)
    with pytest.raises(ConflictError):
        authors.update_author(library, tolstoy.id, name="Jane Austen")
    with pytest.raises(ValidationError, match="cannot be changed"):
        authors.update_author(library, tolstoy.id, id=99)
    with pytest.raises(ValidationError, match="No changes"):
        authors.update_author(library, tolstoy.id)
    with pytest.raises(NotFoundError):
        authors.update_author(library, 999, name="Nobody")


def test_author_with_books_cannot_be_deleted(library):
    austen = authors.search_authors(library, "Austen")[0]
    assert authors.count_books_by_author(library, austen.id) == 2
    with pytest.raises(ConflictError, match="2 book"):
        authors.delete_author(library, austen.id)
    assert authors.get_author(library, austen.id).name == "Jane Austen"

    poet = authors.add_author(library, "Desanka Maksimović")
    authors.delete_author(library, poet.id)
    with pytest.raises(NotFoundError):
        authors.get_author(library, poet.id)


# --- publishers and categories ----------------------------------------------------


def test_publishers(library):
    with pytest.raises(ConflictError):
        publishers.add_publisher(library, "penguin classics")
    chicago = publishers.search_publishers(library, "Chicago")[0]
    with pytest.raises(ConflictError):
        publishers.delete_publisher(library, chicago.id)
    new = publishers.add_publisher(library, "Small Press", address="Novi Sad", contact_info="info@example.com")
    publishers.update_publisher(library, new.id, contact_info="")
    assert new.contact_info is None
    publishers.delete_publisher(library, new.id)
    assert publishers.count_publishers(library) == 3


def test_deleting_a_category_keeps_its_books(library):
    science = categories.search_categories(library, "Natural science")[0]
    origin_id = book_id(library, "The Origin of Species")
    assert categories.delete_category(library, science.id) == 1
    origin = books.get_book(library, origin_id)
    assert origin.category is None and origin.category_id is None
    with pytest.raises(ConflictError):
        categories.add_category(library, "POETRY")


# --- books --------------------------------------------------------------------------


def _ids(session):
    author = authors.search_authors(session, "Austen")[0].id
    publisher = publishers.search_publishers(session, "Penguin")[0].id
    return author, publisher


def test_add_book_checks_references_and_isbn(library):
    author, publisher = _ids(library)
    with pytest.raises(NotFoundError):
        books.add_book(library, "Persuasion", 999, publisher)
    with pytest.raises(NotFoundError):
        books.add_book(library, "Persuasion", author, publisher, category_id=999)
    with pytest.raises(ValidationError, match="check digit"):
        books.add_book(library, "Persuasion", author, publisher, isbn="978-0-14-143968-1")
    with pytest.raises(ConflictError, match="Pride and Prejudice"):
        books.add_book(library, "Persuasion", author, publisher, isbn="978-0-14-143951-8")
    with pytest.raises(ValidationError):
        books.add_book(library, "Persuasion", author, publisher, total_copies=-1)
    with pytest.raises(ValidationError, match="future"):
        books.add_book(library, "Persuasion", author, publisher, published_year=date.today().year + 5)
    assert books.count_books(library) == 12

    book = books.add_book(library, "Persuasion", author, publisher, total_copies="2", published_year="", category_id="")
    assert (book.isbn, book.published_year, book.category, book.available_copies) == (None, None, None, 2)


def test_two_books_without_isbn_are_allowed(library):
    author, publisher = _ids(library)
    books.add_book(library, "Sanditon", author, publisher)
    books.add_book(library, "Lady Susan", author, publisher)
    assert books.count_books(library) == 14


def test_search_books_by_title_author_or_isbn(library):
    assert [b.title for b in books.search_books(library, "austen")] == ["Emma", "Pride and Prejudice"]
    assert [b.title for b in books.search_books(library, "drina")] == ["The Bridge on the Drina"]
    assert [b.title for b in books.search_books(library, "978-0-226")] == ["The Bridge on the Drina"]
    assert len(books.search_books(library, None)) == 12


def test_total_copies_cannot_drop_below_copies_on_loan(library):
    karamazov = book_id(library, "The Brothers Karamazov")
    loans.borrow_book(library, karamazov, member_id(library, "Ana Marković"), today=TODAY)
    with pytest.raises(ConflictError, match="at least 1"):
        books.set_total_copies(library, karamazov, 0)
    books.set_total_copies(library, karamazov, 3)
    assert books.available_copies(library, karamazov) == 2
    assert books.is_available(library, karamazov)


def test_update_book_rejects_unknown_fields_and_duplicate_isbn(library):
    emma = book_id(library, "Emma")
    with pytest.raises(ValidationError, match="cannot be changed"):
        books.update_book(library, emma, available_copies=10)
    with pytest.raises(ConflictError):
        books.update_book(library, emma, isbn="9780141439518")
    books.update_book(library, emma, isbn="978-0-14-143958-7", shelf_location="A-AUS-2")
    assert books.get_book(library, emma).isbn == "9780141439587"


def test_book_on_loan_cannot_be_deleted_and_history_goes_with_the_book(library):
    emma = book_id(library, "Emma")
    loan = loans.borrow_book(library, emma, member_id(library, "Luka Petrović"), today=TODAY)
    with pytest.raises(ConflictError, match="on loan"):
        books.delete_book(library, emma)
    loans.return_book(library, loan.id, today=TODAY)
    books.delete_book(library, emma)
    assert library.get(Book, emma) is None
    assert library.scalar(select(func.count(Loan.id))) == 0


def test_count_copies(library):
    assert books.count_copies(library) == 22
