"""Service layer: the rules of the library, on top of the ORM models.

Every function takes a SQLAlchemy ``Session`` as its first argument, validates its
input, and either returns ORM objects or raises a ``LibraryError``. Writes are
committed inside ``database.atomic``, so a failed operation changes nothing.
"""
