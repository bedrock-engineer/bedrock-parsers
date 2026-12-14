"""Lossless parser for BRO XML files, driven by the object schemas in bro-xml/schemagen/output/schemas."""

from .parser import NotTheRegistrationObject, Parser

__all__ = ["NotTheRegistrationObject", "Parser"]
