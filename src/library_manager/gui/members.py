"""Members window."""

from datetime import date

from library_manager.gui.widgets import Field, TableWindow, one_line
from library_manager.services import loans, members

FIELDS = (
    Field("name", "Name", required=True),
    Field("membership_date", "Member since", required=True, hint="YYYY-MM-DD"),
    Field("membership_type", "Membership type", required=True, hint="for example Student, Standard, Senior"),
    Field("address", "Address"),
    Field("contact_info", "Contact"),
)


class MembersWindow(TableWindow):
    title_text = "Members"
    search_label = "Name"
    columns = (
        ("ID", 45),
        ("Name", 180),
        ("Type", 90),
        ("Member since", 100),
        ("Address", 180),
        ("Contact", 220),
        ("On loan", 70),
    )

    def actions(self):
        return [
            ("Add member", self.add),
            ("Edit", self.edit),
            ("Delete", self.delete),
            ("Show loans", self.show_loans),
        ]

    def fetch(self, text, _filter):
        self._on_loan = members.active_loan_counts(self.session)
        return members.search_members(self.session, text)

    def row(self, member):
        return (
            member.id,
            member.name,
            member.membership_type,
            member.membership_date.isoformat(),
            one_line(member.address),
            member.contact_info,
            self._on_loan.get(member.id, 0),
        )

    def status_text(self, records):
        return f"{len(records)} of {members.count_members(self.session)} members."

    def on_double_click(self):
        self.run(self.edit)

    def add(self):
        values = self.ask("Add member", FIELDS, {"membership_date": date.today().isoformat()})
        if values is not None:
            member = members.add_member(self.session, **values)
            self.refresh()
            self.select(member.id)

    def edit(self):
        member = members.get_member(self.session, self.selected_id())
        initial = {
            "name": member.name,
            "membership_date": member.membership_date.isoformat(),
            "membership_type": member.membership_type,
            "address": member.address,
            "contact_info": member.contact_info,
        }
        values = self.ask(f"Edit member {member.id}", FIELDS, initial)
        if values is not None:
            members.update_member(self.session, member.id, **values)
            self.refresh()

    def delete(self):
        member = members.get_member(self.session, self.selected_id())
        if self.confirm(f"Delete member '{member.name}' and their loan history?"):
            members.delete_member(self.session, member.id)
            self.refresh()

    def show_loans(self):
        member = members.get_member(self.session, self.selected_id())
        today = date.today()
        history = loans.loans_for_member(self.session, member.id)
        lines = [
            f"- {loan.book.title}: borrowed {loan.borrowed_on}, due {loan.due_on}, {loan.status(today)}"
            for loan in history
        ]
        self.show_info(f"{member.name}: {len(lines)} loan(s).\n\n" + "\n".join(lines))
