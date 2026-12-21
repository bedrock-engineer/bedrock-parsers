"""The SQL that creates the tables of each relational schema, and the views that put BRO
types together (`generator.py`), written to `schemagen/output/sql/`."""

from __future__ import annotations

from ..paths import SQL
from ..relational_schemas import names as relational_schema_names
from ..relational_schemas import read, types
from ..relational_schemas.views import views
from .generator import table_files, view_files

VIEWS = "views"


def names() -> list[str]:
    """Every relational schema, and the views."""
    return [*relational_schema_names(), VIEWS]


def generate(name: str) -> dict[str, str]:
    """The SQL files of a relational schema, or of the views, by their path in `SQL`."""
    if name == VIEWS:
        return view_files(views([read(bro_type) for bro_type in types()]))
    return table_files(read(name))


def write(name: str) -> str:
    """Generate and write the SQL files of a relational schema, or of the views."""
    files = generate(name)
    for path, text in files.items():
        (SQL / path).parent.mkdir(parents=True, exist_ok=True)
        (SQL / path).write_text(text, encoding="utf-8", newline="\n")
    return f"{name}: {', '.join(files)}"
