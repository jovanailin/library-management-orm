"""Books window: the catalogue."""

from library_manager.gui.choices import author_choices, category_choices, publisher_choices
from library_manager.gui.widgets import Field, TableWindow
from library_manager.services import books, loans


class BooksWindow(TableWindow):
    title_text = "Books"
    search_label = "Title, author or ISBN"
    columns = (
        ("ID", 45),
        ("Title", 230),
        ("Author", 150),
        ("Publisher", 150),
        ("Category", 110),
        ("Year", 50),
        ("ISBN", 110),
        ("Shelf", 60),
        ("Copies", 55),
        ("Available", 65),
    )

    def fields(self) -> tuple[Field, ...]:
        return (
            Field("title", "Title", required=True),
            Field("author_id", "Author", kind="choice", required=True, choices=author_choices(self.session)),
            Field("publisher_id", "Publisher", kind="choice", required=True, choices=publisher_choices(self.session)),
            Field("category_id", "Category", kind="choice", choices=category_choices(self.session)),
            Field("isbn", "ISBN", hint="10 or 13 digits, hyphens allowed"),
            Field("published_year", "Publication year"),
            Field("shelf_location", "Shelf location"),
            Field("total_copies", "Copies owned", required=True),
        )

    def actions(self):
        return [("Add book", self.add), ("Edit", self.edit), ("Delete", self.delete)]

    def fetch(self, text, _filter):
        return books.search_books(self.session, text)

    def row(self, book):
        return (
            book.id,
            book.title,
            book.author.name,
            book.publisher.name,
            book.category.name if book.category else "",
            book.published_year,
            book.isbn,
            book.shelf_location,
            book.total_copies,
            book.available_copies,
        )

    def status_text(self, records):
        titles = books.count_books(self.session)
        copies = books.count_copies(self.session)
        on_loan = loans.count_loans(self.session, "active")
        return f"{len(records)} of {titles} titles shown. The library owns {copies} copies; {on_loan} are on loan."

    def on_double_click(self):
        self.run(self.edit)

    def add(self):
        values = self.ask("Add book", self.fields(), {"total_copies": 1})
        if values is not None:
            book = books.add_book(
                self.session, values.pop("title"), values.pop("author_id"), values.pop("publisher_id"), **values
            )
            self.refresh()
            self.select(book.id)

    def edit(self):
        book = books.get_book(self.session, self.selected_id())
        initial = {
            "title": book.title,
            "author_id": book.author_id,
            "publisher_id": book.publisher_id,
            "category_id": book.category_id,
            "isbn": book.isbn,
            "published_year": book.published_year,
            "shelf_location": book.shelf_location,
            "total_copies": book.total_copies,
        }
        values = self.ask(f"Edit book {book.id}", self.fields(), initial)
        if values is not None:
            books.update_book(self.session, book.id, **values)
            self.refresh()

    def delete(self):
        book = books.get_book(self.session, self.selected_id())
        message = f"Delete '{book.title}'?"
        if book.loans or book.reservations:
            message += "\n\nIts loan and reservation history is deleted with it."
        if self.confirm(message):
            books.delete_book(self.session, book.id)
            self.refresh()
