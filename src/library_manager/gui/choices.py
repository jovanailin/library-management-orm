"""Options for the drop-down fields: (id, label) pairs read from the database."""

from sqlalchemy.orm import Session

from library_manager.services import authors, books, categories, members, publishers


def author_choices(session: Session) -> list[tuple[int, str]]:
    return [(a.id, a.name) for a in authors.list_authors(session)]


def publisher_choices(session: Session) -> list[tuple[int, str]]:
    return [(p.id, p.name) for p in publishers.list_publishers(session)]


def category_choices(session: Session) -> list[tuple[int, str]]:
    return [(c.id, c.name) for c in categories.list_categories(session)]


def book_choices(session: Session, *, show_free: bool = False) -> list[tuple[int, str]]:
    """Books labelled with title and ID (titles need not be unique), optionally with free copies."""
    result = []
    for book in books.list_books(session):
        label = f"{book.title} (ID {book.id})"
        if show_free:
            label += f", {book.available_copies} of {book.total_copies} free"
        result.append((book.id, label))
    return result


def member_choices(session: Session) -> list[tuple[int, str]]:
    return [(m.id, f"{m.name} (ID {m.id})") for m in members.list_members(session)]
