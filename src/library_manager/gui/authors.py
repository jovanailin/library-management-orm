"""Authors window."""

from library_manager.gui.widgets import Field, TableWindow, one_line
from library_manager.services import authors

FIELDS = (
    Field("name", "Name", required=True),
    Field("nationality", "Nationality"),
    Field("bio", "Biography", kind="multiline"),
)


class AuthorsWindow(TableWindow):
    title_text = "Authors"
    search_label = "Name"
    columns = (("ID", 50), ("Name", 200), ("Nationality", 110), ("Books", 60), ("Biography", 520))

    def actions(self):
        return [
            ("Add author", self.add),
            ("Edit", self.edit),
            ("Delete", self.delete),
            ("Show books", self.show_books),
        ]

    def fetch(self, text, _filter):
        return authors.search_authors(self.session, text)

    def row(self, author):
        return (author.id, author.name, author.nationality, len(author.books), one_line(author.bio))

    def status_text(self, records):
        return f"{len(records)} of {authors.count_authors(self.session)} authors."

    def on_double_click(self):
        self.run(self.edit)

    def add(self):
        values = self.ask("Add author", FIELDS)
        if values is not None:
            author = authors.add_author(self.session, **values)
            self.refresh()
            self.select(author.id)

    def edit(self):
        author = authors.get_author(self.session, self.selected_id())
        initial = {"name": author.name, "nationality": author.nationality, "bio": author.bio}
        values = self.ask(f"Edit author {author.id}", FIELDS, initial)
        if values is not None:
            authors.update_author(self.session, author.id, **values)
            self.refresh()

    def delete(self):
        author = authors.get_author(self.session, self.selected_id())
        if self.confirm(f"Delete author '{author.name}'?"):
            authors.delete_author(self.session, author.id)
            self.refresh()

    def show_books(self):
        author = authors.get_author(self.session, self.selected_id())
        lines = [f"- {book.title} ({book.published_year or 'year unknown'})" for book in author.books]
        self.show_info(f"{author.name}: {len(lines)} book(s) in the catalogue.\n\n" + "\n".join(lines))
