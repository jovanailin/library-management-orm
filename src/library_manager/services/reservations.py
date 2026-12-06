"""Reservations: a member asks for a book; one copy is then held for them.

A book can have one pending reservation at a time. The reservation ends as
``fulfilled`` (the member borrowed the book, see ``loans.borrow_book``) or
``cancelled``. Closed reservations are kept as history.
"""

from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from library_manager.database import atomic
from library_manager.errors import ConflictError, ValidationError
from library_manager.models import Book, Member, Reservation, ReservationStatus
from library_manager.services._common import contains, get_or_raise, search_text
from library_manager.validation import parse_date


def reserve_book(session: Session, book_id, member_id, reserved_on=None, *, today: date | None = None) -> Reservation:
    """Create a pending reservation. ``reserved_on`` defaults to today and cannot be in the past."""
    today = today or date.today()
    reserved_on = parse_date(reserved_on, "Reservation date", required=False) or today
    if reserved_on < today:
        raise ValidationError("The reservation date cannot be in the past.")
    book = get_or_raise(session, Book, book_id, "Book", for_update=True)
    member = get_or_raise(session, Member, member_id, "Member")

    existing = session.scalars(
        select(Reservation).where(Reservation.book_id == book.id, Reservation.status == ReservationStatus.PENDING)
    ).first()
    if existing is not None:
        if existing.member_id == member.id:
            raise ConflictError(f"{member.name} already has a pending reservation for '{book.title}'.")
        raise ConflictError(
            f"'{book.title}' is already reserved by {existing.member.name} (reservation {existing.id})."
        )

    reservation = Reservation(book=book, member=member, reserved_on=reserved_on, status=ReservationStatus.PENDING)
    with atomic(session):
        session.add(reservation)
    return reservation


def get_reservation(session: Session, reservation_id) -> Reservation:
    return get_or_raise(session, Reservation, reservation_id, "Reservation")


def set_reservation_status(session: Session, reservation_id, status) -> Reservation:
    """Close a pending reservation as ``fulfilled`` or ``cancelled``."""
    new_status = parse_status(status)
    reservation = get_reservation(session, reservation_id)
    if reservation.status is not ReservationStatus.PENDING:
        raise ConflictError(f"Reservation {reservation.id} is already {reservation.status.value}.")
    if new_status is ReservationStatus.PENDING:
        raise ConflictError(f"Reservation {reservation.id} is already pending.")
    with atomic(session):
        reservation.status = new_status
    return reservation


def cancel_reservation(session: Session, reservation_id) -> Reservation:
    return set_reservation_status(session, reservation_id, ReservationStatus.CANCELLED)


def list_reservations(
    session: Session, status=None, text: str | None = None, *, member_id=None, book_id=None
) -> list[Reservation]:
    """Reservations, newest first. ``text`` filters on book title or member name."""
    stmt = (
        select(Reservation)
        .options(joinedload(Reservation.book), joinedload(Reservation.member))
        .order_by(Reservation.reserved_on.desc(), Reservation.id.desc())
    )
    if status not in (None, "", "all"):
        stmt = stmt.where(Reservation.status == parse_status(status))
    text = search_text(text)
    if text:
        stmt = stmt.where(
            or_(Reservation.book.has(contains(Book.title, text)), Reservation.member.has(contains(Member.name, text)))
        )
    if member_id is not None:
        stmt = stmt.where(Reservation.member_id == get_or_raise(session, Member, member_id, "Member").id)
    if book_id is not None:
        stmt = stmt.where(Reservation.book_id == get_or_raise(session, Book, book_id, "Book").id)
    return list(session.scalars(stmt))


def pending_reservations(session: Session) -> list[Reservation]:
    return list_reservations(session, ReservationStatus.PENDING)


def count_reservations(session: Session, status=None) -> int:
    stmt = select(func.count(Reservation.id))
    if status not in (None, "", "all"):
        stmt = stmt.where(Reservation.status == parse_status(status))
    return session.scalar(stmt)


def parse_status(value) -> ReservationStatus:
    if isinstance(value, ReservationStatus):
        return value
    try:
        return ReservationStatus(str(value).strip().lower())
    except ValueError:
        allowed = ", ".join(s.value for s in ReservationStatus)
        raise ValidationError(f"Unknown reservation status '{value}'. Use one of: {allowed}.") from None
