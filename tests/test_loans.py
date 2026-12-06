from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from library_manager.errors import ConflictError, NotFoundError, ValidationError
from library_manager.models import Loan, ReservationStatus
from library_manager.services import books, loans, reservations

from conftest import TODAY, book_id, member_id


def test_borrow_uses_today_and_the_default_loan_period(library):
    moby = book_id(library, "Moby-Dick")
    loan = loans.borrow_book(library, moby, member_id(library, "Ana Marković"), today=TODAY)
    assert loan.borrowed_on == TODAY
    assert loan.due_on == TODAY + timedelta(days=loans.DEFAULT_LOAN_DAYS)
    assert loan.is_active
    assert books.available_copies(library, moby) == 0


def test_borrow_accepts_text_dates_and_checks_their_order(library):
    emma, ana = book_id(library, "Emma"), member_id(library, "Ana Marković")
    loan = loans.borrow_book(library, emma, ana, "2025-02-01", "2025-02-20")
    assert (loan.borrowed_on, loan.due_on) == (date(2025, 2, 1), date(2025, 2, 20))
    with pytest.raises(ValidationError, match="due date"):
        loans.borrow_book(library, emma, ana, "2025-02-10", "2025-02-01")


def test_no_loan_without_a_free_copy(library):
    moby = book_id(library, "Moby-Dick")
    loans.borrow_book(library, moby, member_id(library, "Ana Marković"), today=TODAY)
    with pytest.raises(ConflictError, match="No copy"):
        loans.borrow_book(library, moby, member_id(library, "Luka Petrović"), today=TODAY)
    assert loans.count_loans(library) == 1


def test_unknown_book_or_member_creates_nothing(library):
    with pytest.raises(NotFoundError, match="member"):
        loans.borrow_book(library, book_id(library, "Emma"), 999, today=TODAY)
    with pytest.raises(NotFoundError, match="book"):
        loans.borrow_book(library, 999, member_id(library, "Ana Marković"), today=TODAY)
    assert library.scalar(select(func.count(Loan.id))) == 0


def test_return_closes_the_loan_once(library):
    emma = book_id(library, "Emma")
    loan = loans.borrow_book(library, emma, member_id(library, "Sara Nikolić"), "2025-02-01")
    with pytest.raises(ValidationError, match="before the borrow date"):
        loans.return_book(library, loan.id, "2025-01-31")
    loans.return_book(library, loan.id, "2025-02-10")
    assert loan.returned_on == date(2025, 2, 10)
    assert not loan.is_active
    assert books.available_copies(library, emma) == 2
    with pytest.raises(ConflictError, match="already closed"):
        loans.return_book(library, loan.id, "2025-02-11")


def test_status_filters(library):
    ana, luka = member_id(library, "Ana Marković"), member_id(library, "Luka Petrović")
    late = loans.borrow_book(library, book_id(library, "Emma"), ana, "2025-01-10")  # due 2025-01-24
    current = loans.borrow_book(library, book_id(library, "Frankenstein"), luka, "2025-02-25")  # due 2025-03-11
    done = loans.borrow_book(library, book_id(library, "War and Peace"), luka, "2025-01-02")
    loans.return_book(library, done.id, "2025-01-20")

    def ids(status):
        return {loan.id for loan in loans.list_loans(library, status, today=TODAY)}

    assert ids(None) == {late.id, current.id, done.id}
    assert ids("active") == {late.id, current.id}  # returned loans are not active
    assert ids("overdue") == {late.id}
    assert ids("returned") == {done.id}
    assert [loan.id for loan in loans.overdue_loans(library, TODAY)] == [late.id]
    assert loans.count_loans(library, "overdue", today=TODAY) == 1
    with pytest.raises(ValidationError):
        loans.list_loans(library, "lost")


def test_list_loans_by_text_member_and_book(library):
    ana = member_id(library, "Ana Marković")
    emma = book_id(library, "Emma")
    loans.borrow_book(library, emma, ana, today=TODAY)
    loans.borrow_book(library, book_id(library, "Frankenstein"), member_id(library, "Luka Petrović"), today=TODAY)
    assert [loan.member.name for loan in loans.list_loans(library, text="marko")] == ["Ana Marković"]
    assert [loan.book.title for loan in loans.list_loans(library, text="frank")] == ["Frankenstein"]
    assert len(loans.loans_for_member(library, ana)) == 1
    assert len(loans.list_loans(library, book_id=emma)) == 1


def test_a_reserved_copy_is_held_for_the_member_who_reserved_it(library):
    karamazov = book_id(library, "The Brothers Karamazov")  # one copy
    ana, luka = member_id(library, "Ana Marković"), member_id(library, "Luka Petrović")
    reservation = reservations.reserve_book(library, karamazov, ana, today=TODAY)

    with pytest.raises(ConflictError, match="held for a reservation by Ana"):
        loans.borrow_book(library, karamazov, luka, today=TODAY)

    loans.borrow_book(library, karamazov, ana, today=TODAY)
    # loan and fulfilled reservation were committed together
    assert reservations.get_reservation(library, reservation.id).status is ReservationStatus.FULFILLED


def test_other_members_can_borrow_the_copies_that_are_not_held(library):
    pride = book_id(library, "Pride and Prejudice")  # three copies
    ana, luka = member_id(library, "Ana Marković"), member_id(library, "Luka Petrović")
    reservations.reserve_book(library, pride, ana, today=TODAY)
    loans.borrow_book(library, pride, luka, today=TODAY)
    loans.borrow_book(library, pride, member_id(library, "Sara Nikolić"), today=TODAY)
    with pytest.raises(ConflictError, match="held"):
        loans.borrow_book(library, pride, member_id(library, "Elena Popović"), today=TODAY)
    loans.borrow_book(library, pride, ana, today=TODAY)
    assert books.available_copies(library, pride) == 0
