"""The relational schema of each BRO type: the tables its object schema becomes
(`generator.py`), with our decisions if there is a
`schemagen/input/<bro type>-table-decisions.json`, written to
`schemagen/output/relational-schemas/`. The relational schema of `source_file`, which all
types share, is written by hand in `schemagen/input/`. A loader reads the written file with `read`,
and never needs the generator."""

from __future__ import annotations

import json

from ..paths import (
    INPUT,
    RELATIONAL_SCHEMA_SUFFIX,
    RELATIONAL_SCHEMAS,
)
from .model import RelationalSchema, to_text
from .shared_tables import BRO, build, schema_of_shared_tables, types


def handwritten() -> list[str]:
    """The relational schemas that do not come from an object schema."""
    return sorted(
        p.name.removesuffix(RELATIONAL_SCHEMA_SUFFIX)
        for p in INPUT.glob(f"*{RELATIONAL_SCHEMA_SUFFIX}")
    )


def names() -> list[str]:
    """Every relational schema."""
    return [*handwritten(), BRO, *types()]


def generate(name: str) -> RelationalSchema:
    """The relational schema of a BRO type from its object schema, or a handwritten one."""
    if name == BRO:
        return schema_of_shared_tables()
    if name in handwritten():
        path = INPUT / f"{name}{RELATIONAL_SCHEMA_SUFFIX}"
        return RelationalSchema.from_json(json.loads(path.read_text(encoding="utf-8")))
    return build(name)


def read(name: str) -> RelationalSchema:
    """A relational schema, as written."""
    path = RELATIONAL_SCHEMAS / f"{name}{RELATIONAL_SCHEMA_SUFFIX}"
    return RelationalSchema.from_json(json.loads(path.read_text(encoding="utf-8")))


def write(name: str) -> str:
    """Generate and write a relational schema; what it holds."""
    relational_schema = generate(name)
    RELATIONAL_SCHEMAS.mkdir(parents=True, exist_ok=True)
    (RELATIONAL_SCHEMAS / f"{name}{RELATIONAL_SCHEMA_SUFFIX}").write_text(
        to_text(relational_schema.to_json()), encoding="utf-8", newline="\n"
    )
    columns = sum(len(t.columns) for t in relational_schema.tables)
    return f"{name}: {len(relational_schema.tables)} tables, {columns} columns"
