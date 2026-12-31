"""Parser for BRO-XML files. `tables` reads files into related tables, for a database:
`tables_sql` gives the SQL that creates those tables, and `views_sql` that of the views that put
BRO registration types together. `entries` reads files into a table with a row for each BRO
entry, for one analysis. `Parser` reads one file into an object.

All of it follows the schemas in this package: `object_schema` and `relational_schema`."""

from .arrow import Tables, tables
from .characteristics import characteristics
from .entries import entries
from .files import (
    characteristics_schema,
    geopackage_sql,
    object_schema,
    relational_schema,
    tables_sql,
    types,
    views_sql,
)
from .names import BroRegistrationType, TableName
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
    "BroRegistrationType",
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
    "entries",
    "geopackage_sql",
    "object_hash",
    "object_schema",
    "project",
    "relational_schema",
    "tables",
    "tables_sql",
    "types",
    "views_sql",
]
