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
}
"""The SQL type of each Arrow type of the relational schema."""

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
    for table in relational_schema.tables:
        columns = [
            Column(c.name, sql_type(c), nullable=c.nullable, comment=comment(c))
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
    return meta


def _key(meta: MetaData, name: str) -> str:
    return f"{meta.schema}.{name}" if meta.schema else name


def source_file_tables(meta: MetaData) -> tuple[Table, Table]:
    """`source_file` and `source_file_warning`, for every type."""
    sha256 = fixed_text(64)
    source_file = Table(
        "source_file",
        meta,
        Column("file_hash", sha256, primary_key=True, comment="SHA-256 of the file; loading a file whose hash is here already does nothing."),
        Column("type", Text, nullable=False, comment="The type the file was loaded as, such as cpt."),
        Column(OBJECT_HASH, sha256, comment="The object the parser made from the file: join on it to find the rows. Several files can have the same one. Null when the parser made none, as for a BRO entry taken out of registration (BRO_DO)."),
        Column("file_name", Text, nullable=False),
        Column("content", LargeBinary, nullable=False, comment="The file itself, byte for byte."),
        Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
        Index("source_file_type", "type"),
        Index("source_file_object_hash", OBJECT_HASH),
        comment="Every loaded file itself, for every type, also the ones the parser refused. The tables are read from it and can be rebuilt from it. Leave it out to share the tables without the files.",
    )  # fmt: skip
    warning = Table(
        "source_file_warning",
        meta,
        Column("file_hash", sha256, nullable=False),
        Column("warning_index", Integer, nullable=False),
        Column("warning", Text, nullable=False),
        PrimaryKeyConstraint("file_hash", "warning_index"),
        ForeignKeyConstraint(
            ["file_hash"], [source_file.c.file_hash], ondelete="CASCADE"
        ),
        comment="What the parser could not read in a file, in the order it found it.",
    )
    return source_file, warning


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
