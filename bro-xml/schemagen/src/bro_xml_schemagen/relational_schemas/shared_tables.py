"""The tables that all BRO types share: `bro_registration_history` and `bro_location`.

They have fields of objects that most BRO types have at the top, such as
`deliveredLocation`. Which objects, and which fields get another name, is in
`schemagen/input/bro-table-choices.json`. The rest follows from the object schemas: the rules of
`generator.py` turn those objects of each BRO type into a table, and the columns of the
BRO types together are the shared table. A column is not nullable when no BRO type lets
it be.
"""

from __future__ import annotations

import json
from dataclasses import replace
from functools import cache

from ..paths import INPUT, OBJECT_SCHEMA_SUFFIX, SCHEMAS, TABLE_CHOICES_SUFFIX
from .generator import Shared, nullable, relational_schema_of
from .model import Choice, Column, RelationalSchema, Table

BRO = "bro"
"""The relational schema of the shared tables."""
BRO_TYPE = Column(
    "bro_type",
    "string",
    nullable=False,
    description="The BRO type of the object, such as cpt.",
)


def types() -> list[str]:
    """The BRO types that have an object schema."""
    return sorted(
        p.name.removesuffix(OBJECT_SCHEMA_SUFFIX)
        for p in SCHEMAS.glob(f"*{OBJECT_SCHEMA_SUFFIX}")
    )


def object_schema(bro_type: str) -> dict:
    path = SCHEMAS / f"{bro_type}{OBJECT_SCHEMA_SUFFIX}"
    return json.loads(path.read_text(encoding="utf-8"))


def choices(name: str) -> dict:
    """Our choices for the tables of a BRO type, or for the shared ones (`bro`)."""
    path = INPUT / f"{name}{TABLE_CHOICES_SUFFIX}"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def shared_choices() -> dict[str, dict]:
    """Our choices for each shared table, by its name."""
    return {k: v for k, v in choices(BRO).items() if not k.startswith("$")}


def has(schema: dict, path: str) -> bool:
    """An object schema has a field at `path`."""
    for name in path.split("/"):
        schema = schema.get("properties", {}).get(name)
        if schema is None:
            return False
    return True


def kept(bro_type: str) -> dict[str, str]:
    """The fields that stay in the main table of a BRO type, with the reason."""
    every = {
        path: reason
        for choice in shared_choices().values()
        for path, reason in choice.get("keep", {}).items()
    }
    own = choices(bro_type).get("keep", {})
    schema = object_schema(bro_type)
    if stale := [path for path in own if not has(schema, path)]:
        raise ValueError(f"{bro_type}: a choice matches no field: {stale}")
    return {p: reason for p, reason in (every | own).items() if has(schema, p)}


@cache
def tables_of(bro_type: str) -> dict[str, Table]:
    """The shared tables as this BRO type alone would have them."""
    schema, keep = object_schema(bro_type), kept(bro_type)
    tables = {}
    for name, choice in shared_choices().items():
        fields = schema["properties"]
        objects = [o for o in choice["objects"] if o in fields]
        if not objects:
            continue
        part = {**schema, "properties": {f: fields[f] for f in ["broId", *objects]}}
        part["description"] = choice["description"]
        (tables[name],) = relational_schema_of(
            name,
            part,
            {
                "omit": {p: r for p, r in keep.items() if has(part, p)},
                "inline": {o: "one table" for o in objects if nullable(fields[o])},
                "columns": {
                    p: column
                    for p, column in choice.get("columns", {}).items()
                    if has(part, p) and p not in keep
                },
            },
        ).tables
    return tables


@cache
def shared_tables() -> dict[str, Table]:
    """The shared tables, for all BRO types together."""
    return {
        name: together(
            [t[name] for t in map(tables_of, types()) if name in t],
            choice.get("descriptions", {}),
        )
        for name, choice in shared_choices().items()
    }


def together(tables: list[Table], descriptions: dict[str, str]) -> Table:
    """One table with the columns of all `tables`, in their order."""
    columns: dict[str, list[Column]] = {}
    for table in tables:
        for column in table.columns:
            columns.setdefault(column.name, []).append(column)
    if missing := set(descriptions) - set(columns):
        raise ValueError(f"{table.name} has no column {sorted(missing)}")
    order = []
    for table in tables:
        at = 0
        for column in table.columns:
            if column.name not in order:
                order.insert(at, column.name)
            at = order.index(column.name) + 1
    shared = []
    for name in order:
        first, *others = found = columns[name]
        if any((c.type, c.unit) != (first.type, first.unit) for c in others):
            raise ValueError(f"{table.name}.{name} differs between the BRO types")
        code_lists = {c.code_list for c in found}
        shared.append(
            replace(
                first,
                nullable=len(found) < len(tables) or any(c.nullable for c in found),
                code_list=first.code_list if len(code_lists) == 1 else "",
                object_path=None,
                description=descriptions.get(name, ""),
            )
        )
    shared.insert(order.index("bro_id") + 1, BRO_TYPE)
    alternatives: dict[tuple, list[Choice]] = {}
    for table in tables:
        for choice in table.choice:
            alternatives.setdefault(tuple(choice.columns), []).append(choice)
    points = {point.name: point for table in tables for point in table.points}
    if any(point != points[point.name] for table in tables for point in table.points):
        raise ValueError(f"{table.name}: a point differs between the BRO types")
    return replace(
        tables[0],
        columns=shared,
        choice=[
            Choice(
                list(names),
                nullable=len(found) < len(tables) or any(c.nullable for c in found),
            )
            for names, found in alternatives.items()
        ],
        points=list(points.values()),
    )


def schema_of_shared_tables() -> RelationalSchema:
    """The relational schema of the shared tables, of no BRO type in particular."""
    return RelationalSchema(BRO, list(shared_tables().values()))


def shared_with(bro_type: str) -> Shared:
    """What the shared tables take from a BRO type, and those tables with its own object
    paths, code lists and descriptions."""
    tables = []
    for name, own in tables_of(bro_type).items():
        fields = {column.name: column for column in own.columns}
        columns = []
        for column in shared_tables()[name].columns:
            if column.name == BRO_TYPE.name:
                column = replace(column, const=bro_type)
            elif column.name in fields:
                field = fields[column.name]
                column = replace(
                    column,
                    object_path=field.object_path,
                    code_list=field.code_list,
                    description=column.description or field.description,
                )
            columns.append(column)
        tables.append(replace(shared_tables()[name], columns=columns))
    objects = {
        o for name in tables_of(bro_type) for o in shared_choices()[name]["objects"]
    }
    return Shared(objects, set(kept(bro_type)), tables)


def build(bro_type: str) -> RelationalSchema:
    """The relational schema of a BRO type, from the object schemas and our choices."""
    own = {k: v for k, v in choices(bro_type).items() if k != "keep"}
    return relational_schema_of(
        bro_type, object_schema(bro_type), own, shared_with(bro_type)
    )
