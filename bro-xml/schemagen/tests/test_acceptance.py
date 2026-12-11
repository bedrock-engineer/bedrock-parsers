"""Acceptance: each BRO type in types.json, against the real XML in bro-xml/testdata/<type>/.

- every document is valid against the XSD BRO issues;
- parsing a document with the generated object schema leaves no element text unread;
- what the parser produces is valid against the object schema;
- the object schema is valid JSON Schema 2020-12 with the bro: vocabulary;
- bro-xml/schemas/<type>.schema.json is what the generator writes.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from bro_xml_parser import Parser
from bro_xml_parser.parser import namespace_family
from bro_xml_schemagen.types import BRO_XML, SCHEMAS, generate, load_xsd, types
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError
from lxml import etree
from referencing import Registry, Resource

META_SCHEMA = json.loads(
    (BRO_XML / "vocabulary" / "bro.meta.schema.json").read_text(encoding="utf-8")
)
TESTDATA = BRO_XML / "testdata"

DOCUMENTS = [
    (name, path) for name in types() for path in sorted((TESTDATA / name).glob("*.xml"))
]


def document_id(param) -> str:
    return param.name if isinstance(param, Path) else str(param)


@pytest.fixture(scope="module")
def object_schemas() -> dict[str, dict]:
    return {name: generate(name) for name in types()}


def meta_validator() -> Draft202012Validator:
    meta = Resource.from_contents(META_SCHEMA)
    registry = Registry().with_resource(META_SCHEMA["$id"], meta)
    return Draft202012Validator(META_SCHEMA, registry=registry)


class RecordingParser(Parser):
    """A parser that remembers the path of each element whose text it reads."""

    def __init__(self, schema: dict):
        super().__init__(schema)
        self.read_paths: set[str] = set()

    def text(self, node):
        if node is not None and not isinstance(node, str):
            self.read_paths.add(node.getroottree().getpath(node))
        return super().text(node)


def unread_texts(parser: RecordingParser, xml: bytes) -> list[str]:
    """The elements with text of their own that the parser read neither directly
    nor as part of an ancestor's string value."""
    root = etree.fromstring(xml)
    tree = root.getroottree()
    start = root.xpath("//*[local-name()='dispatchDocument']/*[1]")[0]
    unread = []
    for element in start.iter():
        if not isinstance(element.tag, str) or not (element.text or "").strip():
            continue
        if any(
            tree.getpath(e) in parser.read_paths
            for e in (element, *element.iterancestors())
        ):
            continue
        unread.append(f"{tree.getpath(element)} = {element.text.strip()[:40]!r}")
    return unread


def with_xsd_namespaces(xml: bytes, xsd) -> bytes:
    """The document with each namespace it declares under another version or
    scheme (`https://` for `http://`) declared as the XSD's. The parser reads both."""
    declared = etree.fromstring(xml).nsmap.values()
    xsd_namespaces = {namespace_family(uri): uri for uri in xsd.maps.namespaces}
    for uri in set(declared):
        own = xsd_namespaces.get(namespace_family(uri))
        if own and own != uri:
            xml = xml.replace(f'"{uri}"'.encode(), f'"{own}"'.encode())
    return xml


def test_every_type_has_testdata():
    assert all(list((TESTDATA / name).glob("*.xml")) for name in types())


@pytest.mark.parametrize(("name", "path"), DOCUMENTS, ids=document_id)
def test_the_document_is_valid_against_the_xsd_once_its_namespaces_are_the_xsds(
    name, path
):
    xsd = load_xsd(types()[name]["xsd"])
    xsd.validate(etree.fromstring(with_xsd_namespaces(path.read_bytes(), xsd)))


@pytest.mark.parametrize(("name", "path"), DOCUMENTS, ids=document_id)
def test_parsing_the_document_leaves_no_element_text_unread(name, path, object_schemas):
    parser = RecordingParser(object_schemas[name])
    xml = path.read_bytes()
    parser.parse(xml)
    assert unread_texts(parser, xml) == []


@pytest.mark.parametrize(("name", "path"), DOCUMENTS, ids=document_id)
def test_what_the_reader_produces_is_valid_against_the_object_schema(
    name, path, object_schemas
):
    schema = object_schemas[name]
    produced = Parser(schema).parse(path.read_bytes())
    assert produced.pop("warnings") == []
    formats = FormatChecker()
    formats.checks("bro-date")(lambda value: True)
    errors = [
        f"/{'/'.join(map(str, e.absolute_path))}: {e.message[:120]}"
        for e in Draft202012Validator(schema, format_checker=formats).iter_errors(
            produced
        )
    ]
    assert errors == []


@pytest.mark.parametrize("name", list(types()))
def test_the_object_schema_is_valid_against_the_bro_vocabulary(name, object_schemas):
    meta_validator().validate(object_schemas[name])


def test_the_bro_vocabulary_rejects_a_misspelled_keyword():
    with pytest.raises(ValidationError):
        meta_validator().validate(
            {"type": "object", "properties": {"a": {"bro:dekode": "text"}}}
        )


@pytest.mark.parametrize("name", list(types()))
def test_the_committed_object_schema_is_what_the_generator_writes(name, object_schemas):
    committed = json.loads(
        (SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8")
    )
    assert committed == object_schemas[name]
