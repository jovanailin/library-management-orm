"""Main window: a summary of the library and one button per window."""

import tkinter as tk
from tkinter import ttk

from sqlalchemy.orm import Session, sessionmaker

from library_manager.gui.authors import AuthorsWindow
from library_manager.gui.books import BooksWindow
from library_manager.gui.categories import CategoriesWindow
from library_manager.gui.loans import LoansWindow
from library_manager.gui.members import MembersWindow
from library_manager.gui.publishers import PublishersWindow
from library_manager.gui.reservations import ReservationsWindow
from library_manager.gui.widgets import TableWindow
from library_manager.services.reports import library_summary

SECTIONS = (
    (
        "Catalogue",
        (
            ("Books", BooksWindow),
            ("Authors", AuthorsWindow),
            ("Publishers", PublishersWindow),
            ("Categories", CategoriesWindow),
        ),
    ),
    ("Desk", (("Members", MembersWindow), ("Loans", LoansWindow), ("Reservations", ReservationsWindow))),
)


class MainWindow:
    def __init__(self, root: tk.Tk, session: Session, title_suffix: str = ""):
        self.root = root
        self.session = session
        self.windows: dict[str, TableWindow] = {}
        root.title("Library Manager" + (f" ({title_suffix})" if title_suffix else ""))
        root.minsize(440, 420)

        frame = ttk.Frame(root, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Library Manager", font=("Helvetica", 20, "bold")).pack()
        self.summary_var = tk.StringVar()
        ttk.Label(frame, textvariable=self.summary_var, justify="center", foreground="gray25").pack(pady=(6, 14))

        self.buttons: dict[str, ttk.Button] = {}
        for section, entries in SECTIONS:
            group = ttk.LabelFrame(frame, text=section, padding=10)
            group.pack(fill="x", pady=6)
            for name, window_class in entries:
                button = ttk.Button(group, text=name, command=lambda n=name, c=window_class: self.open(n, c))
                button.pack(fill="x", pady=2)
                self.buttons[name] = button
        ttk.Button(frame, text="Exit", command=root.destroy).pack(fill="x", pady=(14, 0))

        root.bind("<FocusIn>", lambda event: self.update_summary() if event.widget is root else None)
        self.update_summary()

    def open(self, name: str, window_class: type[TableWindow]) -> TableWindow:
        """Open a window, or bring it to the front if it is already open."""
        window = self.windows.get(name)
        if window is not None and window.winfo_exists():
            window.deiconify()
            window.lift()
            window.refresh()
            return window
        window = window_class(self.root, self.session)
        self.windows[name] = window
        return window

    def update_summary(self) -> None:
        self.session.expire_all()
        s = library_summary(self.session)
        self.summary_var.set(
            f"{s.titles} titles, {s.copies} copies, {s.members} members\n"
            f"{s.loans_active} on loan, {s.loans_overdue} overdue, {s.reservations_pending} pending reservations"
        )


def run(session_factory: sessionmaker[Session], title_suffix: str = "") -> None:
    """Open the main window and run the Tk event loop until it is closed."""
    root = tk.Tk()
    session = session_factory()
    try:
        MainWindow(root, session, title_suffix)
        root.mainloop()
    finally:
        session.close()
