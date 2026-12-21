"""Parser for BRO-XML files, driven by the object schemas that come with it (`files.py`,
a copy of bro-xml/schemagen/output/): a file becomes an object (`Parser`), identified by
its `object_hash`, and files become the tables of the relational schema as Arrow
tables (`to_arrow`), which any dataframe library or database reads."""

from .arrow import arrow_tables, to_arrow
from .files import object_schema, relational_schema, types
from .object_hash import object_hash
from .parser import NotTheRegistrationObject, Parsed, Parser, UnreadableFile
from .rows import project

__all__ = [
    "NotTheRegistrationObject",
    "Parsed",
    "Parser",
    "UnreadableFile",
    "arrow_tables",
    "object_hash",
    "object_schema",
    "project",
    "relational_schema",
    "to_arrow",
    "types",
]
