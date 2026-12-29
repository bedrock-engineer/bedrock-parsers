"""BRO XSD → object schema: JSON Schema 2020-12 with `bedrock:` and `bro:` keywords.

- `generator`: the XSD → object schema itself, with no files or network.
- `schemas`: each BRO registration type with a file in `schemagen/input/` through the generator
  into `schemagen/output/object-schemas/`.
- `refcodes`: the code lists those schemas name, into `schemagen/output/refcodes/`.
"""

from .generator import FORMAT, Record, Supplement, object_schema

__all__ = ["FORMAT", "Record", "Supplement", "object_schema"]
