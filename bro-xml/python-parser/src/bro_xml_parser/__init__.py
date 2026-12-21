"""Parser for BRO-XML files, driven by the object schemas in bro-xml/schemagen/output/object-schemas:
a file becomes an object (`Parser`), and an object the rows of its tables (`project`),
keyed by its `object_hash`, driven by the relational schemas beside them."""

from .object_hash import object_hash
from .parser import NotTheRegistrationObject, Parsed, Parser
from .rows import project

__all__ = ["NotTheRegistrationObject", "Parsed", "Parser", "object_hash", "project"]
