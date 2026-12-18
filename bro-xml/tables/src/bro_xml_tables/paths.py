"""Where the tables package reads and writes."""

from __future__ import annotations

import json
from pathlib import Path

TABLES = Path(__file__).resolve().parents[2]
BRO_XML = TABLES.parent
SCHEMAS = BRO_XML / "schemagen" / "output" / "schemas"
CHOICES = TABLES / "input" / "choices"
RELATIONAL_SCHEMA_SCHEMA = TABLES / "relational-schema.schema.json"
RELATIONAL_SCHEMAS = TABLES / "output" / "relational_schemas"
DDL = TABLES / "output" / "ddl"


def object_schema(name: str) -> dict:
    return json.loads(
        (SCHEMAS / f"{name}-object.schema.json").read_text(encoding="utf-8")
    )


def types() -> list[str]:
    """The BRO types we have choices for."""
    return sorted(p.stem for p in CHOICES.glob("*.json"))
