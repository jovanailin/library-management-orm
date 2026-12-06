"""Command line entry point: ``python -m library_manager`` or ``library-manager``.

library-manager                       open the application window
library-manager init --sample-data    create the tables and load the sample data
library-manager summary               print what is in the database
library-manager --database URL ...    use another database than the default
"""

import argparse
import sys
from pathlib import Path

from library_manager.database import (
    DATABASE_URL_ENV,
    DEFAULT_DATABASE_URL,
    create_schema,
    make_engine,
    make_session_factory,
)
from library_manager.errors import LibraryError
from library_manager.sample_data import DATA_DIR, load_sample_data
from library_manager.services.reports import library_summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="library-manager", description="Library management application.")
    parser.add_argument(
        "--database",
        metavar="URL",
        help=f"SQLAlchemy database URL (default: ${DATABASE_URL_ENV}, else {DEFAULT_DATABASE_URL})",
    )
    commands = parser.add_subparsers(dest="command")
    init = commands.add_parser("init", help="create the tables, optionally with the sample data")
    init.add_argument("--sample-data", action="store_true", help="load the sample catalogue and members")
    init.add_argument(
        "--data-dir", type=Path, default=DATA_DIR, help=f"folder with the CSV files (default: {DATA_DIR})"
    )
    commands.add_parser("summary", help="print the number of books, members, loans and reservations")
    commands.add_parser("gui", help="open the application window (the default)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    engine = make_engine(args.database)
    try:
        return _run_command(args, engine)
    finally:
        engine.dispose()


def _run_command(args: argparse.Namespace, engine) -> int:
    create_schema(engine)
    session_factory = make_session_factory(engine)
    where = engine.url.render_as_string(hide_password=True)

    try:
        if args.command == "init":
            print(f"Tables are ready in {where}.")
            if args.sample_data:
                with session_factory() as session:
                    counts = load_sample_data(session, args.data_dir)
                print("Loaded " + ", ".join(f"{n} {table}" for table, n in counts.items()) + ".")
            return 0
        if args.command == "summary":
            with session_factory() as session:
                summary = library_summary(session)
            print(f"Database: {where}")
            for field, value in vars(summary).items():
                print(f"  {field.replace('_', ' ')}: {value}")
            return 0
    except LibraryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    from library_manager.gui.app import run  # Tkinter is imported only when the window is needed

    run(session_factory, title_suffix=where)
    return 0


if __name__ == "__main__":
    sys.exit(main())
