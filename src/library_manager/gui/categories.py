"""Categories window."""

from library_manager.gui.widgets import Field, TableWindow, one_line
from library_manager.services import categories

FIELDS = (
    Field("name", "Name", required=True),
    Field("description", "Description", kind="multiline"),
)


class CategoriesWindow(TableWindow):
    title_text = "Categories"
    search_label = "Name"
    columns = (("ID", 50), ("Name", 200), ("Books", 60), ("Description", 600))

    def actions(self):
        return [("Add category", self.add), ("Edit", self.edit), ("Delete", self.delete)]

    def fetch(self, text, _filter):
        return categories.search_categories(self.session, text)

    def row(self, category):
        return (category.id, category.name, len(category.books), one_line(category.description, 120))

    def status_text(self, records):
        return f"{len(records)} of {categories.count_categories(self.session)} categories."

    def on_double_click(self):
        self.run(self.edit)

    def add(self):
        values = self.ask("Add category", FIELDS)
        if values is not None:
            category = categories.add_category(self.session, **values)
            self.refresh()
            self.select(category.id)

    def edit(self):
        category = categories.get_category(self.session, self.selected_id())
        values = self.ask(
            f"Edit category {category.id}", FIELDS, {"name": category.name, "description": category.description}
        )
        if values is not None:
            categories.update_category(self.session, category.id, **values)
            self.refresh()

    def delete(self):
        category = categories.get_category(self.session, self.selected_id())
        message = f"Delete category '{category.name}'?"
        if category.books:
            message += f"\n\nIts {len(category.books)} book(s) stay in the catalogue without a category."
        if self.confirm(message):
            categories.delete_category(self.session, category.id)
            self.refresh()
