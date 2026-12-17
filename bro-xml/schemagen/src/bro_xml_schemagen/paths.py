"""Where schemagen reads and writes, and where it caches downloads."""

from pathlib import Path

SCHEMAGEN = Path(__file__).resolve().parents[2]
BRO_XML = SCHEMAGEN.parent

INPUT = SCHEMAGEN / "input"
CRS = INPUT / "crs-xsd-supplement.json"
BRO_KEYWORDS = INPUT / "bro-keywords.schema.json"
XSD_SUPPLEMENT_SUFFIX = "-xsd-supplement.json"
"""`cpt-xsd-supplement.json`: one file per BRO type, in `INPUT`."""

OUTPUT = SCHEMAGEN / "output"
SCHEMAS = OUTPUT / "schemas"
OBJECT_SCHEMA_SUFFIX = "-object.schema.json"
"""`cpt-object.schema.json`: one file per BRO type, in `SCHEMAS`."""
REFCODES = OUTPUT / "refcodes"

CACHE = BRO_XML.parent / ".cache"
XSD_CACHE = CACHE / "bro-xsd"
REFCODES_CACHE = CACHE / "bro-refcodes"
