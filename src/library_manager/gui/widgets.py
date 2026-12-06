"""Building blocks shared by all windows: a form dialog and a window with a table."""

import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from tkinter import messagebox, ttk

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from library_manager.errors import LibraryError, ValidationError


@dataclass(frozen=True)
class Field:
    """One input of a form.

    ``kind`` is ``"text"`` (one line), ``"multiline"`` or ``"choice"``. A choice field
    shows the labels of ``choices`` (pairs of value and label) and returns the value.
    """

    name: str
    label: str
    kind: str = "text"
    required: bool = False
    choices: Sequence[tuple[object, str]] = ()
    hint: str = ""


class FormDialog(tk.Toplevel):
    """Modal dialog with one input per field. ``result`` is a dict of values, or ``None`` if cancelled."""

    def __init__(self, master: tk.Misc, title: str, fields: Sequence[Field], initial: dict | None = None):
        super().__init__(master)
        self.title(title)
        self.transient(master)
        self.resizable(False, False)
        self.result: dict | None = None
        self._getters: dict[str, Callable[[], object]] = {}
        initial = initial or {}

        body = ttk.Frame(self, padding=14)
        body.pack(fill="both", expand=True)
        first_input = None
        for row, field in enumerate(fields):
            label = field.label + (" *" if field.required else "")
            ttk.Label(body, text=label).grid(row=row, column=0, sticky="nw", padx=(0, 10), pady=3)
            widget, getter = self._make_input(body, field, initial.get(field.name))
            widget.grid(row=row, column=1, sticky="ew", pady=3)
            if field.hint:
                ttk.Label(body, text=field.hint, foreground="gray40").grid(row=row, column=2, sticky="w", padx=(8, 0))
            self._getters[field.name] = getter
            first_input = first_input or widget

        footer = ttk.Frame(body)
        footer.grid(row=len(fields), column=0, columnspan=3, sticky="ew", pady=(12, 0))
        if any(field.required for field in fields):
            ttk.Label(footer, text="* required", foreground="gray40").pack(side="left")
        ttk.Button(footer, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(footer, text="OK", command=self._accept).pack(side="right", padx=(0, 6))
        self.bind("<Escape>", lambda _event: self.destroy())
        if first_input is not None:
            first_input.focus_set()

    def _make_input(self, parent: tk.Misc, field: Field, value) -> tuple[tk.Widget, Callable[[], object]]:
        if field.kind == "multiline":
            text = tk.Text(parent, width=42, height=5, wrap="word")
            text.insert("1.0", "" if value is None else str(value))
            return text, lambda: text.get("1.0", "end").strip()
        if field.kind == "choice":
            value_by_label = {label: key for key, label in field.choices}
            labels = [label for _, label in field.choices]
            if not field.required:
                labels.insert(0, "")
            current = next((label for key, label in field.choices if key == value), "")
            var = tk.StringVar(value=current)
            box = ttk.Combobox(parent, textvariable=var, values=labels, state="readonly", width=40)
            return box, lambda: value_by_label.get(var.get())
        var = tk.StringVar(value="" if value is None else str(value))
        entry = ttk.Entry(parent, textvariable=var, width=42)
        entry.bind("<Return>", lambda _event: self._accept())
        return entry, var.get

    def _accept(self) -> None:
        self.result = {name: get() for name, get in self._getters.items()}
        self.destroy()

    @classmethod
    def ask(cls, master: tk.Misc, title: str, fields: Sequence[Field], initial: dict | None = None) -> dict | None:
        dialog = cls(master, title, fields, initial)
        try:
            dialog.wait_visibility()
            dialog.grab_set()
        except tk.TclError:
            pass  # the dialog still works, it is just not modal
        master.wait_window(dialog)
        return dialog.result


class TableWindow(tk.Toplevel):
    """A window with a search box, an optional filter, a table, action buttons and a status line.

    Subclasses set ``title_text`` and ``columns`` and implement ``fetch`` and ``row``;
    ``actions`` lists the buttons. Any ``LibraryError`` raised by an action is shown
    in a message box.
    """

    title_text = ""
    search_label = "Search"
    columns: Sequence[tuple[str, int]] = ()  # (heading, width in pixels)
    filters: Sequence[tuple[str, object]] = ()  # (label, value) for the "Show" box; first is the default

    def __init__(self, master: tk.Misc, session: Session):
        super().__init__(master)
        self.session = session
        self.title(self.title_text)
        self.geometry("1000x560")
        self.minsize(760, 420)

        header = ttk.Frame(self, padding=(14, 12, 14, 0))
        header.pack(fill="x")
        ttk.Label(header, text=self.title_text, font=("Helvetica", 16, "bold")).pack(side="left")

        bar = ttk.Frame(self, padding=(14, 8))
        bar.pack(fill="x")
        ttk.Label(bar, text=f"{self.search_label}:").pack(side="left")
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(bar, textvariable=self.search_var, width=32)
        self.search_entry.pack(side="left", padx=(6, 16))
        self.filter_var = tk.StringVar(value=self.filters[0][0] if self.filters else "")
        if self.filters:
            ttk.Label(bar, text="Show:").pack(side="left")
            self.filter_box = ttk.Combobox(
                bar,
                textvariable=self.filter_var,
                values=[label for label, _ in self.filters],
                state="readonly",
                width=14,
            )
            self.filter_box.pack(side="left", padx=6)
            self.filter_box.bind("<<ComboboxSelected>>", lambda _event: self.refresh())

        table = ttk.Frame(self, padding=(14, 0))
        table.pack(fill="both", expand=True)
        headings = [heading for heading, _ in self.columns]
        self.tree = ttk.Treeview(table, columns=headings, show="headings", selectmode="browse")
        for heading, width in self.columns:
            self.tree.heading(heading, text=heading)
            self.tree.column(heading, width=width, minwidth=40, anchor="w")
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda _event: self.on_double_click())

        buttons = ttk.Frame(self, padding=(14, 10))
        buttons.pack(fill="x")
        for label, action in self.actions():
            ttk.Button(buttons, text=label, command=lambda action=action: self.run(action)).pack(
                side="left", padx=(0, 6)
            )
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right")

        self.status_var = tk.StringVar()
        ttk.Label(self, textvariable=self.status_var, padding=(14, 0, 14, 10), foreground="gray25").pack(fill="x")

        self.search_var.trace_add("write", lambda *_: self.refresh())
        # Other windows share the session and may have changed the data: reload on focus.
        self.bind("<FocusIn>", lambda event: self.refresh() if event.widget is self else None)
        self.refresh()

    # --- to be defined by subclasses -------------------------------------------------

    def actions(self) -> list[tuple[str, Callable[[], None]]]:
        return []

    def fetch(self, text: str, filter_value) -> list:
        raise NotImplementedError

    def row(self, record) -> tuple:
        raise NotImplementedError

    def status_text(self, records: list) -> str:
        return f"{len(records)} shown."

    def on_double_click(self) -> None:
        pass

    # --- shared behaviour ------------------------------------------------------------

    @property
    def filter_value(self):
        return dict(self.filters).get(self.filter_var.get())

    def refresh(self) -> None:
        """Reload the table from the database, keeping the selected row if it is still there."""
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        self.session.expire_all()
        try:
            records = self.fetch(self.search_var.get(), self.filter_value)
        except LibraryError as exc:
            self.status_var.set(str(exc))
            return
        for record in records:
            values = ["" if value is None else value for value in self.row(record)]
            self.tree.insert("", "end", iid=str(record.id), values=values)
        kept = [iid for iid in selected if self.tree.exists(iid)]
        if kept:
            self.tree.selection_set(kept)
        self.status_var.set(self.status_text(records))

    def selected_id(self) -> int:
        selection = self.tree.selection()
        if not selection:
            raise ValidationError("Select a row in the table first.")
        return int(selection[0])

    def select(self, record_id: int) -> None:
        iid = str(record_id)
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.see(iid)

    def run(self, action: Callable[[], None]) -> None:
        """Run a button action and report errors instead of letting them escape to Tk."""
        try:
            action()
        except LibraryError as exc:
            self.show_error(str(exc))
        except SQLAlchemyError as exc:
            self.session.rollback()
            self.show_error(f"The database refused the change:\n{exc}")

    def ask(self, title: str, fields: Sequence[Field], initial: dict | None = None) -> dict | None:
        return FormDialog.ask(self, title, fields, initial)

    def show_error(self, message: str) -> None:
        messagebox.showerror(self.title_text, message, parent=self)

    def show_info(self, message: str) -> None:
        messagebox.showinfo(self.title_text, message, parent=self)

    def confirm(self, message: str) -> bool:
        return messagebox.askyesno(self.title_text, message, parent=self)


def one_line(text: str | None, limit: int = 90) -> str:
    """Collapse whitespace so long text fits in one table cell."""
    if not text:
        return ""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"
