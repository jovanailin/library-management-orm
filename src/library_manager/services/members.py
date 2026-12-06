"""Members: registration, edits and removal."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from library_manager.database import atomic
from library_manager.errors import ConflictError
from library_manager.models import Loan, Member
from library_manager.services._common import check_fields, contains, get_or_raise, search_text
from library_manager.validation import clean_text, parse_date, require_text

EDITABLE_FIELDS = {"name", "address", "contact_info", "membership_date", "membership_type"}


def add_member(
    session: Session,
    name: str,
    membership_date,
    membership_type: str,
    address: str | None = None,
    contact_info: str | None = None,
) -> Member:
    """Register a member. Name, membership date (YYYY-MM-DD) and membership type are required."""
    member = Member(
        name=require_text(name, "Name"),
        membership_date=parse_date(membership_date, "Membership date"),
        membership_type=require_text(membership_type, "Membership type"),
        address=clean_text(address),
        contact_info=clean_text(contact_info),
    )
    with atomic(session):
        session.add(member)
    return member


def get_member(session: Session, member_id) -> Member:
    return get_or_raise(session, Member, member_id, "Member")


def search_members(session: Session, text: str | None = None) -> list[Member]:
    """Members whose name contains ``text`` (all if empty), sorted by name."""
    stmt = select(Member).order_by(Member.name, Member.id)
    text = search_text(text)
    if text:
        stmt = stmt.where(contains(Member.name, text))
    return list(session.scalars(stmt))


def list_members(session: Session) -> list[Member]:
    return search_members(session)


def update_member(session: Session, member_id, **changes) -> Member:
    check_fields(changes, EDITABLE_FIELDS)
    member = get_member(session, member_id)
    parsers = {
        "name": lambda v: require_text(v, "Name"),
        "membership_date": lambda v: parse_date(v, "Membership date"),
        "membership_type": lambda v: require_text(v, "Membership type"),
        "address": clean_text,
        "contact_info": clean_text,
    }
    values = {field: parsers[field](value) for field, value in changes.items()}
    with atomic(session):
        for field, value in values.items():
            setattr(member, field, value)
    return member


def active_loan_count(session: Session, member_id) -> int:
    member = get_member(session, member_id)
    return session.scalar(select(func.count(Loan.id)).where(Loan.member_id == member.id, Loan.is_active))


def active_loan_counts(session: Session) -> dict[int, int]:
    """Books currently on loan per member id, in one grouped query. Members with none are absent."""
    stmt = select(Loan.member_id, func.count(Loan.id)).where(Loan.is_active).group_by(Loan.member_id)
    return {member_id: count for member_id, count in session.execute(stmt)}


def delete_member(session: Session, member_id) -> None:
    """Remove a member together with their loan and reservation history.

    Not allowed while the member still has a book: it has to be returned first.
    """
    member = get_member(session, member_id)
    out = active_loan_count(session, member.id)
    if out:
        raise ConflictError(f"{member.name} still has {out} book(s) on loan. They must be returned first.")
    with atomic(session):
        session.delete(member)


def count_members(session: Session) -> int:
    return session.scalar(select(func.count(Member.id)))
