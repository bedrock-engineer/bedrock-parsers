"""Acceptance: each BRO registration type with a file in input/, against the real XML in
bro-xml/testdata/<type>/.

- every document is valid against the XSD of the release it declares: the one
  input/<type>-source.json names, or for a document saved under an older release, that release's;
- parsing a document with the generated object schema leaves no element text unread,
  and no attribute but those in IGNORED_ATTRIBUTES;
- what the parser produces is valid against the object schema;
- the object schema is valid JSON Schema 2020-12 with the bedrock: and bro: keywords;
- bro-xml/schemagen/output/object-schemas/<type>-object.schema.json is what the generator writes.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from bro_xml_parser import Parser
from bro_xml_parser.parser import is_date_time, is_partial_date, namespace_family
from bro_xml_schemagen.download import load_xsd
from bro_xml_schemagen.object_schemas import generate, object_schema_validator, types
from bro_xml_schemagen.paths import BRO_XML, OBJECT_SCHEMA_SUFFIX, SCHEMAS
from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError
from lxml import etree

TESTDATA = BRO_XML / "testdata"

GML = "http://www.opengis.net/gml/3.2"
XLINK = "http://www.w3.org/1999/xlink"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
SWE = "http://www.opengis.net/swe/2.0"
GCO = "http://www.isotc211.org/2005/gco"
GMD = "http://www.isotc211.org/2005/gmd"

# Attributes no parser needs, by Clark name, or by (element, attribute) where only
# one element's is meant.
IGNORED_ATTRIBUTES = {
    # Document-local labels (BRO_0007). The few BRO stores as identifiers are read
    # by the supplement's `ids`.
    f"{{{GML}}}id",
    # Always "simple": the only XLink type GML uses.
    f"{{{XLINK}}}type",
    # An xsi:nil element reads as null, like an absent one.
    f"{{{XSI}}}nil",
    # The type of an untyped value (GLD's NamedValue values); the supplement's
    # `decode` patch says the same.
    f"{{{XSI}}}type",
    # Why an ISO element is empty: GLD's gmd:identificationInfo, whose content BRO's
    # profile comments out, so the schema has no object property for it.
    f"{{{GCO}}}nilReason",
    # ISO 19139's code list value (gmd:CI_RoleCode): codeListValue repeats the
    # text, and codeList names the ISO 19115 list the element is.
    (f"{{{GMD}}}CI_RoleCode", "codeList"),
    (f"{{{GMD}}}CI_RoleCode", "codeListValue"),
    # The SWE record a CSV block links to. Documents still link cptcommon/1.0,
    # which BRO no longer serves; the parser checks the record by its name instead.
    (f"{{{SWE}}}elementType", f"{{{XLINK}}}href"),
    # A document-local label on SWE's own DataArray (FRD's blocks), as gml:id
    # elsewhere (BRO_0001).
    (f"{{{SWE}}}DataArray", "id"),
}
NIL = f"{{{XSI}}}nil"


def is_ignored(element, name: str) -> bool:
    """An attribute in IGNORED_ATTRIBUTES, or the codeSpace of an empty (xsi:nil)
    code: a nil code reads as null, and its code list is the schema's const codeSpace."""
    return (
        name in IGNORED_ATTRIBUTES
        or (element.tag, name) in IGNORED_ATTRIBUTES
        or (name == "codeSpace" and element.get(NIL) == "true")
    )


DOCUMENTS = [
    (name, path) for name in types() for path in sorted((TESTDATA / name).glob("*.xml"))
]


def document_id(param) -> str:
    return param.name if isinstance(param, Path) else str(param)


@pytest.fixture(scope="module")
def object_schemas() -> dict[str, dict]:
    return {name: generate(name) for name in types()}


class RecordingParser(Parser):
    """A parser that remembers the path of each element whose text it reads, and
    each attribute it reads as (element path, Clark name)."""

    def __init__(self, schema: dict):
        super().__init__(schema)
        self.read_paths: set[str] = set()
        self.read_attributes: set[tuple[str, str]] = set()

    def text(self, node):
        if getattr(node, "is_attribute", False):
            owner = node.getparent()
            self.read_attributes.add(
                (owner.getroottree().getpath(owner), node.attrname)
            )
        elif node is not None and not isinstance(node, str):
            self.read_paths.add(node.getroottree().getpath(node))
        return super().text(node)


