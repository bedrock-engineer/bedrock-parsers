"""The relational schema of each BRO type with a `schemagen/input/<type>-table-choices.json`:
the tables its object schema becomes, with our choices (`generator.py`), written to
`schemagen/output/relational-schemas/`. A loader reads the written file with `read`,
and never needs the generator."""

from __future__ import annotations

import json

from ..paths import (
    INPUT,
    RELATIONAL_SCHEMA_SUFFIX,
    RELATIONAL_SCHEMAS,
    TABLE_CHOICES_SUFFIX,
)
from .model import RelationalSchema


def types() -> list[str]:
    """The BRO types we have table choices for."""
    return sorted(
        p.name.removesuffix(TABLE_CHOICES_SUFFIX)
        for p in INPUT.glob(f"*{TABLE_CHOICES_SUFFIX}")
    )


def read(name: str) -> RelationalSchema:
    """The relational schema of a BRO type, as written."""
    path = RELATIONAL_SCHEMAS / f"{name}{RELATIONAL_SCHEMA_SUFFIX}"
    return RelationalSchema.from_json(json.loads(path.read_text(encoding="utf-8")))


def write(name: str) -> str:
    """Generate and write the relational schema of a BRO type; what it holds."""
    from .generator import build

    relational_schema = build(name)
    RELATIONAL_SCHEMAS.mkdir(parents=True, exist_ok=True)
    (RELATIONAL_SCHEMAS / f"{name}{RELATIONAL_SCHEMA_SUFFIX}").write_text(
        json.dumps(relational_schema.to_json(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    columns = sum(len(t.columns) for t in relational_schema.tables)
    return f"{name}: {len(relational_schema.tables)} tables, {columns} columns"
