"""Where schemagen reads and writes, and where it caches downloads."""

from pathlib import Path

SCHEMAGEN = Path(__file__).resolve().parents[2]
BRO_XML = SCHEMAGEN.parent

INPUT = SCHEMAGEN / "input"
CRS = INPUT / "crs.json"
TYPES = INPUT / "bro"

META_SCHEMA = SCHEMAGEN / "keywords" / "bro.meta.schema.json"

OUTPUT = SCHEMAGEN / "output"
SCHEMAS = OUTPUT / "schemas"
REFCODES = OUTPUT / "refcodes"

CACHE = BRO_XML.parent / ".cache"
XSD_CACHE = CACHE / "bro-xsd"
REFCODES_CACHE = CACHE / "bro-refcodes"
