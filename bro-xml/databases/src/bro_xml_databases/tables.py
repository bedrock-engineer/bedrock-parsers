"""The tables of a relational schema as SQLAlchemy tables, the same for every database:
a database's DDL is these compiled in its dialect, with what only it has added
(Postgres: the schema per type, a PostGIS geometry of each point; a GeoPackage: a
geometry of each point and a layer of it per CRS).

Beside them, the tables a loader keeps: `source_file`, every loaded file itself, so
the tables can always be rebuilt from it, with `source_file_warning`, what the parser
could not read in it; and `relational_schema`, which relational schema the tables
follow.

Each table is keyed by `object_hash` and its indexes and refers to its parent
`on delete cascade`. The columns that hold one value's alternatives, and the
pointers of a shared table, are checked with sums of `case`, which every SQL
database has.
"""

from __future__ import annotations

import hashlib
import json

import bro_xml_parser
from bro_xml_schemagen.relational_schemas import model
from bro_xml_schemagen.relational_schemas.model import OBJECT_HASH, RelationalSchema
from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Double,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    Text,
    and_,
    case,
    func,
)
from sqlalchemy.types import TypeEngine

TYPES: dict[str, TypeEngine] = {
    "string": Text(),
    "bool": Boolean(),
    "float64": Double(),
    "int32": Integer(),
    "binary": LargeBinary(),
    "timestamp[us, tz=UTC]": DateTime(timezone=True),
}
"""The SQL type of each Arrow type of the relational schema."""

DEFAULTS = {"current_timestamp": func.now()}
"""The SQL of each default that a relational schema can give a column."""

NAMING = {"ix": "ix_%(table_name)s_%(column_0_N_name)s"}
"""Names for the indexes: a database shortens a name that is too long for it."""


def sql_type(column: model.Column) -> TypeEngine:
    """The type of a column. Text of a fixed length, such as `object_hash`, is
    CHAR, because some databases (MySQL, Oracle) cannot key on text of any length;
    but TEXT in SQLite, which has no text of a fixed length (and a GeoPackage
    allows no CHAR)."""
    if column.type == "string" and column.min_length == column.max_length is not None:
        return fixed_text(column.max_length)
    return TYPES[column.type]


def fixed_text(length: int) -> TypeEngine:
    return CHAR(length).with_variant(Text(), "sqlite")


def comment(column: model.Column) -> str | None:
    """The schema's description of the field, with its unit or code list."""
    unit = f"[{column.unit}]" if column.unit else ""
    code_list = f"[{column.code_list}]" if column.code_list else ""
    return " ".join(p for p in (unit, code_list, column.description) if p) or None


def count(conditions) -> object:
    """How many of `conditions` hold."""
    total = None
    for condition in conditions:
        term = case((condition, 1), else_=0)
        total = term if total is None else total + term
    return total


def metadata(
    relational_schema: RelationalSchema, schema: str | None = None
) -> MetaData:
    """The tables of `relational_schema`, in the database schema `schema` if any."""
    meta = MetaData(schema=schema, naming_convention=NAMING)
    add_tables(meta, relational_schema)
    return meta


def add_tables(meta: MetaData, relational_schema: RelationalSchema) -> None:
    for table in relational_schema.tables:
        columns = [
            Column(
                c.name,
                sql_type(c),
                nullable=c.nullable,
                server_default=DEFAULTS[c.default] if c.default else None,
                comment=comment(c),
            )
            for c in table.columns
        ]
        sql = Table(
            table.name,
            meta,
            *columns,
            PrimaryKeyConstraint(*table.primary_key),
            comment=table.description or None,
        )
        for foreign_key in table.foreign_keys:
            parent = meta.tables[_key(meta, foreign_key.references.table)]
            sql.append_constraint(
                ForeignKeyConstraint(
                    foreign_key.columns,
                    [parent.c[name] for name in foreign_key.references.columns],
                    ondelete="CASCADE",
                )
            )
            if foreign_key.columns != table.primary_key[: len(foreign_key.columns)]:
                Index(None, *(sql.c[name] for name in foreign_key.columns))
        for choice in table.choice:
            given = count(sql.c[name].is_not(None) for name in choice.columns)
            sql.append_constraint(
                CheckConstraint(given <= 1 if choice.nullable else given == 1)
            )
        if table.shared:
            # a row points to exactly one of its parents
            points_to = count(
                and_(
                    *(sql.c[name].is_not(None) for name in set_),
                    *(sql.c[name].is_(None) for name in unset),
                )
                for set_, unset in map(table.pointers, table.foreign_keys)
            )
            sql.append_constraint(CheckConstraint(points_to == 1))


def _key(meta: MetaData, name: str) -> str:
    return f"{meta.schema}.{name}" if meta.schema else name


def source_file_tables(meta: MetaData) -> tuple[Table, Table]:
    """`source_file` and `source_file_warning`, for every type: the relational schema
    `source-file`, with an index on what a loader looks a file up by."""
    files = RelationalSchema.from_json(bro_xml_parser.relational_schema("source-file"))
    add_tables(meta, files)
    source_file = meta.tables[_key(meta, "source_file")]
    Index("source_file_type", source_file.c.type)
    Index("source_file_object_hash", source_file.c[OBJECT_HASH])
    return source_file, meta.tables[_key(meta, "source_file_warning")]


def relational_schema_table(meta: MetaData) -> Table:
    return Table(
        "relational_schema",
        meta,
        Column("type", Text, nullable=False),
        Column("sha256", Text, nullable=False),
        Column("object_schema", Text, nullable=False),
        Column(
            "created_at",
            DateTime(timezone=True),
            nullable=False,
            server_default=func.now(),
        ),
        comment="The relational schema the tables follow. A different relational schema means rebuilding them from source_file.",
    )


def relational_schema_hash(relational_schema: RelationalSchema) -> str:
    return hashlib.sha256(
        json.dumps(relational_schema.to_json(), sort_keys=True).encode()
    ).hexdigest()


def relational_schema_row(relational_schema: RelationalSchema) -> dict:
    """The row of `relational_schema` that says which relational schema the tables follow."""
    return {
        "type": relational_schema.name,
        "sha256": relational_schema_hash(relational_schema),
        "object_schema": json.dumps(relational_schema.source, sort_keys=True),
    }
