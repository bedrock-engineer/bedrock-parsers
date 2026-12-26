"""The object hash: the start of the key of every table (docs/relational-schema.md).

The same data always gets the same hash, in any language: object properties that are null or
an empty list are left out at every level, the rest is written as JSON by RFC 8785,
and the hash is the SHA-256 of that text, as 64 lower-case hexadecimal digits.
"""

from __future__ import annotations

import hashlib

import rfc8785


def without_empty_object_properties(value):
    """`value` without the object properties that are null or an empty list, at every level. A
    new object property in the object schema then only changes the hash of objects that have
    a value for it."""
    if isinstance(value, dict):
        return {
            name: without_empty_object_properties(item)
            for name, item in value.items()
            if item is not None and item != []
        }
    if isinstance(value, list):
        return [without_empty_object_properties(item) for item in value]
    return value


def object_hash(parsed: dict) -> str:
    return hashlib.sha256(
        rfc8785.dumps(without_empty_object_properties(parsed))
    ).hexdigest()
