"""Reservations window."""

from datetime import date

from library_manager.gui.choices import book_choices, member_choices
from library_manager.gui.widgets import Field, TableWindow
from library_manager.models import ReservationStatus
from library_manager.services import reservations


class ReservationsWindow(TableWindow):
    title_text = "Reservations"
    search_label = "Book or member"
    filters = (("All", None),) + tuple((status.value.capitalize(), status) for status in ReservationStatus)
    columns = (("ID", 45), ("Book", 300), ("Member", 200), ("Reserved on", 100), ("Status", 90))

    def actions(self):
        return [
            ("Reserve a book", self.reserve),
            ("Mark fulfilled", self.mark_fulfilled),
            ("Cancel reservation", self.cancel),
        ]

    def fetch(self, text, status):
        return reservations.list_reservations(self.session, status, text)

    def row(self, reservation):
        return (
            reservation.id,
            reservation.book.title,
            reservation.member.name,
            reservation.reserved_on.isoformat(),
            reservation.status.value,
        )

    def status_text(self, records):
        pending = reservations.count_reservations(self.session, ReservationStatus.PENDING)
        return f"{len(records)} shown. {pending} pending."

    def reserve(self):
        fields = (
            Field("book_id", "Book", kind="choice", required=True, choices=book_choices(self.session, show_free=True)),
            Field("member_id", "Member", kind="choice", required=True, choices=member_choices(self.session)),
            Field("reserved_on", "Reserved on", hint="YYYY-MM-DD, today or later"),
        )
        values = self.ask("Reserve a book", fields, {"reserved_on": date.today().isoformat()})
        if values is not None:
            reservation = reservations.reserve_book(self.session, **values)
            self.refresh()
            self.select(reservation.id)

    def mark_fulfilled(self):
        reservations.set_reservation_status(self.session, self.selected_id(), ReservationStatus.FULFILLED)
        self.refresh()

    def cancel(self):
        reservation = reservations.get_reservation(self.session, self.selected_id())
        if self.confirm(f"Cancel the reservation of '{reservation.book.title}' for {reservation.member.name}?"):
            reservations.cancel_reservation(self.session, reservation.id)
            self.refresh()
