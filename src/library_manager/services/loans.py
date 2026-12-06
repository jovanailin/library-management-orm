"""Loans: lending a copy to a member and taking it back."""

from datetime import date, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from library_manager.database import atomic
from library_manager.errors import ConflictError, ValidationError
from library_manager.models import Book, Loan, Member, Reservation, ReservationStatus
from library_manager.services._common import contains, get_or_raise, search_text
from library_manager.validation import parse_date

DEFAULT_LOAN_DAYS = 14
STATUS_FILTERS = ("active", "overdue", "returned")


def borrow_book(
    session: Session,
    book_id,
    member_id,
    borrowed_on=None,
    due_on=None,
    *,
    today: date | None = None,
    loan_days: int = DEFAULT_LOAN_DAYS,
) -> Loan:
    """Lend one copy of a book to a member.

    ``borrowed_on`` defaults to today and ``due_on`` to ``loan_days`` after it. The loan
    is refused when no copy is free, or when the only free copies are held for other
    members' pending reservations. If the member had reserved the book, the reservation
    is marked fulfilled in the same database transaction as the loan.
    """
    today = today or date.today()
    borrowed_on = parse_date(borrowed_on, "Borrow date", required=False) or today
    due_on = parse_date(due_on, "Due date", required=False) or borrowed_on + timedelta(days=loan_days)
    if due_on < borrowed_on:
        raise ValidationError("The due date cannot be before the borrow date.")

    # Locking the book row (PostgreSQL) until the commit means two desks cannot both
    # lend the last copy. SQLite serialises writes on its own.
    book = get_or_raise(session, Book, book_id, "Book", for_update=True)
    member = get_or_raise(session, Member, member_id, "Member")

    on_loan = session.scalar(select(func.count(Loan.id)).where(Loan.book_id == book.id, Loan.is_active))
    free = book.total_copies - on_loan
    if free <= 0:
        if book.total_copies == 0:
            reason = "the library owns no copies"
        elif book.total_copies == 1:
            reason = "its only copy is on loan"
        else:
            reason = f"all {book.total_copies} copies are on loan"
        raise ConflictError(f"No copy of '{book.title}' is free: {reason}.")

    pending = session.scalars(
        select(Reservation).where(Reservation.book_id == book.id, Reservation.status == ReservationStatus.PENDING)
    ).all()
    own = [r for r in pending if r.member_id == member.id]
    others = [r for r in pending if r.member_id != member.id]
    if free <= len(others):
        names = ", ".join(r.member.name for r in others)
        raise ConflictError(f"The free copy of '{book.title}' is held for a reservation by {names}.")

    loan = Loan(book=book, member=member, borrowed_on=borrowed_on, due_on=due_on)
    with atomic(session):
        session.add(loan)
        for reservation in own:
            reservation.status = ReservationStatus.FULFILLED
    return loan


def return_book(session: Session, loan_id, returned_on=None, *, today: date | None = None) -> Loan:
    """Close a loan. ``returned_on`` defaults to today."""
    loan = get_loan(session, loan_id)
    if not loan.is_active:
        raise ConflictError(f"Loan {loan.id} was already closed on {loan.returned_on.isoformat()}.")
    returned_on = parse_date(returned_on, "Return date", required=False) or today or date.today()
    if returned_on < loan.borrowed_on:
        raise ValidationError("The return date cannot be before the borrow date.")
    with atomic(session):
        loan.returned_on = returned_on
    return loan


def get_loan(session: Session, loan_id) -> Loan:
    return get_or_raise(session, Loan, loan_id, "Loan")


def list_loans(
    session: Session,
    status: str | None = None,
    text: str | None = None,
    *,
    member_id=None,
    book_id=None,
    today: date | None = None,
) -> list[Loan]:
    """Loans, newest first.

    ``status`` is ``None`` (all), ``"active"`` (not returned, overdue included),
    ``"overdue"`` (not returned and past the due date) or ``"returned"``. ``text``
    filters on book title or member name.
    """
    stmt = (
        select(Loan)
        .options(joinedload(Loan.book), joinedload(Loan.member))
        .order_by(Loan.borrowed_on.desc(), Loan.id.desc())
    )
    stmt = stmt.where(*_status_conditions(status, today or date.today()))
    text = search_text(text)
    if text:
        stmt = stmt.where(or_(Loan.book.has(contains(Book.title, text)), Loan.member.has(contains(Member.name, text))))
    if member_id is not None:
        stmt = stmt.where(Loan.member_id == get_or_raise(session, Member, member_id, "Member").id)
    if book_id is not None:
        stmt = stmt.where(Loan.book_id == get_or_raise(session, Book, book_id, "Book").id)
    return list(session.scalars(stmt))


def overdue_loans(session: Session, today: date | None = None) -> list[Loan]:
    """Loans past their due date, the longest overdue first."""
    return sorted(list_loans(session, "overdue", today=today), key=lambda loan: (loan.due_on, loan.id))


def loans_for_member(session: Session, member_id) -> list[Loan]:
    return list_loans(session, member_id=member_id)


def count_loans(session: Session, status: str | None = None, *, today: date | None = None) -> int:
    stmt = select(func.count(Loan.id)).where(*_status_conditions(status, today or date.today()))
    return session.scalar(stmt)


def _status_conditions(status: str | None, today: date) -> list:
    if status in (None, "", "all"):
        return []
    if status == "active":
        return [Loan.is_active]
    if status == "overdue":
        return [Loan.is_active, Loan.due_on < today]
    if status == "returned":
        return [Loan.returned_on.is_not(None)]
    raise ValidationError(f"Unknown loan status '{status}'. Use one of: {', '.join(STATUS_FILTERS)}.")
