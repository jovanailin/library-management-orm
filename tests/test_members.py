from datetime import date

import pytest
from sqlalchemy import func, select

from library_manager.errors import ConflictError, NotFoundError, ValidationError
from library_manager.models import Loan, Reservation
from library_manager.services import loans, members, reservations

from conftest import TODAY, book_id, member_id


def test_add_member_parses_and_requires_fields(session):
    member = members.add_member(session, " Mila ", "2024-05-01", "Student", address="", contact_info="mila@example.com")
    assert (member.name, member.membership_date, member.address) == ("Mila", date(2024, 5, 1), None)
    with pytest.raises(ValidationError, match="YYYY-MM-DD"):
        members.add_member(session, "Mila", "1.5.2024", "Student")
    with pytest.raises(ValidationError, match="Membership type"):
        members.add_member(session, "Mila", "2024-05-01", " ")


def test_update_member(library):
    ana = member_id(library, "Ana Marković")
    members.update_member(library, ana, membership_type="Standard", membership_date="2025-01-01", address="")
    member = members.get_member(library, ana)
    assert (member.membership_type, member.membership_date, member.address) == ("Standard", date(2025, 1, 1), None)
    with pytest.raises(ValidationError):
        members.update_member(library, ana, name="")
    with pytest.raises(ValidationError, match="cannot be changed"):
        members.update_member(library, ana, loans=[])


def test_search_members(library):
    assert [m.name for m in members.search_members(library, "ović")] == [
        "Ana Marković",
        "Elena Popović",
        "Luka Petrović",
        "Marko Stanković",
    ]
    assert members.count_members(library) == 5


def test_member_with_a_book_cannot_be_deleted(library):
    luka = member_id(library, "Luka Petrović")
    loan = loans.borrow_book(library, book_id(library, "Moby-Dick"), luka, today=TODAY)
    reservations.reserve_book(library, book_id(library, "Emma"), luka, today=TODAY)
    assert members.active_loan_counts(library) == {luka: 1}
    with pytest.raises(ConflictError, match="1 book"):
        members.delete_member(library, luka)

    loans.return_book(library, loan.id, today=TODAY)
    members.delete_member(library, luka)
    with pytest.raises(NotFoundError):
        members.get_member(library, luka)
    # the member's history is removed with them
    assert library.scalar(select(func.count(Loan.id))) == 0
    assert library.scalar(select(func.count(Reservation.id))) == 0
