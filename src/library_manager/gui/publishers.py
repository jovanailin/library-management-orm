"""Publishers window."""

from library_manager.gui.widgets import Field, TableWindow, one_line
from library_manager.services import publishers

FIELDS = (
    Field("name", "Name", required=True),
    Field("address", "Address"),
    Field("contact_info", "Contact"),
)


class PublishersWindow(TableWindow):
    title_text = "Publishers"
    search_label = "Name"
    columns = (("ID", 50), ("Name", 240), ("Address", 240), ("Contact", 240), ("Books", 60))

    def actions(self):
        return [("Add publisher", self.add), ("Edit", self.edit), ("Delete", self.delete)]

    def fetch(self, text, _filter):
        return publishers.search_publishers(self.session, text)

    def row(self, publisher):
        return (
            publisher.id,
            publisher.name,
            one_line(publisher.address),
            publisher.contact_info,
            len(publisher.books),
        )

    def status_text(self, records):
        return f"{len(records)} of {publishers.count_publishers(self.session)} publishers."

    def on_double_click(self):
        self.run(self.edit)

    def add(self):
        values = self.ask("Add publisher", FIELDS)
        if values is not None:
            publisher = publishers.add_publisher(self.session, **values)
            self.refresh()
            self.select(publisher.id)

    def edit(self):
        publisher = publishers.get_publisher(self.session, self.selected_id())
        initial = {"name": publisher.name, "address": publisher.address, "contact_info": publisher.contact_info}
        values = self.ask(f"Edit publisher {publisher.id}", FIELDS, initial)
        if values is not None:
            publishers.update_publisher(self.session, publisher.id, **values)
            self.refresh()

    def delete(self):
        publisher = publishers.get_publisher(self.session, self.selected_id())
        if self.confirm(f"Delete publisher '{publisher.name}'?"):
            publishers.delete_publisher(self.session, publisher.id)
            self.refresh()
