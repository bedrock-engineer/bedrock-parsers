"""BRO's own value types: yes/no indications and partial dates."""

from bro_xml_schemagen import object_schema

from .xsd import root

INDICATIONS = """
<xs:simpleType name="YesNo">
  <xs:restriction base="xs:string"><xs:enumeration value="ja"/><xs:enumeration value="nee"/></xs:restriction>
</xs:simpleType>
<xs:simpleType name="YesNoUnknown">
  <xs:restriction base="xs:string">
    <xs:enumeration value="ja"/><xs:enumeration value="nee"/><xs:enumeration value="onbekend"/>
  </xs:restriction>
</xs:simpleType>"""

PARTIAL_DATE = """
<xs:simpleType name="VoidReason">
  <xs:restriction base="xs:string"><xs:enumeration value="onbekend"/></xs:restriction>
</xs:simpleType>
<xs:complexType name="PartialDate">
  <xs:choice>
    <xs:element name="date" type="xs:date"/>
    <xs:element name="yearMonth" type="xs:gYearMonth"/>
    <xs:element name="year" type="xs:gYear"/>
    <xs:element name="voidReason" type="t:VoidReason"/>
  </xs:choice>
</xs:complexType>"""


def test_a_yes_no_indication_is_a_boolean():
    schema = object_schema(
        root('<xs:element name="removed" type="t:YesNo"/>', types=INDICATIONS), "Root"
    )

    assert schema["properties"]["removed"]["bro:decode"] == "boolean"
    assert schema["properties"]["removed"]["type"] == ["boolean", "null"]


def test_a_yes_no_unknown_indication_stays_text():
    schema = object_schema(
        root('<xs:element name="stable" type="t:YesNoUnknown"/>', types=INDICATIONS),
        "Root",
    )

    assert schema["properties"]["stable"]["bro:decode"] == "text"


def test_a_partial_date_is_a_date_or_the_reason_it_is_unknown():
    schema = object_schema(
        root('<xs:element name="started" type="t:PartialDate"/>', types=PARTIAL_DATE),
        "Root",
    )

    assert schema["properties"]["started"] == {
        "anyOf": [
            {"type": "string", "format": "bro-date"},
            {"$ref": "#/$defs/VoidReason"},
            {"type": "null"},
        ],
        "bro:at": "./t:started",
        "bro:decode": "date",
        "bro:voidReason": "./t:voidReason",
        "bro:occurs": "1..1",
    }
    assert schema["$defs"]["VoidReason"] == {
        "title": "VoidReason",
        "type": "object",
        "properties": {"voidReason": {"enum": ["onbekend"]}},
        "required": ["voidReason"],
        "additionalProperties": False,
    }


def test_a_partial_date_extended_with_an_attribute_is_still_a_partial_date():
    """BHR-G adds a `nilReason` to some partial dates; the extension wraps the
    choice in a sequence."""
    schema = object_schema(
        root(
            """
            <xs:element name="started">
              <xs:complexType><xs:complexContent>
                <xs:extension base="t:PartialDate">
                  <xs:attribute name="nilReason" type="xs:string"/>
                </xs:extension>
              </xs:complexContent></xs:complexType>
            </xs:element>""",
            types=PARTIAL_DATE,
        ),
        "Root",
    )

    assert schema["properties"]["started"]["bro:decode"] == "date"
    assert schema["properties"]["started"]["bro:voidReason"] == "./t:voidReason"
