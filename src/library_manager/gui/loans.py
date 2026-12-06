"""Loans window: lending books and taking them back."""

from datetime import date

from library_manager.gui.choices import book_choices, member_choices
from library_manager.gui.widgets import Field, TableWindow
from library_manager.services import loans


class LoansWindow(TableWindow):
    title_text = "Loans"
    search_label = "Book or member"
    filters = (("All", None), ("Active", "active"), ("Overdue", "overdue"), ("Returned", "returned"))
    columns = (
        ("ID", 45),
        ("Book", 250),
        ("Member", 180),
        ("Borrowed", 95),
        ("Due", 95),
        ("Returned", 95),
        ("Status", 80),
    )

    def actions(self):
        return [("Lend a book", self.lend), ("Return selected", self.take_back)]

    def fetch(self, text, status):
        return loans.list_loans(self.session, status, text)

    def row(self, loan):
        return (
            loan.id,
            loan.book.title,
            loan.member.name,
            loan.borrowed_on.isoformat(),
            loan.due_on.isoformat(),
            loan.returned_on.isoformat() if loan.returned_on else "",
            loan.status(date.today()),
        )

    def status_text(self, records):
        active = loans.count_loans(self.session, "active")
        overdue = loans.count_loans(self.session, "overdue")
        return f"{len(records)} shown. {active} book(s) on loan, {overdue} overdue."

    def on_double_click(self):
        self.run(self.take_back)

    def lend(self):
        fields = (
            Field("book_id", "Book", kind="choice", required=True, choices=book_choices(self.session, show_free=True)),
            Field("member_id", "Member", kind="choice", required=True, choices=member_choices(self.session)),
            Field("borrowed_on", "Borrowed on", hint="YYYY-MM-DD"),
            Field("due_on", "Due on", hint=f"empty: {loans.DEFAULT_LOAN_DAYS} days after borrowing"),
        )
        values = self.ask("Lend a book", fields, {"borrowed_on": date.today().isoformat()})
        if values is not None:
            loan = loans.borrow_book(self.session, **values)
            self.refresh()
            self.select(loan.id)
            self.status_var.set(f"'{loan.book.title}' lent to {loan.member.name}, due {loan.due_on.isoformat()}.")

    def take_back(self):
        loan = loans.get_loan(self.session, self.selected_id())
        fields = (Field("returned_on", "Returned on", required=True, hint="YYYY-MM-DD"),)
        values = self.ask(f"Return '{loan.book.title}'", fields, {"returned_on": date.today().isoformat()})
        if values is not None:
            loans.return_book(self.session, loan.id, values["returned_on"])
            self.refresh()
