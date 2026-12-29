"""The relational schema of each BRO registration type, from its object schema and our decisions,
such as `schemagen/input/cpt-table-decisions.json`."""

from __future__ import annotations

import json

from ..paths import INPUT, OBJECT_SCHEMA_SUFFIX, SCHEMAS, TABLE_DECISIONS_SUFFIX
from .generator import relational_schema_of
from .model import RelationalSchema


def types() -> list[str]:
    """The BRO registration types that have an object schema."""
    return sorted(
        p.name.removesuffix(OBJECT_SCHEMA_SUFFIX)
        for p in SCHEMAS.glob(f"*{OBJECT_SCHEMA_SUFFIX}")
    )


def object_schema(bro_registration_type: str) -> dict:
    path = SCHEMAS / f"{bro_registration_type}{OBJECT_SCHEMA_SUFFIX}"
    return json.loads(path.read_text(encoding="utf-8"))


def decisions(name: str) -> dict:
    """Our decisions for the tables of a BRO registration type, or for the views (`bro`)."""
    path = INPUT / f"{name}{TABLE_DECISIONS_SUFFIX}"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def view_decisions() -> dict[str, dict]:
    """Our decisions for each view, by its name."""
    return {k: v for k, v in decisions("bro").items() if not k.startswith("$")}


def build(bro_registration_type: str) -> RelationalSchema:
    """The relational schema of a BRO registration type."""
    return relational_schema_of(
        bro_registration_type,
        object_schema(bro_registration_type),
        decisions(bro_registration_type),
    )
