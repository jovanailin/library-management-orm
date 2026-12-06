"""The mapping itself: tables, constraints and computed attributes."""

from datetime import date

import pytest
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError

from library_manager import atomic
from library_manager.models import Author, Book, Loan, Member, Publisher, Reservation, ReservationStatus


def make_book(session, copies=2, isbn=None):
    book = Book(
        title="Emma", author=Author(name="Jane Austen"), publisher=Publisher(name="P"), total_copies=copies, isbn=isbn
    )
    member = Member(name="Ana", membership_date=date(2024, 1, 1), membership_type="Student")
    session.add_all([book, member])
    session.commit()
    return book, member


def test_schema_has_one_table_per_model(engine):
    assert set(inspect(engine).get_table_names()) == {
        "authors",
        "publishers",
        "categories",
        "books",
        "members",
        "loans",
        "reservations",
    }


def test_foreign_keys_are_enforced(session):
    session.add(Book(title="Orphan", author_id=999, publisher_id=999, total_copies=1))
    with pytest.raises(IntegrityError):
        session.commit()


def test_check_constraints_reject_impossible_rows(session):
    book, member = make_book(session)
    book.total_copies = -1
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    session.add(Loan(book=book, member=member, borrowed_on=date(2024, 5, 10), due_on=date(2024, 5, 1)))
    with pytest.raises(IntegrityError):
        session.commit()


def test_isbn_is_unique_in_the_database(session):
    book, _ = make_book(session, isbn="9780141439587")
    session.add(Book(title="Emma again", author=book.author, publisher=book.publisher, isbn="9780141439587"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_reservation_status_is_stored_as_text_and_checked(session):
    book, member = make_book(session)
    session.add(Reservation(book=book, member=member, reserved_on=date(2024, 6, 1)))
    session.commit()
    stored = session.execute(text("SELECT status FROM reservations")).scalar_one()
    assert stored == "pending"
    with pytest.raises(IntegrityError):
        session.execute(
            text(
                "INSERT INTO reservations (book_id, member_id, reserved_on, status) "
                "VALUES (:b, :m, '2024-06-02', 'lost')"
            ),
            {"b": book.id, "m": member.id},
        )
        session.commit()


def test_copies_on_loan_is_computed_in_the_select(session):
    book, member = make_book(session, copies=2)
    assert (book.copies_on_loan, book.available_copies) == (0, 2)

    loan = Loan(book=book, member=member, borrowed_on=date(2024, 5, 1), due_on=date(2024, 5, 15))
    session.add(loan)
    session.commit()  # the commit expires the book, so the next access reloads the count
    assert (book.copies_on_loan, book.available_copies) == (1, 1)

    loan.returned_on = date(2024, 5, 10)
    session.commit()
    assert book.available_copies == 2


def test_is_active_works_on_objects_and_in_queries(session):
    book, member = make_book(session)
    open_loan = Loan(book=book, member=member, borrowed_on=date(2024, 5, 1), due_on=date(2024, 5, 15))
    closed = Loan(
        book=book, member=member, borrowed_on=date(2024, 4, 1), due_on=date(2024, 4, 15), returned_on=date(2024, 4, 9)
    )
    session.add_all([open_loan, closed])
    session.commit()
    assert open_loan.is_active and not closed.is_active
    assert session.scalars(select(Loan.id).where(Loan.is_active)).all() == [open_loan.id]


def test_loan_status_depends_on_the_day(session):
    book, member = make_book(session)
    loan = Loan(book=book, member=member, borrowed_on=date(2024, 5, 1), due_on=date(2024, 5, 15))
    assert loan.status(date(2024, 5, 15)) == "on loan"
    assert loan.status(date(2024, 5, 16)) == "overdue"
    loan.returned_on = date(2024, 5, 20)
    assert loan.status(date(2024, 5, 30)) == "returned"


def test_atomic_rolls_back_everything_on_error(session):
    with pytest.raises(RuntimeError):
        with atomic(session):
            session.add(Author(name="Never saved"))
            session.flush()
            raise RuntimeError("boom")
    assert session.scalar(select(func.count(Author.id))) == 0
    # the session is usable again
    with atomic(session):
        session.add(Author(name="Saved"))
    assert session.scalar(select(func.count(Author.id))) == 1


def test_reservation_default_status_is_pending(session):
    book, member = make_book(session)
    reservation = Reservation(book=book, member=member, reserved_on=date(2024, 6, 1))
    session.add(reservation)
    session.commit()
    assert reservation.status is ReservationStatus.PENDING
