"""The SQL that creates the tables of each relational schema (`generator.py`), and of the
tables that all BRO types share (`bro`), written to `schemagen/output/sql/`."""

from __future__ import annotations

from ..paths import SQL
from ..relational_schemas import names as relational_schema_names
from ..relational_schemas import read
from ..relational_schemas.shared_tables import BRO, schema_of_shared_tables
from .generator import sql_files


def names() -> list[str]:
    """Every relational schema, and `bro`."""
    return [BRO, *relational_schema_names()]


def generate(name: str) -> dict[str, str]:
    """The SQL files of a relational schema, or of `bro`, by their path in `SQL`."""
    shared = schema_of_shared_tables()
    schema = shared if name == BRO else read(name)
    return sql_files(schema, {table.name for table in shared.tables})


def write(name: str) -> str:
    """Generate and write the SQL files of a relational schema."""
    files = generate(name)
    for path, text in files.items():
        (SQL / path).parent.mkdir(parents=True, exist_ok=True)
        (SQL / path).write_text(text, encoding="utf-8", newline="\n")
    return f"{name}: {', '.join(files)}"
