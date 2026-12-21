"""The object hash: the start of the key of every table (docs/relational-schema.md).

The same data always gets the same hash, in any language: fields that are null or
an empty list are left out at every level, the rest is written as JSON by RFC 8785,
and the hash is the SHA-256 of that text, as 64 lower-case hexadecimal digits.
"""

from __future__ import annotations

import hashlib

import rfc8785


def without_empty_fields(value):
    """`value` without the fields that are null or an empty list, at every level. A
    new field in the object schema then only changes the hash of objects that have
    a value for it."""
    if isinstance(value, dict):
        return {
            name: without_empty_fields(field)
            for name, field in value.items()
            if field is not None and field != []
        }
    if isinstance(value, list):
        return [without_empty_fields(item) for item in value]
    return value


def object_hash(parsed: dict) -> str:
    return hashlib.sha256(rfc8785.dumps(without_empty_fields(parsed))).hexdigest()
