"""Parser for BRO-XML files. `to_arrow` reads files into related tables, and `sql` gives the
SQL that creates those tables in a database, and `views_sql` that of the views that put BRO types
together. `Parser` reads one file into an object.

All of it follows the schemas in this package: `object_schema` and `relational_schema`."""

from .arrow import OBJECT_HASH, Key, to_arrow
from .files import (
    geopackage_sql,
    object_schema,
    relational_schema,
    sql,
    types,
    views_sql,
)
from .object_hash import object_hash
from .parser import (
    NotTheRegistrationObject,
    Parsed,
    Parser,
    RejectedRequest,
    RequiredValueMissing,
    UnreadableFile,
)
from .rows import project

__all__ = [
    "OBJECT_HASH",
    "Key",
    "NotTheRegistrationObject",
    "Parsed",
    "Parser",
    "RejectedRequest",
    "RequiredValueMissing",
    "UnreadableFile",
    "geopackage_sql",
    "object_hash",
    "object_schema",
    "project",
    "relational_schema",
    "sql",
    "to_arrow",
    "types",
    "views_sql",
]
