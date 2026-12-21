"""The relational schema of each BRO type with a `schemagen/input/<type>-table-decisions.json`:
the tables its object schema becomes, with our decisions (`generator.py`), written to
`schemagen/output/relational-schemas/`. The relational schema of `source_file` and
`source_file_warning`, which all types share, is written by hand in `schemagen/input/`.
A loader reads the written file with `read`, and never needs the generator."""

from __future__ import annotations

import json

from ..paths import (
    INPUT,
    RELATIONAL_SCHEMA_SUFFIX,
    RELATIONAL_SCHEMAS,
    TABLE_DECISIONS_SUFFIX,
)
from .model import RelationalSchema, to_text


def types() -> list[str]:
    """The BRO types we have table decisions for."""
    return sorted(
        p.name.removesuffix(TABLE_DECISIONS_SUFFIX)
        for p in INPUT.glob(f"*{TABLE_DECISIONS_SUFFIX}")
    )


SOURCE_FILE = "source-file"
"""The relational schema of the files themselves, written by hand."""


def names() -> list[str]:
    """Every relational schema: that of the files, then one per BRO type."""
    return [SOURCE_FILE, *types()]


def read(name: str) -> RelationalSchema:
    """A relational schema, as written."""
    path = RELATIONAL_SCHEMAS / f"{name}{RELATIONAL_SCHEMA_SUFFIX}"
    return RelationalSchema.from_json(json.loads(path.read_text(encoding="utf-8")))


def write(name: str) -> str:
    """Generate and write a relational schema; what it holds. That of the files is
    copied from `schemagen/input/`."""
    from .generator import build

    if name == SOURCE_FILE:
        path = INPUT / f"{name}{RELATIONAL_SCHEMA_SUFFIX}"
        relational_schema = RelationalSchema.from_json(
            json.loads(path.read_text(encoding="utf-8"))
        )
    else:
        relational_schema = build(name)
    RELATIONAL_SCHEMAS.mkdir(parents=True, exist_ok=True)
    (RELATIONAL_SCHEMAS / f"{name}{RELATIONAL_SCHEMA_SUFFIX}").write_text(
        to_text(relational_schema.to_json()), encoding="utf-8", newline="\n"
    )
    columns = sum(len(t.columns) for t in relational_schema.tables)
    return f"{name}: {len(relational_schema.tables)} tables, {columns} columns"
