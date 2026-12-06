"""Library management with SQLAlchemy ORM and a Tkinter desktop interface.

Layers, from the database up:

- ``models``: ORM classes mapped to tables, with their relationships.
- ``database``: engine, sessions, schema creation and the ``atomic`` commit helper.
- ``services``: the rules of the library (validation, loans, reservations, reports).
- ``gui``: Tkinter windows that call the services.
"""

from library_manager.database import atomic, create_schema, make_engine, make_session_factory
from library_manager.errors import ConflictError, LibraryError, NotFoundError, ValidationError
from library_manager.models import (
    Author,
    Base,
    Book,
    Category,
    Loan,
    Member,
    Publisher,
    Reservation,
    ReservationStatus,
)
from library_manager.sample_data import load_sample_data

__version__ = "1.0.0"

__all__ = [
    "Author",
    "Base",
    "Book",
    "Category",
    "ConflictError",
    "LibraryError",
    "Loan",
    "Member",
    "NotFoundError",
    "Publisher",
    "Reservation",
    "ReservationStatus",
    "ValidationError",
    "atomic",
    "create_schema",
    "load_sample_data",
    "make_engine",
    "make_session_factory",
]
