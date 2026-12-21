"""Parser for BRO-XML files, driven by the object schemas in bro-xml/schemagen/output/object-schemas:
a file becomes an object (`Parser`), identified by its `object_hash`."""

from .object_hash import object_hash
from .parser import NotTheRegistrationObject, Parsed, Parser

__all__ = ["NotTheRegistrationObject", "Parsed", "Parser", "object_hash"]
