"""Parsing and validation of user input.

The GUI hands over the raw text of each entry field. These helpers turn it into
Python values or raise ``ValidationError`` with a message that names the field.
"""

from datetime import date

from library_manager.errors import ValidationError


def clean_text(value: str | None) -> str | None:
    """Strip whitespace; return ``None`` for an empty or missing value."""
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def require_text(value: str | None, field: str, min_length: int = 1) -> str:
    """Return the stripped text, or raise if it is empty or too short."""
    text = clean_text(value)
    if text is None:
        raise ValidationError(f"{field} is required.")
    if len(text) < min_length:
        raise ValidationError(f"{field} must have at least {min_length} characters.")
    return text


def parse_int(value, field: str, *, required: bool = True, minimum: int | None = None) -> int | None:
    """Parse an integer from text or an int.

    Empty input gives ``None`` when ``required`` is false. ``bool`` is rejected so
    that ``True`` is not silently read as 1.
    """
    if isinstance(value, bool):
        raise ValidationError(f"{field} must be a whole number.")
    if isinstance(value, int):
        number = value
    else:
        text = clean_text(value)
        if text is None:
            if required:
                raise ValidationError(f"{field} is required.")
            return None
        try:
            number = int(text)
        except ValueError:
            raise ValidationError(f"{field} must be a whole number, got '{text}'.") from None
    if minimum is not None and number < minimum:
        raise ValidationError(f"{field} must be at least {minimum}.")
    return number


def parse_id(value, field: str = "ID") -> int:
    """Parse a database id: a whole number of at least 1."""
    return parse_int(value, field, required=True, minimum=1)


def parse_date(value, field: str, *, required: bool = True) -> date | None:
    """Parse a date given as ``date`` or as ``YYYY-MM-DD`` text."""
    if isinstance(value, date):
        return value
    text = clean_text(value)
    if text is None:
        if required:
            raise ValidationError(f"{field} is required.")
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValidationError(f"{field} must be a date in the form YYYY-MM-DD, got '{text}'.") from None


def normalize_isbn(value: str | None) -> str | None:
    """Return the ISBN as bare digits (and a final X for ISBN-10), or ``None`` if empty.

    Hyphens and spaces are removed. The check digit is verified, so a mistyped
    ISBN is caught at the desk instead of ending up in the catalogue.
    """
    text = clean_text(value)
    if text is None:
        return None
    isbn = text.replace("-", "").replace(" ", "").upper()
    if len(isbn) == 13 and isbn.isdigit():
        if _isbn13_check_digit(isbn[:12]) != isbn[12]:
            raise ValidationError(f"ISBN '{text}' has an invalid check digit.")
        return isbn
    if len(isbn) == 10 and isbn[:9].isdigit() and (isbn[9].isdigit() or isbn[9] == "X"):
        if _isbn10_check_digit(isbn[:9]) != isbn[9]:
            raise ValidationError(f"ISBN '{text}' has an invalid check digit.")
        return isbn
    raise ValidationError(f"ISBN '{text}' must have 10 or 13 digits.")


def _isbn13_check_digit(first12: str) -> str:
    # Weights alternate 1, 3, 1, 3, ...; the check digit makes the weighted sum a multiple of 10.
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(first12))
    return str((10 - total % 10) % 10)


def _isbn10_check_digit(first9: str) -> str:
    # Weights 10 down to 2; the check digit makes the weighted sum a multiple of 11 (10 is written X).
    total = sum(int(d) * (10 - i) for i, d in enumerate(first9))
    check = (11 - total % 11) % 11
    return "X" if check == 10 else str(check)
