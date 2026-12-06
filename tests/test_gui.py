"""Smoke tests of the Tkinter windows. Skipped where Tk cannot open a display."""

import tkinter as tk

import pytest

from library_manager.gui import widgets
from library_manager.gui.app import SECTIONS, MainWindow
from library_manager.services import authors, books, loans

from conftest import book_id, member_id


@pytest.fixture
def root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk is not available: {exc}")
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def dialogs(monkeypatch):
    """Replace the dialogs and message boxes with scripted answers."""
    answers: list[dict | None] = []
    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(
        widgets.FormDialog, "ask", classmethod(lambda cls, master, title, fields, initial=None: answers.pop(0))
    )
    monkeypatch.setattr(widgets.messagebox, "showerror", lambda title, message, **kw: shown.append(("error", message)))
    monkeypatch.setattr(widgets.messagebox, "showinfo", lambda title, message, **kw: shown.append(("info", message)))
    monkeypatch.setattr(widgets.messagebox, "askyesno", lambda title, message, **kw: True)
    return answers, shown


def test_form_dialog_returns_values_and_choice_ids(root):
    fields = (
        widgets.Field("name", "Name", required=True),
        widgets.Field("bio", "Biography", kind="multiline"),
        widgets.Field(
            "author_id", "Author", kind="choice", required=True, choices=[(3, "Leo Tolstoy"), (7, "Mark Twain")]
        ),
        widgets.Field("category_id", "Category", kind="choice", choices=[(1, "Classic fiction")]),
    )
    dialog = widgets.FormDialog(root, "Test", fields, {"name": "Emma", "author_id": 7, "bio": "Novel\n"})
    assert dialog._getters["author_id"]() == 7
    assert dialog._getters["category_id"]() is None  # optional choice left empty
    dialog._accept()
    assert dialog.result == {"name": "Emma", "bio": "Novel", "author_id": 7, "category_id": None}


def rows(window):
    return [window.tree.item(iid, "values") for iid in window.tree.get_children()]


def test_every_window_opens_and_lists_the_data(root, library):
    app = MainWindow(root, library)
    assert app.summary_var.get().startswith("12 titles, 22 copies, 5 members")
    expected = {
        "Books": 12,
        "Authors": 9,
        "Publishers": 3,
        "Categories": 4,
        "Members": 5,
        "Loans": 0,
        "Reservations": 0,
    }
    for _, entries in SECTIONS:
        for name, window_class in entries:
            window = app.open(name, window_class)
            assert len(rows(window)) == expected[name], name
            assert app.open(name, window_class) is window  # a second click reuses the window


def test_search_box_filters_the_table(root, library):
    app = MainWindow(root, library)
    window = app.open("Books", dict(SECTIONS[0][1])["Books"])
    window.search_var.set("austen")
    assert [r[1] for r in rows(window)] == ["Emma", "Pride and Prejudice"]
    window.search_var.set("")
    assert len(rows(window)) == 12


def test_add_edit_and_refused_delete_of_an_author(root, library, dialogs):
    answers, shown = dialogs
    app = MainWindow(root, library)
    window = app.open("Authors", dict(SECTIONS[0][1])["Authors"])

    answers.append({"name": "Desanka Maksimović", "nationality": "Serbian", "bio": ""})
    window.run(window.add)
    new = authors.search_authors(library, "Desanka")[0]
    assert window.tree.selection() == (str(new.id),)

    answers.append({"name": "Desanka Maksimović", "nationality": "Yugoslav", "bio": "Poet"})
    window.run(window.edit)
    assert authors.get_author(library, new.id).nationality == "Yugoslav"

    window.select(authors.search_authors(library, "Austen")[0].id)
    window.run(window.delete)
    assert shown[-1][0] == "error" and "2 book(s)" in shown[-1][1]

    window.tree.selection_set(())
    window.run(window.edit)
    assert shown[-1] == ("error", "Select a row in the table first.")


def test_lend_and_return_through_the_loans_window(root, library, dialogs):
    answers, shown = dialogs
    app = MainWindow(root, library)
    window = app.open("Loans", dict(SECTIONS[1][1])["Loans"])
    moby, ana = book_id(library, "Moby-Dick"), member_id(library, "Ana Marković")

    answers.append({"book_id": moby, "member_id": ana, "borrowed_on": "2025-02-01", "due_on": ""})
    window.run(window.lend)
    assert len(rows(window)) == 1
    assert books.available_copies(library, moby) == 0

    answers.append({"book_id": moby, "member_id": member_id(library, "Luka Petrović"), "borrowed_on": "", "due_on": ""})
    window.run(window.lend)
    assert "No copy" in shown[-1][1]

    window.select(loans.list_loans(library)[0].id)
    answers.append({"returned_on": "2025-02-10"})
    window.run(window.take_back)
    assert books.available_copies(library, moby) == 1
    assert rows(window)[0][-1] == "returned"
