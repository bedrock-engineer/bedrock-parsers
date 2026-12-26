"""The object hash (docs/relational-schema.md), which every language must make the same."""

import hashlib
import re

from bro_xml_parser import object_hash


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
