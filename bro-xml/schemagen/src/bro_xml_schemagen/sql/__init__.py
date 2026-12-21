"""The SQL that creates the tables of each relational schema (`generator.py`), written to
`schemagen/output/sql/`."""

from __future__ import annotations

from ..paths import SQL
from ..relational_schemas import read
from ..relational_schemas.shared_tables import BRO
from .generator import sql_files


def generate(name: str) -> dict[str, str]:
    """The SQL files of a relational schema, by their path in `SQL`."""
    return sql_files(read(name), {table.name for table in read(BRO).tables})


def write(name: str) -> str:
    """Generate and write the SQL files of a relational schema."""
    files = generate(name)
    for path, text in files.items():
        (SQL / path).parent.mkdir(parents=True, exist_ok=True)
        (SQL / path).write_text(text, encoding="utf-8", newline="\n")
    return f"{name}: {', '.join(files)}"
