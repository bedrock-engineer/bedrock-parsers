"""The schemas that come with this package: a copy of what schemagen generates
(`just schemas` makes it)."""

from __future__ import annotations

import json
from pathlib import Path

SCHEMAS = Path(__file__).parent / "schemas"
SOURCE_FILE = "source-file"
"""The relational schema of `source_file` and `source_file_warning`, the files
themselves."""


def types() -> list[str]:
    """The BRO types that this package can read, such as `cpt`."""
    suffix = "-object.schema.json"
    return sorted(
        path.name.removesuffix(suffix)
        for path in (SCHEMAS / "object-schemas").glob(f"*{suffix}")
    )


def object_schema(bro_type: str) -> dict:
    """The JSON Schema of the object that `Parser` returns."""
    return read_json("object-schemas", f"{check(bro_type)}-object.schema.json")


def relational_schema(name: str) -> dict:
    """The tables of a BRO type, such as `cpt`, or of the files themselves:
    `source-file`."""
    if name != SOURCE_FILE:
        check(name)
    return read_json("relational-schemas", f"{name}-relational-schema.json")


def check(bro_type: str) -> str:
    if bro_type not in types():
        raise ValueError(f"No BRO type {bro_type}, only {', '.join(types())}")
    return bro_type


def read_json(folder: str, name: str) -> dict:
    return json.loads((SCHEMAS / folder / name).read_text(encoding="utf-8"))
