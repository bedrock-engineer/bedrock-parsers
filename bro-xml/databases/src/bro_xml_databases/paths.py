"""Where the databases package reads and writes. It reads what schemagen wrote: the
object schemas and the relational schemas."""

from __future__ import annotations

import json
from pathlib import Path

from bro_xml_schemagen.paths import OBJECT_SCHEMA_SUFFIX, SCHEMAS

DATABASES = Path(__file__).resolve().parents[2]
POSTGRES_DDL = DATABASES / "output" / "postgres"
"""The Postgres DDL of each type, `cpt.sql`; each database has its own folder."""
SQLITE_DDL = DATABASES / "output" / "sqlite"


def object_schema(name: str) -> dict:
    return json.loads(
        (SCHEMAS / f"{name}{OBJECT_SCHEMA_SUFFIX}").read_text(encoding="utf-8")
    )
