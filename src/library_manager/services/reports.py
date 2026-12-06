"""Read-only summaries computed with SQL aggregates (COUNT, SUM, GROUP BY)."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from library_manager.models import Author, Book, Category, Loan, Member, ReservationStatus
from library_manager.services import authors, books, categories, loans, members, publishers, reservations


@dataclass(frozen=True)
class LibrarySummary:
    titles: int
    copies: int
    copies_on_loan: int
    authors: int
    publishers: int
    categories: int
    members: int
    loans_total: int
    loans_active: int
    loans_overdue: int
    reservations_pending: int

    @property
    def copies_available(self) -> int:
        return self.copies - self.copies_on_loan


def library_summary(session: Session, today: date | None = None) -> LibrarySummary:
    today = today or date.today()
    return LibrarySummary(
        titles=books.count_books(session),
        copies=books.count_copies(session),
        copies_on_loan=loans.count_loans(session, "active", today=today),
        authors=authors.count_authors(session),
        publishers=publishers.count_publishers(session),
        categories=categories.count_categories(session),
        members=members.count_members(session),
        loans_total=loans.count_loans(session, today=today),
        loans_active=loans.count_loans(session, "active", today=today),
        loans_overdue=loans.count_loans(session, "overdue", today=today),
        reservations_pending=reservations.count_reservations(session, ReservationStatus.PENDING),
    )


def loans_per_category(session: Session) -> list[tuple[str, int]]:
    """Number of loans per category, most borrowed first. Books without a category are grouped together."""
    stmt = (
        select(Category.name, func.count(Loan.id))
        .select_from(Loan)
        .join(Loan.book)
        .outerjoin(Book.category)
        .group_by(Category.name)
    )
    counts = [(name or "(no category)", n) for name, n in session.execute(stmt)]
    return sorted(counts, key=lambda item: (-item[1], item[0]))


def most_borrowed_books(session: Session, limit: int = 5) -> list[tuple[str, str, int]]:
    """(title, author, number of loans) for the most borrowed books."""
    n_loans = func.count(Loan.id)
    stmt = (
        select(Book.title, Author.name, n_loans.label("loans"))
        .join(Book.author)
        .join(Book.loans)
        .group_by(Book.id, Book.title, Author.name)
        .order_by(n_loans.desc(), Book.title)
        .limit(limit)
    )
    return [(row.title, row.name, row.loans) for row in session.execute(stmt)]


def overdue_report(session: Session, today: date | None = None) -> list[dict]:
    """One row per overdue loan: who has which book and how many days late it is."""
    today = today or date.today()
    return [
        {
            "loan_id": loan.id,
            "member": loan.member.name,
            "contact": loan.member.contact_info,
            "book": loan.book.title,
            "due_on": loan.due_on,
            "days_overdue": (today - loan.due_on).days,
        }
        for loan in loans.overdue_loans(session, today)
    ]


def busiest_members(session: Session, limit: int = 5) -> list[tuple[str, int]]:
    """(member name, number of loans) for the members who borrowed most."""
    n_loans = func.count(Loan.id)
    stmt = (
        select(Member.name, n_loans.label("loans"))
        .join(Member.loans)
        .group_by(Member.id, Member.name)
        .order_by(n_loans.desc(), Member.name)
        .limit(limit)
    )
    return [(row.name, row.loans) for row in session.execute(stmt)]
