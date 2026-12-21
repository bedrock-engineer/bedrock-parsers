"""The tables of a relational schema as SQLAlchemy tables, the same for every database:
a database's DDL is these compiled in its dialect, with what only it has added
(Postgres: the schema per type, a PostGIS geometry of each point).

Each table is keyed by `object_hash` and its indexes and refers to its parent
`on delete cascade`. The columns that hold one value's alternatives, and the
pointers of a shared table, are checked with sums of `case`, which every SQL
database has.
"""

from __future__ import annotations

from bro_xml_schemagen.relational import model
from bro_xml_schemagen.relational.model import OBJECT_HASH, RelationalSchema
from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    Column,
    Double,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    Text,
    and_,
    case,
)
from sqlalchemy.types import TypeEngine

TYPES: dict[str, TypeEngine] = {
    "text": Text(),
    "boolean": Boolean(),
    "float": Double(),
    "integer": Integer(),
}

NAMING = {"ix": "ix_%(table_name)s_%(column_0_N_name)s"}
"""Names for the indexes: a database shortens a name that is too long for it."""


def sql_type(kind: str) -> TypeEngine:
    """A type of the relational schema: `char(64)` is CHAR(64) in every database."""
    if kind.startswith("char("):
        return CHAR(int(kind.removeprefix("char(").removesuffix(")")))
    return TYPES[kind]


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
    index = sql_type(relational_schema.index_type)
    for table in relational_schema.tables:
        columns = [
            Column(
                OBJECT_HASH,
                sql_type(relational_schema.object_hash_type),
                nullable=False,
            ),
            *(Column(name, index, nullable=False) for name in table.key[1:]),
            # a shared table's row points to one of its parents
            *(Column(name, index) for name in table.parent_columns),
            *(
                Column(
                    c.name, sql_type(c.type), nullable=c.nullable, comment=comment(c)
                )
                for c in table.columns
            ),
        ]
        sql = Table(
            table.name,
            meta,
            *columns,
            PrimaryKeyConstraint(*table.key),
            comment=table.description or None,
        )
        for place in table.places:
            if place.parent is None:
                continue
            parent = meta.tables[_key(meta, place.parent)]
            sql.append_constraint(
                ForeignKeyConstraint(
                    place.parent_key,
                    [
                        parent.c[name]
                        for name in relational_schema.table(place.parent).key
                    ],
                    ondelete="CASCADE",
                )
            )
            if place.parent_key != table.key[: len(place.parent_key)]:
                Index(None, *(sql.c[name] for name in place.parent_key))
        for one_of in table.one_of:
            given = count(sql.c[name].is_not(None) for name in one_of.columns)
            sql.append_constraint(
                CheckConstraint(given == 1 if one_of.required else given <= 1)
            )
        if table.shared:
            # a row lies in exactly one of its places
            lies_in = count(
                and_(
                    *(sql.c[name].is_not(None) for name in set_),
                    *(sql.c[name].is_(None) for name in unset),
                )
                for set_, unset in map(table.pointers, table.places)
            )
            sql.append_constraint(CheckConstraint(lies_in == 1))
    return meta


def _key(meta: MetaData, name: str) -> str:
    return f"{meta.schema}.{name}" if meta.schema else name
