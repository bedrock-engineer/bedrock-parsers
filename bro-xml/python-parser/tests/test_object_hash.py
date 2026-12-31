"""The object hash (docs/relational-schema.md), which every language must make the same."""

import hashlib
import re

import pytest
import rfc8785
from bro_xml_parser import object_hash, types
from bro_xml_parser.files import characteristics_schema, object_schema


def test_the_order_of_the_object_properties_does_not_matter():
    assert object_hash({"a": 1, "b": "x"}) == object_hash({"b": "x", "a": 1})


def test_an_object_property_that_is_null_or_an_empty_list_is_left_out_at_every_level():
    full = {"a": {"b": 1, "c": None}, "d": [], "e": [{"f": None}]}
    assert object_hash(full) == object_hash({"a": {"b": 1}, "e": [{}]})


def test_an_item_of_a_list_is_not_left_out():
    assert object_hash({"a": [None, 1]}) != object_hash({"a": [1]})


def test_the_hash_is_the_sha256_of_the_rfc_8785_text_in_utf_8():
    # RFC 8785 sorts the object properties, leaves out spaces and keeps é as it is
    text = '{"a":1.5,"b":"é"}'
    assert object_hash({"b": "é", "a": 1.5, "c": None}) == (
        hashlib.sha256(text.encode("utf-8")).hexdigest()
    )


def test_the_hash_always_has_64_characters_so_it_fits_its_fixed_length_type():
    for value in [{}, {"a": 1}, {"a": "é" * 10_000}]:
        assert re.fullmatch("[0-9a-f]{64}", object_hash(value))


NUMBERS = [
    0.0,
    -0.0,
    2.0,
    -3.0,
    1.5,
    0.1,
    0.30000000000000004,
    1e-4,
    9.99e-5,
    1e-7,
    5e-324,
    123.456,
    9999999999999998.0,
    1e16,
    2.0**53,
    2.0**53 + 2,
    1e21,
    1.2345678901234568e20,
    1.7976931348623157e308,
    -1e-7,
    0,
    7,
    -7,
    2**53 - 1,
    -(2**53 - 1),
    True,
    False,
]


def test_numbers_are_written_as_rfc_8785_writes_them():
    for number in NUMBERS:
        assert (
            object_hash({"a": number})
            == hashlib.sha256(rfc8785.dumps({"a": number})).hexdigest()
        ), number


def test_strings_are_written_as_rfc_8785_writes_them():
    text = "".join(map(chr, range(0x80))) + "é€ \U0001f600"
    assert (
        object_hash({"a": text})
        == hashlib.sha256(rfc8785.dumps({"a": text})).hexdigest()
    )


def test_what_rfc_8785_cannot_write_is_refused():
    for value in [float("nan"), float("inf"), 2**53, -(2**60)]:
        with pytest.raises(rfc8785.CanonicalizationError):
            object_hash({"a": value})


def test_every_name_in_an_object_schema_is_ascii_so_the_order_is_that_of_rfc_8785():
    # msgspec sorts by code point, RFC 8785 by UTF-16 code unit: the same for ASCII
    def names(schema):
        if isinstance(schema, dict):
            for key, value in schema.items():
                if key == "properties":
                    yield from value
                yield from names(value)
        elif isinstance(schema, list):
            for item in schema:
                yield from names(item)

    schemas = [object_schema(name) for name in types()]
    for name in types():
        try:
            schemas.append(characteristics_schema(name))
        except ValueError:
            pass  # a BRO registration type without characteristics
    assert all(name.isascii() for schema in schemas for name in names(schema))
