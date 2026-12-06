from datetime import date

import pytest

from library_manager.errors import ValidationError
from library_manager.validation import clean_text, normalize_isbn, parse_date, parse_id, parse_int, require_text


def test_clean_text_strips_and_turns_empty_into_none():
    assert clean_text("  Emma ") == "Emma"
    assert clean_text("   ") is None
    assert clean_text(None) is None


def test_require_text_checks_presence_and_length():
    assert require_text(" Jo ", "Name", min_length=2) == "Jo"
    with pytest.raises(ValidationError, match="Name is required"):
        require_text("  ", "Name")
    with pytest.raises(ValidationError, match="at least 2"):
        require_text("J", "Name", min_length=2)


def test_parse_int():
    assert parse_int(" 3 ", "Copies") == 3
    assert parse_int(4, "Copies") == 4
    assert parse_int("", "Year", required=False) is None
    with pytest.raises(ValidationError, match="whole number"):
        parse_int("three", "Copies")
    with pytest.raises(ValidationError, match="required"):
        parse_int("", "Copies")
    with pytest.raises(ValidationError, match="at least 0"):
        parse_int("-1", "Copies", minimum=0)
    with pytest.raises(ValidationError):
        parse_int(True, "Copies")


def test_parse_id_rejects_zero_and_text():
    assert parse_id("7") == 7
    for bad in ("0", "-2", "x", ""):
        with pytest.raises(ValidationError):
            parse_id(bad)


def test_parse_date():
    assert parse_date("2024-02-29", "Date") == date(2024, 2, 29)
    assert parse_date(date(2024, 1, 1), "Date") == date(2024, 1, 1)
    assert parse_date("", "Date", required=False) is None
    with pytest.raises(ValidationError, match="YYYY-MM-DD"):
        parse_date("2023-02-29", "Date")
    with pytest.raises(ValidationError, match="YYYY-MM-DD"):
        parse_date("01.03.2024", "Date")
    with pytest.raises(ValidationError, match="required"):
        parse_date(None, "Date")


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("978-0-306-40615-7", "9780306406157"),  # common worked example of an ISBN-13
        ("0-306-40615-2", "0306406152"),  # the same number as ISBN-10
        ("0-8044-2957-x", "080442957X"),  # ISBN-10 whose check digit is X
        ("9780141439518", "9780141439518"),
        ("", None),
        (None, None),
    ],
)
def test_normalize_isbn_accepts_valid_numbers(raw, expected):
    assert normalize_isbn(raw) == expected


@pytest.mark.parametrize("raw", ["978-0-306-40615-8", "0-306-40615-3", "12345", "97803064061X7", "abcdefghij"])
def test_normalize_isbn_rejects_invalid_numbers(raw):
    with pytest.raises(ValidationError):
        normalize_isbn(raw)
