"""A code: text with a `codeSpace` attribute naming its code list."""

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


def test_a_code_whose_codespace_is_fixed_has_that_codespace_as_a_const():
    schema = object_schema(
        root('<xs:element name="soil" type="t:SoilType"/>', types=CODES), "Root"
    )

    assert schema["properties"]["soil"] == {
        "$ref": "#/$defs/Coded",
        "properties": {"codeSpace": {"const": "urn:bro:test:SoilType"}},
        "bedrock:at": "./t:soil",
        "bedrock:decode": "code",
    }
    assert schema["$defs"]["Coded"] == {
        "title": "Coded",
        "type": "object",
        "properties": {"code": {"type": "string"}, "codeSpace": {"type": "string"}},
        "required": ["code", "codeSpace"],
        "additionalProperties": False,
    }


def test_a_code_with_an_open_codespace_has_no_code_list():
    schema = object_schema(
        root('<xs:element name="kind" type="t:Code"/>', types=CODES), "Root"
    )

    assert schema["properties"]["kind"] == {
        "$ref": "#/$defs/Coded",
        "bedrock:at": "./t:kind",
        "bedrock:decode": "code",
    }


def test_an_iso_code_list_value_stays_text():
    """ISO 19139's `gmd:CI_RoleCode`: the text repeated in `codeListValue`, with the
    list in `codeList`. Its optional `codeSpace` does not make it a BRO code."""
    schema = object_schema(
        root(
            '<xs:element name="role" type="t:CodeListValue"/>',
            types="""
            <xs:complexType name="CodeListValue">
              <xs:simpleContent>
                <xs:extension base="xs:string">
                  <xs:attribute name="codeList" type="xs:anyURI" use="required"/>
                  <xs:attribute name="codeListValue" type="xs:anyURI" use="required"/>
                  <xs:attribute name="codeSpace" type="xs:anyURI"/>
                </xs:extension>
              </xs:simpleContent>
            </xs:complexType>""",
        ),
        "Root",
    )

    assert schema["properties"]["role"]["bedrock:decode"] == "text"
