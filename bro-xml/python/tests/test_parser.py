"""The parser against small hand-written object schemas: the format version,
missing fields and reading an attribute such as `gml:id`."""

import pytest
from bro_xml_parser import Parser

NS = "urn:test"
GML = "http://www.opengis.net/gml/3.2"


def schema(properties: dict, *, version: str = "1.0") -> dict:
    return {
        "bro:format": version,
        "bro:namespaces": {"t": NS, "gml": GML},
        "type": "object",
        "properties": properties,
    }


def text(at: str, **keywords) -> dict:
    return {"bro:at": at, "bro:decode": "text", **keywords}


def document(body: str) -> bytes:
    return f"""<dispatchDocument xmlns:t="{NS}" xmlns:gml="{GML}">
      <t:Root>{body}</t:Root>
    </dispatchDocument>""".encode()


def test_a_schema_of_another_major_format_is_refused():
    with pytest.raises(ValueError, match="format 2.0"):
        Parser(schema({}, version="2.0"))


def test_a_schema_without_a_format_is_refused():
    with pytest.raises(ValueError, match="format unknown"):
        Parser({"bro:namespaces": {}, "properties": {}})


def test_a_newer_minor_format_is_read():
    Parser(schema({}, version="1.7"))


def test_a_missing_optional_field_is_null():
    parsed = Parser(schema({"name": text("./t:name")})).parse(document(""))

    assert parsed == {"name": None, "warnings": []}


def test_a_missing_object_is_null():
    layer = {"bro:at": "./t:layer", "properties": {"top": text("./t:top")}}
    parsed = Parser(schema({"layer": layer})).parse(document(""))

    assert parsed["layer"] is None


def test_an_object_has_every_key_even_when_its_fields_are_missing():
    layer = {"bro:at": "./t:layer", "properties": {"top": text("./t:top")}}
    parsed = Parser(schema({"layer": layer})).parse(document("<t:layer/>"))

    assert parsed["layer"] == {"top": None}


def test_an_id_is_read_from_the_gml_id_attribute():
    layer = {
        "bro:at": "./t:layer",
        "properties": {"id": text("./@gml:id"), "top": text("./t:top")},
    }
    parsed = Parser(schema({"layer": layer})).parse(
        document('<t:layer gml:id="obs_1"><t:top>2</t:top></t:layer>')
    )

    assert parsed["layer"] == {"id": "obs_1", "top": "2"}
