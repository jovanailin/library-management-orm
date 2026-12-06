# Library Manager

A desktop application for running a small library: the catalogue (books, authors, publishers, categories), the
members, and the loan desk (loans, returns, reservations). It is written in Python with
[SQLAlchemy](https://www.sqlalchemy.org/) as the ORM and Tkinter for the windows. Data is kept in SQLite by default
and in PostgreSQL when a connection URL is given.

The project was made for the course Seminar Paper A at the Faculty of Sciences, University of Novi Sad. Its purpose
is to show the ORM approach in Python: the application works with Python objects and their relationships, and
SQLAlchemy turns that into tables, SQL and transactions.

## The question behind the project

How do you build a database application in Python without writing SQL by hand, and still keep the data correct?
The answer here has three parts:

1. **The ORM maps classes to tables.** `Book`, `Author`, `Loan` and the rest are Python classes. SQLAlchemy creates
   the tables from them, loads rows as objects, follows relationships (`book.author`, `member.loans`), and writes
   the changes back when the session commits.
2. **The rules live in one layer.** Each rule of the library (a loan needs a free copy, an ISBN must be valid, an
   author with books cannot be deleted) is checked in the service layer. The windows only collect input and show
   results, so the same rules apply in the application, in the tests and in the notebook.
3. **The database guards what it can.** Foreign keys, `CHECK` constraints and a unique ISBN are part of the schema.
   Every write runs in one transaction that is committed completely or rolled back completely.

## Data model

```mermaid
erDiagram
    authors ||--o{ books : "wrote"
    publishers ||--o{ books : "published"
    categories |o--o{ books : "groups"
    books ||--o{ loans : "is lent in"
    members ||--o{ loans : "borrows in"
    books ||--o{ reservations : "is reserved in"
    members ||--o{ reservations : "makes"

    books {
        int id PK
        string title
        int author_id FK
        int publisher_id FK
        int category_id FK "optional"
        string isbn UK "optional, check digit verified"
        string shelf_location
        int total_copies "copies the library owns, >= 0"
        int published_year
    }
    loans {
        int id PK
        int book_id FK
        int member_id FK
        date borrowed_on
        date due_on "not before borrowed_on"
        date returned_on "empty while the loan is active"
    }
    reservations {
        int id PK
        int book_id FK
        int member_id FK
        date reserved_on
        string status "pending, fulfilled or cancelled"
    }
    members {
        int id PK
        string name
        date membership_date
        string membership_type
        string address
        string contact_info
    }
```

Authors have a name, nationality and biography. Publishers have a name, address and contact. Categories have a name
and description.

Two values are **derived, not stored**, so they cannot drift out of step with the loans:

- *Available copies* = copies owned minus active loans. `Book.copies_on_loan` is a `column_property`: a correlated
  subquery that the database evaluates in the same `SELECT` that loads the book.
- *Loan status* comes from the dates. A loan is active while `returned_on` is empty, and overdue when it is active
  and past `due_on`. `Loan.is_active` is a `hybrid_property`, so the same expression works on an object
  (`loan.is_active`) and in a query (`select(Loan).where(Loan.is_active)`).

## Rules of the library

All of these are checked in `library_manager/services/` and covered by tests:

- Author, publisher and category names are unique, compared as whole names and ignoring case. "Jane" can be added
  when "Jane Austen" exists. "JANE AUSTEN" cannot.
- The ISBN is optional. When it is given, it must have 10 or 13 digits with a correct check digit, and no other book
  may have it. Hyphens and spaces are removed before it is stored.
- The number of copies owned cannot be negative, and it cannot be set below the number of copies currently on loan.
- A loan needs an existing book, an existing member and a free copy. The due date defaults to 14 days after the
  borrow date and cannot be before it. A return date cannot be before the borrow date, and a loan can be closed
  only once.
- A book can have one pending reservation at a time, and a reservation cannot be dated in the past. While it is
  pending, one free copy is held for that member: other members can borrow only the copies beyond it. When the
  member borrows the book, the reservation is marked fulfilled in the same transaction as the loan.
- An author or publisher that still has books cannot be deleted. Deleting a category leaves its books in the
  catalogue without a category. A book or member cannot be deleted while a copy is on loan; when deleted, their
  loan and reservation history goes with them.
- Every write is one transaction. If any step fails, nothing is saved, and the session stays usable for the next
  request.

## Results

The walkthrough notebook ([`notebooks/walkthrough.ipynb`](notebooks/walkthrough.ipynb)) drives the service layer
directly on an in-memory database and shows each step with its output. The numbers below are printed there.

**Loading relationships.** Counting the books of the 9 sample authors through `author.books` sends 10 queries with
the default lazy loading (one for the authors, then one per author). With `selectinload(Author.books)` it sends 2.
The application's list functions use `selectinload` or `joinedload` for this reason.

**Refused requests.** The notebook makes eight invalid requests and shows the message for each one. These include
an ISBN with a wrong check digit, an ISBN already in the catalogue, an author that does not exist, a negative
number of copies, "JANE AUSTEN" when "Jane Austen" exists, deleting an author with books, a due date before the
borrow date, and a date typed as `15.02.2025`.

**A month at the desk.** The notebook replays 17 events from February 2025 and reports on 3 March 2025:

| | |
|---|---|
| Loans made | 10 |
| Returned | 3 |
| On loan on 3 March | 7 (of 22 copies, so 15 on the shelves) |
| Overdue | 2: *Frankenstein* (12 days) and *Emma* (3 days) |
| Requests refused | 2: *Moby-Dick* (its only copy was out), and *The Brothers Karamazov* for Elena (the returned copy was held for Marko's reservation) |
| Reservations | 1 fulfilled (Marko's loan closed it), 1 pending |

Most borrowed: *Pride and Prejudice* (3 loans), then *The Brothers Karamazov* (2). By category, 9 loans were classic
fiction and 1 gothic fiction.

**Atomicity.** Inside one transaction the notebook adds a valid author and then a book with -1 copies. The
database's `CHECK` constraint refuses the book, the author is rolled back with it, and both counts stay at 9 authors
and 12 books.

**Tests.** 72 tests, all passing: validation, the mapping and constraints, every service, the sample data, the
command line, and smoke tests that open every window and click through adding, lending and returning.

## How to run

Python 3.10 or newer, with Tkinter. The python.org installers include Tkinter. On Linux it is usually a separate
package (`python3-tk`), and with Homebrew it is `python-tk`.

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

`python -m library_manager` works the same as `library-manager`. Without `init --sample-data` the application
starts with an empty database.

### PostgreSQL

The database is chosen with a SQLAlchemy URL, either with `--database` or the `LIBRARY_DATABASE_URL` environment
variable. Credentials are not stored in the code.

```bash
pip install -e ".[postgres]"
export LIBRARY_DATABASE_URL="postgresql+psycopg://USER:PASSWORD@localhost:5432/library"
library-manager init --sample-data
library-manager
```

The tests run on in-memory SQLite. To run them against PostgreSQL instead, point
`LIBRARY_TEST_DATABASE_URL` to an empty database created for this purpose (the tests drop and recreate the tables):

```bash
LIBRARY_TEST_DATABASE_URL="postgresql+psycopg://USER:PASSWORD@localhost:5432/library_test" pytest
```

## The application

The main window shows a summary line (titles, copies, members, loans, overdue loans, pending reservations) and
opens seven windows: Books, Authors, Publishers, Categories, Members, Loans and Reservations. Each window has a
search box that filters as you type, a table, and buttons for its actions (add, edit, delete, lend, return, reserve,
cancel). Forms use drop-down lists for authors, publishers, categories, books and members, so ids are never typed
by hand. When a request breaks a rule, the message from the service layer is shown. The windows share one database
session and reload their table when they get focus, so a loan made in one window shows up in the others.

## Sample data

`library-manager init --sample-data` loads the CSV files in `data/` through the service layer, so the sample data
passes the same checks as typed data.

| File | Rows | Columns |
|---|---|---|
| `categories.csv` | 4 | name, description |
| `publishers.csv` | 3 | name, address, contact_info |
| `authors.csv` | 9 | name, nationality, bio |
| `books.csv` | 12 (22 copies) | title, author, publisher, category, isbn, published_year, shelf_location, total_copies |
| `members.csv` | 5 | name, membership_date, membership_type, address, contact_info |

The books are real editions of well-known titles. Their ISBNs, publishers and publication years were checked against
[Open Library](https://openlibrary.org/); the Penguin editions are listed under one publisher, Penguin Classics.
`published_year` is the year of that edition. The number of copies and the shelf locations are made up. The
members are fictional, and their e-mail addresses use the reserved domain `example.com`.

## How the code is organised

| Module | What is in it |
|---|---|
| `library_manager/models.py` | The seven ORM classes, their relationships and constraints, `copies_on_loan` and `is_active` |
| `library_manager/database.py` | Engine and session factory, the database URL, schema creation, SQLite foreign keys, `atomic` (commit or roll back) |
| `library_manager/validation.py` | Parsing of typed input: text, whole numbers, ids, `YYYY-MM-DD` dates, ISBN-10 and ISBN-13 with check digits |
| `library_manager/errors.py` | `ValidationError`, `NotFoundError`, `ConflictError`, all subclasses of `LibraryError` |
| `library_manager/services/` | One module per entity (`authors`, `publishers`, `categories`, `books`, `members`, `loans`, `reservations`) and `reports` (summary, overdue loans, loans per category, most borrowed books) |
| `library_manager/sample_data.py` | Loads `data/*.csv` through the services |
| `library_manager/gui/` | `app.py` (main window), `widgets.py` (form dialog and table window), one window per entity |
| `library_manager/__main__.py` | Command line: `init`, `summary`, and the application window |

```python
from library_manager import create_schema, load_sample_data, make_engine, make_session_factory
from library_manager.services import loans, reports

engine = make_engine("sqlite://")            # in-memory database
create_schema(engine)
session = make_session_factory(engine)()
load_sample_data(session)

loan = loans.borrow_book(session, book_id=1, member_id=1)   # due in 14 days
loan.book.available_copies                                  # copies left on the shelf
reports.library_summary(session)                            # counts for the main window
```

## Repository layout

```
src/library_manager/        the package (see the table above)
tests/                      pytest suite
data/                       sample data (CSV)
notebooks/walkthrough.ipynb step-by-step run of the ORM and service layer, with outputs
pyproject.toml              dependencies and the library-manager command
```

## Limitations

- It is a desktop application without user accounts or permissions. Several desks can share one PostgreSQL
  database: a loan locks the book's row until it is saved, so two desks cannot lend the same last copy.
- The schema is created with `create_all`, which adds missing tables but does not change existing ones. A change to
  the models on an existing database would need a migration tool such as Alembic, or a new database.
- Names are compared with the database's `lower()`. On SQLite this folds ASCII letters only, so "ANDRIĆ" and
  "andrić" count as different in duplicate checks and searches there. On PostgreSQL it follows the database's
  locale.
- Loan statuses in the windows use the computer's date. Fines and loan renewals are not part of the application.
