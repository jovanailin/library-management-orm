# Library Manager

A desktop application for running a small library: the catalogue (books, authors, publishers, categories), the
members, and the loan desk (loans, returns, reservations). It is written in Python with
[SQLAlchemy](https://www.sqlalchemy.org/) as the ORM and Tkinter for the windows. Data is kept in SQLite by default
and in PostgreSQL when a connection URL is given.

It shows the ORM approach in Python: the application works with Python objects and their relationships, and
SQLAlchemy turns that into tables, SQL and transactions.

## How it works

- **Classes map to tables.** `Book`, `Author`, `Loan` and the rest are Python classes. SQLAlchemy creates the tables,
  loads rows as objects and follows relationships (`book.author`, `member.loans`).
- **The rules live in one layer.** Each library rule (a loan needs a free copy, an ISBN must have a valid check
  digit, an author with books cannot be deleted) is checked in `services/`. The windows, the tests and the notebook
  all go through it.
- **The database guards what it can.** Foreign keys, `CHECK` constraints and a unique ISBN are part of the schema.
  Every write runs in one transaction that is committed or rolled back as a whole.
- **Derived values are not stored.** Available copies (`column_property`) and loan status (`hybrid_property`) are
  computed from the loans, so they cannot drift out of step.
- **Reservations hold a copy.** While a reservation is pending, one free copy is kept for that member. Borrowing the
  book fulfils the reservation in the same transaction as the loan.

## Run it

Python 3.10 or newer, with Tkinter (on Linux usually the `python3-tk` package, with Homebrew `python-tk`).

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev,notebook]"

pytest                             # the test suite
library-manager init --sample-data # creates library.db here and fills it with the sample data
library-manager                    # opens the application
library-manager summary            # prints what is in the database
jupyter notebook notebooks/walkthrough.ipynb
```

PostgreSQL: `pip install -e ".[postgres]"`, then pass a SQLAlchemy URL with `--database` or the
`LIBRARY_DATABASE_URL` environment variable, for example
`postgresql+psycopg://USER:PASSWORD@localhost:5432/library`. To run the tests on PostgreSQL, set
`LIBRARY_TEST_DATABASE_URL` to an empty database created for this purpose (the tests drop and recreate the tables).

The walkthrough notebook ([`notebooks/walkthrough.ipynb`](notebooks/walkthrough.ipynb)) drives the service layer on
an in-memory database: relationship loading, refused requests, a month at the loan desk and a rolled-back transaction.

## Layout

```
src/library_manager/
  models.py           ORM classes, relationships and constraints
  database.py         engine, sessions, schema creation, transactions
  validation.py       parsing of typed input (text, ids, dates, ISBN)
  services/           one module per entity, plus reports
  gui/                Tkinter windows
  __main__.py         command line: init, summary and the application
tests/                pytest suite
data/                 sample data (CSV)
notebooks/            walkthrough.ipynb
pyproject.toml        dependencies and the library-manager command
```

The sample books are real editions checked against [Open Library](https://openlibrary.org/). Copies and shelf
locations are made up, and the members are fictional.

## Limitations

- No user accounts or permissions. Several desks can share one PostgreSQL database.
- The schema is created with `create_all`, so changing the models on an existing database needs a migration tool
  such as Alembic, or a new database.
- On SQLite, case-insensitive name checks fold ASCII letters only ("ANDRIĆ" and "andrić" count as different).
