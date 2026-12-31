"""The object hash: the start of the key of every table (docs/relational-schema.md).

The same data always gets the same hash, in any language: object properties that are null or
an empty list are left out at every level, the rest is written as JSON by RFC 8785,
and the hash is the SHA-256 of that text, as 64 lower-case hexadecimal digits.

msgspec writes the text, because it is several times faster than `rfc8785`, and writes
the same text for strings, booleans, integers and most numbers. The numbers it writes
otherwise are written by `rfc8785`, which also refuses what RFC 8785 cannot write, such as
NaN. msgspec sorts the object properties by their code points, where RFC 8785 sorts them
by their UTF-16 code units. That gives the same order for names without characters above
U+FFFF, and the names come from the object schemas, which only have ASCII names.
"""

from __future__ import annotations

import hashlib

import msgspec
import rfc8785

ENCODER = msgspec.json.Encoder(order="sorted")

SAFE_INTEGER = 2**53
"""Integers below this, in size, are exact as JSON numbers, which RFC 8785 requires."""


def without_empty_object_properties(value):
    """`value` without the object properties that are null or an empty list, at every level. A
    new object property in the object schema then only changes the hash of objects that have
    a value for it. Each number that msgspec writes otherwise than RFC 8785 is replaced by
    the text of RFC 8785."""
    kind = type(value)
    if kind is dict:
        return {
            name: without_empty_object_properties(item)
            for name, item in value.items()
            if item is not None and item != []
        }
    if kind is list:
        return [without_empty_object_properties(item) for item in value]
    if kind is float:
        if value.is_integer() and abs(value) < SAFE_INTEGER:
            return int(value)  # RFC 8785 writes 2.0 as 2, msgspec as 2.0
        # in this range msgspec writes the same digits as RFC 8785, without an exponent
        if not (1e-4 <= abs(value) < 1e16) or value.is_integer():
            return msgspec.Raw(rfc8785.dumps(value))
    elif kind is int and abs(value) >= SAFE_INTEGER:
        return msgspec.Raw(rfc8785.dumps(value))  # raises, as RFC 8785 cannot write it
    return value


def object_hash(parsed: dict) -> str:
    return hashlib.sha256(
        ENCODER.encode(without_empty_object_properties(parsed))
    ).hexdigest()
