"""Where the tables package reads and writes. It reads what schemagen wrote: the
object schemas and the relational schemas."""

from __future__ import annotations

import json
from pathlib import Path

from bro_xml_schemagen.paths import OBJECT_SCHEMA_SUFFIX, SCHEMAS

TABLES = Path(__file__).resolve().parents[2]
DDL = TABLES / "output" / "ddl"


def object_schema(name: str) -> dict:
    return json.loads(
        (SCHEMAS / f"{name}{OBJECT_SCHEMA_SUFFIX}").read_text(encoding="utf-8")
    )
