"""Where schemagen reads and writes, and where it caches downloads."""

from pathlib import Path

SCHEMAGEN = Path(__file__).resolve().parents[2]
BRO_XML = SCHEMAGEN.parent

INPUT = SCHEMAGEN / "input"
CRS = INPUT / "crs.json"
SOURCE_SUFFIX = "-source.json"
"""`cpt-source.json`: one file per BRO type, in `INPUT`."""
TABLE_CHOICES_SUFFIX = "-table-choices.json"
"""`cpt-table-choices.json`: our choices for the tables of a BRO type, in `INPUT`."""
KEYWORDS = INPUT / "keywords"
"""The meta-schemas: one per vocabulary of keywords (`bedrock-xml.meta.schema.json`,
...), and the one a format's object schemas follow, which combines them."""
META_SCHEMA_SUFFIX = ".meta.schema.json"
META_SCHEMA = KEYWORDS / f"bro{META_SCHEMA_SUFFIX}"
"""The format of BRO-XML's object schemas."""
RELATIONAL_SCHEMA_SCHEMA = SCHEMAGEN / "relational-schema.schema.json"
"""The format of the relational schemas, in JSON Schema."""

OUTPUT = SCHEMAGEN / "output"
SCHEMAS = OUTPUT / "object-schemas"
OBJECT_SCHEMA_SUFFIX = "-object.schema.json"
"""`cpt-object.schema.json`: one file per BRO type, in `SCHEMAS`."""
RELATIONAL_SCHEMAS = OUTPUT / "relational-schemas"
RELATIONAL_SCHEMA_SUFFIX = "-relational-schema.json"
"""`cpt-relational-schema.json`: one file per BRO type, in `RELATIONAL_SCHEMAS`.
One in `INPUT` is written by hand: `source-file` and `bro`, for the tables that all BRO types share."""
SQL = OUTPUT / "sql"
"""The SQL that creates the tables: `cpt.sql`, and `location/` for `bro_location`, which
differs per database."""
REFCODES = OUTPUT / "refcodes"

PARSER_SCHEMAS = [BRO_XML / "python-parser" / "src" / "bro_xml_parser" / "schemas"]
"""Where each parser has its copy of the output, without the code lists."""

CACHE = BRO_XML.parent / ".cache"
XSD_CACHE = CACHE / "bro-xsd"
REFCODES_CACHE = CACHE / "bro-refcodes"
