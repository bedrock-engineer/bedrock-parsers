"""The SQL that creates the tables of each relational schema, in one folder per flavor
(`generator.py`), written to `schemagen/output/sql/`."""

from __future__ import annotations

from ..paths import SQL
from ..relational_schemas import read
from .generator import FLAVORS, sql


def write(name: str) -> str:
    """Generate and write the SQL of a relational schema in every flavor."""
    relational_schema = read(name)
    for flavor in FLAVORS:
        path = SQL / flavor / f"{name}.sql"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(sql(relational_schema, flavor), encoding="utf-8", newline="\n")
    return f"{name}: SQL for {', '.join(FLAVORS)}"
