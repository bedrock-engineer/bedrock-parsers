"""Element-only content: a nested object, and an array for an element that repeats."""

from bro_xml_schemagen import object_schema

from .xsd import root

LAYER = """
<xs:complexType name="Layer">
  <xs:sequence>
    <xs:element name="top" type="xs:decimal"/>
    <xs:element name="description" type="xs:string" minOccurs="0"/>
  </xs:sequence>
</xs:complexType>"""


def test_an_element_with_element_content_is_a_nullable_object():
    schema = object_schema(
        root('<xs:element name="layer" type="t:Layer" minOccurs="0"/>', types=LAYER),
        "Root",
    )

    assert schema["properties"]["layer"] == {
        "type": ["object", "null"],
        "properties": {
            "top": {
                "type": ["number", "null"],
                "bro:at": "./t:top",
                "bro:decode": "number",
                "bro:occurs": "1..1",
            },
            "description": {
                "type": ["string", "null"],
                "bro:at": "./t:description",
                "bro:decode": "text",
                "bro:occurs": "0..1",
            },
        },
        "required": ["top", "description"],
        "additionalProperties": False,
        "bro:at": "./t:layer",
        "bro:occurs": "0..1",
    }


def test_a_repeating_element_is_an_array_read_from_each_occurrence():
    schema = object_schema(
        root(
            """
            <xs:element name="layer" type="t:Layer" maxOccurs="unbounded"/>
            <xs:element name="remark" type="xs:string" minOccurs="0" maxOccurs="3"/>
            """,
            types=LAYER,
        ),
        "Root",
    )

    layer = schema["properties"]["layer"]
    assert layer["type"] == "array"
    assert layer["bro:each"] == "./t:layer"
    assert layer["bro:occurs"] == "1..*"
    assert layer["items"]["type"] == "object"
    assert "bro:at" not in layer["items"]
    assert schema["properties"]["remark"] == {
        "type": "array",
        "bro:each": "./t:remark",
        "items": {
            "type": ["string", "null"],
            "bro:decode": "text",
            "bro:occurs": "0..3",
        },
        "bro:occurs": "0..3",
    }


def test_nested_sequences_and_choices_flatten_into_one_object():
    schema = object_schema(
        root(
            """
            <xs:sequence><xs:element name="a" type="xs:string"/></xs:sequence>
            <xs:choice>
              <xs:element name="b" type="xs:string"/>
              <xs:element name="c" type="xs:string"/>
            </xs:choice>
            <xs:sequence maxOccurs="unbounded"><xs:element name="d" type="xs:string"/></xs:sequence>
            """
        ),
        "Root",
    )

    occurs = {key: value["bro:occurs"] for key, value in schema["properties"].items()}
    assert occurs == {"a": "1..1", "b": "0..1", "c": "0..1", "d": "1..*"}


def test_an_extension_has_its_base_type_fields_first():
    schema = object_schema(
        root(
            '<xs:element name="layer" type="t:DatedLayer"/>',
            types=LAYER
            + """
            <xs:complexType name="DatedLayer">
              <xs:complexContent>
                <xs:extension base="t:Layer">
                  <xs:sequence><xs:element name="date" type="xs:date"/></xs:sequence>
                </xs:extension>
              </xs:complexContent>
            </xs:complexType>""",
        ),
        "Root",
    )

    assert list(schema["properties"]["layer"]["properties"]) == [
        "top",
        "description",
        "date",
    ]


def test_a_repeating_choice_inside_a_sequence_is_not_a_choice():
    schema = object_schema(
        root(
            """
            <xs:element name="layers">
              <xs:complexType><xs:sequence>
                <xs:choice maxOccurs="unbounded">
                  <xs:element name="sand" type="xs:string"/>
                  <xs:element name="clay" type="xs:string"/>
                </xs:choice>
              </xs:sequence></xs:complexType>
            </xs:element>"""
        ),
        "Root",
    )

    layers = schema["properties"]["layers"]["properties"]
    assert layers["sand"]["type"] == "array"
    assert layers["clay"]["type"] == "array"


def test_an_element_that_can_hold_nothing_is_not_a_field():
    """BRO's ISO profile comments out the content of `gmd:identificationInfo`."""
    schema = object_schema(
        root(
            """
            <xs:element name="name" type="xs:string"/>
            <xs:element name="info">
              <xs:complexType><xs:attribute name="nilReason" type="xs:string"/></xs:complexType>
            </xs:element>"""
        ),
        "Root",
    )

    assert list(schema["properties"]) == ["name"]
