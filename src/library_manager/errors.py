"""Exceptions raised by the service layer.

The GUI catches ``LibraryError`` and shows its message, so every message is written
for the person at the library desk.
"""


class LibraryError(Exception):
    """Base class for every error the application reports to the user."""


class ValidationError(LibraryError, ValueError):
    """Input is missing or malformed (empty name, bad date, invalid ISBN, ...)."""


class NotFoundError(LibraryError, LookupError):
    """No record with the requested id exists."""


class ConflictError(LibraryError):
    """The request is well formed but breaks a rule of the library.

    Examples: a duplicate ISBN, borrowing a book with no free copy, deleting an
    author who still has books in the catalogue.
    """
