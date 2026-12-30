"""Parser for BRO-XML files. `to_arrow` reads files into related tables, and `tables_sql` gives the
SQL that creates those tables in a database, and `views_sql` that of the views that put BRO
registration types together. `Parser` reads one file into an object.

All of it follows the schemas in this package: `object_schema` and `relational_schema`."""

from .arrow import OBJECT_HASH, Key, Tables, to_arrow
from .characteristics import characteristics
from .files import (
    characteristics_schema,
    geopackage_sql,
    object_schema,
    relational_schema,
    tables_sql,
    types,
    views_sql,
)
from .names import BroRegistrationType, Columns, TableName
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
    "BroRegistrationType",
    "Columns",
    "Key",
    "NotTheRegistrationObject",
    "Parsed",
    "Parser",
    "RejectedRequest",
    "RequiredValueMissing",
    "TableName",
    "Tables",
    "UnreadableFile",
    "characteristics",
    "characteristics_schema",
    "geopackage_sql",
    "object_hash",
    "object_schema",
    "project",
    "relational_schema",
    "tables_sql",
    "to_arrow",
    "types",
    "views_sql",
]
