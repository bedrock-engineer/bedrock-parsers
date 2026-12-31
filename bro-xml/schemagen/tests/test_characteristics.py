"""Acceptance of the characteristics: BRO's response to a search, against the real responses
in bro-xml/testdata/<type>/characteristics/, as test_acceptance.py does for documents.

BRO leaves a value out of a response when the entry has it as nil, although the XSD
requires it: MISSING_IN_RESPONSES says which, for each response that has one.
"""

from __future__ import annotations

import json
import re

import pytest
from bro_xml_parser import Parser
from bro_xml_parser.parser import dispatch_document, read_xml
from bro_xml_schemagen.object_schemas import (
    generate_characteristics,
    object_schema_validator,
    types,
)
from bro_xml_schemagen.paths import CHARACTERISTICS, OBJECT_SCHEMA_SUFFIX
from jsonschema import Draft202012Validator, FormatChecker
from lxml import etree

from .test_acceptance import (
    FORMATS,
    TESTDATA,
    RecordingParser,
    unread_attributes,
    unread_texts,
    with_xsd_namespaces,
    xsd_for,
)

MISSING_IN_RESPONSES = {"without-predrilled-depth.xml": ["predrilledDepth"]}


@pytest.fixture(scope="module")
def schemas() -> dict[str, dict]:
    found = {name: generate_characteristics(name) for name in types()}
    return {name: schema for name, schema in found.items() if schema is not None}


WITH_CHARACTERISTICS = ["bhrg", "bhrgt", "cpt", "gmw"]

RESPONSES = [
    (name, path)
    for name in WITH_CHARACTERISTICS
    for path in sorted((TESTDATA / name / "characteristics").glob("*.xml"))
    # a response without entries, such as a rejection, has nothing to read
    if etree.fromstring(path.read_bytes()).xpath("//*[local-name()='dispatchDocument']")
]


def response_id(param) -> str:
    return getattr(param, "name", str(param))


def entries(parser: Parser, xml: bytes) -> list:
    document = dispatch_document(read_xml(xml))
    return [parser.entry(e, required=False) for e in parser.entries(document)]


def test_the_bro_registration_types_with_characteristics_are_those_whose_xsd_has_them(
    schemas,
):
    assert sorted(schemas) == WITH_CHARACTERISTICS


@pytest.mark.parametrize("name", WITH_CHARACTERISTICS)
def test_every_bro_registration_type_with_characteristics_has_a_response(name):
    assert any(response_name == name for response_name, _ in RESPONSES)


@pytest.mark.parametrize(("name", "path"), RESPONSES, ids=response_id)
def test_the_response_is_valid_against_the_xsd_but_for_what_bro_leaves_out(name, path):
    xml = path.read_bytes()
    xsd = xsd_for(name, xml)
    errors = list(xsd.iter_errors(etree.fromstring(with_xsd_namespaces(xml, xsd))))
    missing = MISSING_IN_RESPONSES.get(path.name, [])
    unexpected = [
        error
        for error in errors
        if not any(re.search(rf"\b{name}\b", str(error.reason)) for name in missing)
    ]
    assert unexpected == []
    assert bool(errors) == bool(missing)


@pytest.mark.parametrize(("name", "path"), RESPONSES, ids=response_id)
def test_parsing_the_response_leaves_no_element_text_unread(name, path, schemas):
    parser = RecordingParser(schemas[name])
    entries(parser, path.read_bytes())
    assert unread_texts(parser, path.read_bytes()) == []


@pytest.mark.parametrize(("name", "path"), RESPONSES, ids=response_id)
def test_parsing_the_response_leaves_no_attribute_unread(name, path, schemas):
    parser = RecordingParser(schemas[name])
    entries(parser, path.read_bytes())
    assert unread_attributes(parser, path.read_bytes()) == []


@pytest.mark.parametrize(("name", "path"), RESPONSES, ids=response_id)
def test_what_the_parser_produces_is_valid_against_the_schema_but_for_what_is_left_out(
    name, path, schemas
):
    schema = schemas[name]
    formats = FormatChecker()
    for format_name, is_valid in FORMATS.items():
        formats.checks(format_name)(
            lambda v, ok=is_valid: not isinstance(v, str) or ok(v)
        )
    validator = Draft202012Validator(schema, format_checker=formats)
    missing = MISSING_IN_RESPONSES.get(path.name, [])
    for parsed in entries(Parser(schema), path.read_bytes()):
        assert parsed.warnings == [
            f"Required value missing: {name}"
            for name in missing
            if parsed.object[name] is None
        ]
        errors = [
            "/".join(map(str, error.absolute_path))
            for error in validator.iter_errors(parsed.object)
        ]
        assert [error for error in errors if error not in missing] == []


@pytest.mark.parametrize("name", WITH_CHARACTERISTICS)
def test_the_characteristics_schema_is_valid_against_the_bro_keywords(name, schemas):
    object_schema_validator().validate(schemas[name])


@pytest.mark.parametrize("name", WITH_CHARACTERISTICS)
def test_the_committed_characteristics_schema_is_what_the_generator_writes(
    name, schemas
):
    committed = json.loads(
        (CHARACTERISTICS / f"{name}{OBJECT_SCHEMA_SUFFIX}").read_text(encoding="utf-8")
    )
    assert committed == schemas[name]
