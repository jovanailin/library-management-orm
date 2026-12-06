"""ORM models: each class is mapped to one table.

The relationships (``Author.books``, ``Book.loans``, ...) exist only on the Python side.
In the database they are plain foreign key columns; SQLAlchemy uses them to load the
related objects and to write the right ids when objects are linked in Python.
"""

import enum
from datetime import date

from sqlalchemy import CheckConstraint, Date, Enum, ForeignKey, String, Text, func, select
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import DeclarativeBase, Mapped, column_property, mapped_column, relationship


class Base(DeclarativeBase):
    """Base class of all models; ``Base.metadata`` holds the table definitions."""


class Author(Base):
    __tablename__ = "authors"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    nationality: Mapped[str | None] = mapped_column(String(100))
    bio: Mapped[str | None] = mapped_column(Text)

    books: Mapped[list["Book"]] = relationship(back_populates="author", order_by="Book.title")

    def __repr__(self) -> str:
        return f"Author(id={self.id}, name={self.name!r})"


class Publisher(Base):
    __tablename__ = "publishers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(Text)
    contact_info: Mapped[str | None] = mapped_column(String(200))

    books: Mapped[list["Book"]] = relationship(back_populates="publisher", order_by="Book.title")

    def __repr__(self) -> str:
        return f"Publisher(id={self.id}, name={self.name!r})"


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)

    books: Mapped[list["Book"]] = relationship(back_populates="category", order_by="Book.title")

    def __repr__(self) -> str:
        return f"Category(id={self.id}, name={self.name!r})"


class Book(Base):
    """A title in the catalogue. ``total_copies`` is how many copies the library owns."""

    __tablename__ = "books"
    __table_args__ = (CheckConstraint("total_copies >= 0", name="ck_books_total_copies_non_negative"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    author_id: Mapped[int] = mapped_column(ForeignKey("authors.id", ondelete="RESTRICT"))
    publisher_id: Mapped[int] = mapped_column(ForeignKey("publishers.id", ondelete="RESTRICT"))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))
    isbn: Mapped[str | None] = mapped_column(String(13), unique=True)
    shelf_location: Mapped[str | None] = mapped_column(String(50))
    total_copies: Mapped[int] = mapped_column(default=1)
    published_year: Mapped[int | None]

    author: Mapped[Author] = relationship(back_populates="books")
    publisher: Mapped[Publisher] = relationship(back_populates="books")
    category: Mapped[Category | None] = relationship(back_populates="books")
    # Loans and reservations belong to the book: deleting the book deletes its history.
    loans: Mapped[list["Loan"]] = relationship(
        back_populates="book", cascade="all, delete-orphan", order_by="Loan.borrowed_on"
    )
    reservations: Mapped[list["Reservation"]] = relationship(
        back_populates="book", cascade="all, delete-orphan", order_by="Reservation.reserved_on"
    )

    # copies_on_loan is attached below, after Loan is defined.

    @property
    def available_copies(self) -> int:
        """Copies on the shelf: owned copies minus copies currently on loan."""
        return self.total_copies - self.copies_on_loan

    def __repr__(self) -> str:
        return f"Book(id={self.id}, title={self.title!r})"


class Member(Base):
    __tablename__ = "members"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(Text)
    contact_info: Mapped[str | None] = mapped_column(String(200))
    membership_date: Mapped[date] = mapped_column(Date)
    membership_type: Mapped[str] = mapped_column(String(50))

    loans: Mapped[list["Loan"]] = relationship(
        back_populates="member", cascade="all, delete-orphan", order_by="Loan.borrowed_on"
    )
    reservations: Mapped[list["Reservation"]] = relationship(
        back_populates="member", cascade="all, delete-orphan", order_by="Reservation.reserved_on"
    )

    def __repr__(self) -> str:
        return f"Member(id={self.id}, name={self.name!r})"


class Loan(Base):
    """One copy of a book lent to a member. A loan is active until ``returned_on`` is set."""

    __tablename__ = "loans"
    __table_args__ = (
        CheckConstraint("due_on >= borrowed_on", name="ck_loans_due_not_before_borrowed"),
        CheckConstraint(
            "returned_on IS NULL OR returned_on >= borrowed_on", name="ck_loans_returned_not_before_borrowed"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"))
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id", ondelete="CASCADE"))
    borrowed_on: Mapped[date] = mapped_column(Date)
    due_on: Mapped[date] = mapped_column(Date)
    returned_on: Mapped[date | None] = mapped_column(Date)

    book: Mapped[Book] = relationship(back_populates="loans")
    member: Mapped[Member] = relationship(back_populates="loans")

    @hybrid_property
    def is_active(self) -> bool:
        """True while the copy has not been returned. Works on objects and in queries."""
        return self.returned_on is None

    @is_active.inplace.expression
    @classmethod
    def _is_active_expression(cls):
        return cls.returned_on.is_(None)

    def is_overdue(self, today: date) -> bool:
        return self.returned_on is None and self.due_on < today

    def status(self, today: date) -> str:
        """``"returned"``, ``"overdue"`` or ``"on loan"``, as of ``today``."""
        if self.returned_on is not None:
            return "returned"
        return "overdue" if self.due_on < today else "on loan"

    def __repr__(self) -> str:
        return f"Loan(id={self.id}, book_id={self.book_id}, member_id={self.member_id})"


class ReservationStatus(str, enum.Enum):
    PENDING = "pending"
    FULFILLED = "fulfilled"
    CANCELLED = "cancelled"


class Reservation(Base):
    """A member's request to borrow a book. While pending, one free copy is held for the member."""

    __tablename__ = "reservations"

    id: Mapped[int] = mapped_column(primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"))
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id", ondelete="CASCADE"))
    reserved_on: Mapped[date] = mapped_column(Date)
    status: Mapped[ReservationStatus] = mapped_column(
        Enum(
            ReservationStatus,
            name="reservation_status",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
            length=20,
            values_callable=lambda statuses: [s.value for s in statuses],
        ),
        default=ReservationStatus.PENDING,
    )

    book: Mapped[Book] = relationship(back_populates="reservations")
    member: Mapped[Member] = relationship(back_populates="reservations")

    def __repr__(self) -> str:
        return (
            f"Reservation(id={self.id}, book_id={self.book_id}, member_id={self.member_id}, "
            f"status={self.status.value!r})"
        )


# Number of copies of a book that are out, computed by the database whenever a Book is
# loaded: a correlated subquery in the same SELECT, so listing books does not need one
# extra query per book.
Book.copies_on_loan = column_property(
    select(func.count(Loan.id))
    .where(Loan.book_id == Book.id, Loan.returned_on.is_(None))
    .correlate_except(Loan)
    .scalar_subquery()
)
