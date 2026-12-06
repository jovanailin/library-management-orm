from datetime import date

import pytest

from library_manager.errors import ConflictError, NotFoundError, ValidationError
from library_manager.models import ReservationStatus
from library_manager.services import reservations

from conftest import TODAY, book_id, member_id


def test_reserve_defaults_to_today_and_rejects_past_dates(library):
    emma, ana = book_id(library, "Emma"), member_id(library, "Ana Marković")
    with pytest.raises(ValidationError, match="past"):
        reservations.reserve_book(library, emma, ana, "2025-03-02", today=TODAY)
    reservation = reservations.reserve_book(library, emma, ana, today=TODAY)
    assert (reservation.reserved_on, reservation.status) == (TODAY, ReservationStatus.PENDING)
    later = reservations.reserve_book(library, book_id(library, "Moby-Dick"), ana, "2025-03-10", today=TODAY)
    assert later.reserved_on == date(2025, 3, 10)


def test_one_pending_reservation_per_book(library):
    emma = book_id(library, "Emma")
    ana, luka = member_id(library, "Ana Marković"), member_id(library, "Luka Petrović")
    first = reservations.reserve_book(library, emma, ana, today=TODAY)
    with pytest.raises(ConflictError, match="already has a pending reservation"):
        reservations.reserve_book(library, emma, ana, today=TODAY)
    with pytest.raises(ConflictError, match="already reserved by Ana"):
        reservations.reserve_book(library, emma, luka, today=TODAY)

    reservations.cancel_reservation(library, first.id)
    second = reservations.reserve_book(library, emma, luka, today=TODAY)
    assert second.status is ReservationStatus.PENDING


def test_unknown_book_or_member(library):
    with pytest.raises(NotFoundError):
        reservations.reserve_book(library, 999, member_id(library, "Ana Marković"), today=TODAY)
    with pytest.raises(NotFoundError):
        reservations.reserve_book(library, book_id(library, "Emma"), 999, today=TODAY)


def test_only_pending_reservations_change_status(library):
    reservation = reservations.reserve_book(
        library, book_id(library, "Emma"), member_id(library, "Ana Marković"), today=TODAY
    )
    with pytest.raises(ValidationError, match="Unknown reservation status"):
        reservations.set_reservation_status(library, reservation.id, "lost")
    with pytest.raises(ConflictError, match="already pending"):
        reservations.set_reservation_status(library, reservation.id, "pending")
    reservations.set_reservation_status(library, reservation.id, "Fulfilled")
    assert reservation.status is ReservationStatus.FULFILLED
    with pytest.raises(ConflictError, match="already fulfilled"):
        reservations.cancel_reservation(library, reservation.id)


def test_list_and_count_by_status(library):
    ana, luka = member_id(library, "Ana Marković"), member_id(library, "Luka Petrović")
    kept = reservations.reserve_book(library, book_id(library, "Emma"), ana, today=TODAY)
    dropped = reservations.reserve_book(library, book_id(library, "Frankenstein"), luka, today=TODAY)
    reservations.cancel_reservation(library, dropped.id)

    assert [r.id for r in reservations.pending_reservations(library)] == [kept.id]
    assert [r.id for r in reservations.list_reservations(library, "cancelled")] == [dropped.id]
    assert len(reservations.list_reservations(library)) == 2
    assert [r.id for r in reservations.list_reservations(library, text="frankenstein")] == [dropped.id]
    assert [r.id for r in reservations.list_reservations(library, member_id=ana)] == [kept.id]
    assert reservations.count_reservations(library, ReservationStatus.PENDING) == 1
    assert reservations.count_reservations(library) == 2
