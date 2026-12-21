"""The relational schema of each BRO type, from its object schema and our decisions: its own
(`schemagen/input/cpt-table-decisions.json`) and those for the views that put BRO types
together (`bro-table-decisions.json`), which give some columns the same name in every
BRO type."""

from __future__ import annotations

import json

from ..paths import INPUT, OBJECT_SCHEMA_SUFFIX, SCHEMAS, TABLE_DECISIONS_SUFFIX
from .generator import relational_schema_of
from .model import RelationalSchema


def types() -> list[str]:
    """The BRO types that have an object schema."""
    return sorted(
        p.name.removesuffix(OBJECT_SCHEMA_SUFFIX)
        for p in SCHEMAS.glob(f"*{OBJECT_SCHEMA_SUFFIX}")
    )


def object_schema(bro_type: str) -> dict:
    path = SCHEMAS / f"{bro_type}{OBJECT_SCHEMA_SUFFIX}"
    return json.loads(path.read_text(encoding="utf-8"))


def decisions(name: str) -> dict:
    """Our decisions for the tables of a BRO type, or for the views (`bro`)."""
    path = INPUT / f"{name}{TABLE_DECISIONS_SUFFIX}"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def view_decisions() -> dict[str, dict]:
    """Our decisions for each view, by its name."""
    return {k: v for k, v in decisions("bro").items() if not k.startswith("$")}


def has(schema: dict, path: str) -> bool:
    """An object schema has a field at `path`."""
    for name in path.split("/"):
        schema = schema.get("properties", {}).get(name)
        if schema is None:
            return False
    return True


def not_in_view(bro_type: str) -> set[str]:
    """The fields that only this BRO type leaves out of the views."""
    paths = set(decisions(bro_type).get("notInView", {}))
    if stale := {p for p in paths if not has(object_schema(bro_type), p)}:
        raise ValueError(f"{bro_type}: a decision matches no field: {sorted(stale)}")
    return paths


def build(bro_type: str) -> RelationalSchema:
    """The relational schema of a BRO type."""
    schema, own = object_schema(bro_type), decisions(bro_type)
    columns = {
        path: name
        for view in view_decisions().values()
        for path, name in view.get("columns", {}).items()
        if has(schema, path) and path not in not_in_view(bro_type)
    }
    columns |= own.get("columns", {})
    return relational_schema_of(bro_type, schema, {**own, "columns": columns})
