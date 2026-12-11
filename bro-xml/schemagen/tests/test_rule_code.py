"""A code: text with a `codeSpace` attribute naming its codelist."""

from bro_xml_schemagen import object_schema

from .xsd import root

CODES = """
<xs:complexType name="Code">
  <xs:simpleContent>
    <xs:extension base="xs:string"><xs:attribute name="codeSpace" type="xs:anyURI" use="required"/></xs:extension>
  </xs:simpleContent>
</xs:complexType>
<xs:complexType name="SoilType">
  <xs:simpleContent>
    <xs:restriction base="t:Code"><xs:attribute name="codeSpace" type="xs:anyURI" use="required" fixed="urn:bro:test:SoilType"/></xs:restriction>
  </xs:simpleContent>
</xs:complexType>"""


def test_a_code_whose_codespace_is_fixed_names_its_codelist():
    schema = object_schema(
        root('<xs:element name="soil" type="t:SoilType"/>', types=CODES), "Root"
    )

    assert schema["properties"]["soil"] == {
        "anyOf": [{"$ref": "#/$defs/Coded"}, {"type": "null"}],
        "bro:at": "./t:soil",
        "bro:decode": "code",
        "bro:domain": "urn:bro:test:SoilType",
        "bro:occurs": "1..1",
    }
    assert schema["$defs"]["Coded"] == {
        "title": "Coded",
        "type": "object",
        "properties": {"code": {"type": "string"}, "codeSpace": {"type": "string"}},
        "required": ["code", "codeSpace"],
        "additionalProperties": False,
    }


def test_a_code_with_an_open_codespace_has_no_codelist():
    schema = object_schema(
        root('<xs:element name="kind" type="t:Code"/>', types=CODES), "Root"
    )

    assert schema["properties"]["kind"]["bro:decode"] == "code"
    assert "bro:domain" not in schema["properties"]["kind"]