def unread_texts(parser: RecordingParser, xml: bytes) -> list[str]:
    """The elements with text of their own that the parser read neither directly
    nor as part of an ancestor's string value, in every BRO entry of the document."""
    root = etree.fromstring(xml)
    tree = root.getroottree()
    entries = root.xpath("//*[local-name()='dispatchDocument']/*")
    unread = []
    for element in (e for entry in entries for e in entry.iter()):
        if not isinstance(element.tag, str) or not (element.text or "").strip():
            continue
        if any(
            tree.getpath(e) in parser.read_paths
            for e in (element, *element.iterancestors())
        ):
            continue
        unread.append(f"{tree.getpath(element)} = {element.text.strip()[:40]!r}")
    return unread


def unread_attributes(parser: RecordingParser, xml: bytes) -> list[str]:
    """The attributes the parser did not read, other than IGNORED_ATTRIBUTES, in every
    BRO entry of the document."""
    root = etree.fromstring(xml)
    tree = root.getroottree()
    entries = root.xpath("//*[local-name()='dispatchDocument']/*")
    unread = []
    for element in (e for entry in entries for e in entry.iter()):
        if not isinstance(element.tag, str):
            continue
        path = tree.getpath(element)
        for name, value in element.attrib.items():
            if is_ignored(element, name) or (path, name) in parser.read_attributes:
                continue
            unread.append(f"{path}/@{name} = {value[:40]!r}")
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


def xsd_for(name: str, xml: bytes):
    """The XSD of the release the document declares. BRO keeps an older release's
    XSD at the same path under its own version (`dsbhrg/3.1` beside `dsbhrg/3`)."""
    url = types()[name]["xsd"]
    current = load_xsd(url)
    declared = etree.QName(etree.fromstring(xml)).namespace or ""
    same_family = namespace_family(declared) == namespace_family(
        current.target_namespace
    )
    version = declared.rstrip("/").rsplit("/", 1)[-1]
    if not same_family or current.target_namespace.endswith(f"/{version}"):
        return current
    return load_xsd(re.sub(r"/[^/]+/(?=[^/]+$)", f"/{version}/", url))


def test_every_type_has_testdata():
    assert all(list((TESTDATA / name).glob("*.xml")) for name in types())


@pytest.mark.parametrize(("name", "path"), DOCUMENTS, ids=document_id)
def test_the_document_is_valid_against_the_xsd_of_its_release(name, path):
    xsd = xsd_for(name, path.read_bytes())
    xsd.validate(etree.fromstring(with_xsd_namespaces(path.read_bytes(), xsd)))


@pytest.mark.parametrize(("name", "path"), DOCUMENTS, ids=document_id)
def test_parsing_the_document_leaves_no_element_text_unread(name, path, object_schemas):
    parser = RecordingParser(object_schemas[name])
    xml = path.read_bytes()
    parser.parse(xml)
    assert unread_texts(parser, xml) == []


@pytest.mark.parametrize(("name", "path"), DOCUMENTS, ids=document_id)
def test_parsing_the_document_leaves_no_attribute_unread(name, path, object_schemas):
    parser = RecordingParser(object_schemas[name])
    xml = path.read_bytes()
    parser.parse(xml)
    assert unread_attributes(parser, xml) == []


FORMATS = {"date-time": is_date_time, "bro-partial-date": is_partial_date}


@pytest.mark.parametrize(("name", "path"), DOCUMENTS, ids=document_id)
def test_what_the_parser_produces_is_valid_against_the_object_schema(
    name, path, object_schemas
):
    schema = object_schemas[name]
    parsed = Parser(schema).parse(path.read_bytes())
    assert parsed.warnings == []
    produced = parsed.object
    formats = FormatChecker()
    for format_name, is_valid in FORMATS.items():
        # a format says nothing about a value that is not a text
        formats.checks(format_name)(
            lambda v, ok=is_valid: not isinstance(v, str) or ok(v)
        )
    errors = [
        f"/{'/'.join(map(str, e.absolute_path))}: {e.message[:120]}"
        for e in Draft202012Validator(schema, format_checker=formats).iter_errors(
            produced
        )
    ]
    assert errors == []


@pytest.mark.parametrize("name", list(types()))
def test_the_object_schema_is_valid_against_the_bro_keywords(name, object_schemas):
    object_schema_validator().validate(object_schemas[name])


def test_the_bro_keywords_reject_a_misspelled_keyword():
    with pytest.raises(ValidationError):
        object_schema_validator().validate(
            {"type": "object", "properties": {"a": {"bedrock:dekode": "text"}}}
        )


@pytest.mark.parametrize("name", list(types()))
def test_the_committed_object_schema_is_what_the_generator_writes(name, object_schemas):
    committed = json.loads(
        (SCHEMAS / f"{name}{OBJECT_SCHEMA_SUFFIX}").read_text(encoding="utf-8")
    )
    assert committed == object_schemas[name]
