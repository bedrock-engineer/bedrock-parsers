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
        "bedrock:type": "t:Layer",
        "properties": {
            "top": {
                "type": "number",
                "bedrock:at": "./t:top",
                "bedrock:decode": "number",
            },
            "description": {
                "type": ["string", "null"],
                "bedrock:at": "./t:description",
                "bedrock:decode": "text",
            },
        },
        "required": ["top", "description"],
        "additionalProperties": False,
        "bedrock:at": "./t:layer",
    }


def test_an_object_names_its_xsd_type_the_same_wherever_it_occurs():
    schema = object_schema(
        root(
            """
            <xs:element name="layer" type="t:Layer"/>
            <xs:element name="lens" type="t:Layer"/>
            <xs:element name="note">
              <xs:complexType><xs:sequence>
                <xs:element name="text" type="xs:string"/>
              </xs:sequence></xs:complexType>
            </xs:element>""",
            types=LAYER,
        ),
        "Root",
    )
    properties = schema["properties"]
    assert (
        properties["layer"]["bedrock:type"]
        == properties["lens"]["bedrock:type"]
        == "t:Layer"
    )
    # an anonymous type has no name to give
    assert "bedrock:type" not in properties["note"]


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
    assert layer["bedrock:each"] == "./t:layer"
    assert layer["minItems"] == 1
    assert "maxItems" not in layer
    assert layer["items"]["type"] == "object"
    assert "bedrock:at" not in layer["items"]
    assert schema["properties"]["remark"] == {
        "type": "array",
        "bedrock:each": "./t:remark",
        "items": {"type": "string", "bedrock:decode": "text"},
        "maxItems": 3,
    }


def test_a_nillable_repeating_element_sets_no_minimum():
    """O&M's `sampledFeature` is 1..unbounded but nillable, and CPTs send one nil
    occurrence: it holds no item, so the array may be empty."""
    schema = object_schema(
        root(
            """
            <xs:element name="feature" type="xs:string" maxOccurs="unbounded" nillable="true"/>
            <xs:element name="layer" type="xs:string" maxOccurs="unbounded"/>
            """
        ),
        "Root",
    )

    assert "minItems" not in schema["properties"]["feature"]
    assert schema["properties"]["feature"]["items"]["type"] == ["string", "null"]
    assert schema["properties"]["layer"]["minItems"] == 1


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

    properties = schema["properties"]
    # A choice's elements may each be absent: they can be null.
    assert {key: properties[key]["type"] for key in "abc"} == {
        "a": "string",
        "b": ["string", "null"],
        "c": ["string", "null"],
    }
    assert properties["d"]["minItems"] == 1


def test_the_elements_of_an_optional_content_model_can_be_null():
    """GML declares every property type's content `<xs:sequence minOccurs="0">`."""
    schema = object_schema(
        root(
            """
            <xs:element name="survey">
              <xs:complexType><xs:sequence minOccurs="0">
                <xs:element name="date" type="xs:date"/>
                <xs:element name="depth" type="xs:decimal"/>
              </xs:sequence></xs:complexType>
            </xs:element>"""
        ),
        "Root",
    )

    survey = schema["properties"]["survey"]["properties"]
    assert survey["date"]["type"] == ["string", "null"]
    assert survey["depth"]["type"] == ["number", "null"]


def test_a_repeating_group_multiplies_the_occurs_of_its_elements():
    schema = object_schema(
        root(
            """
            <xs:sequence maxOccurs="3">
              <xs:element name="remark" type="xs:string" maxOccurs="2"/>
            </xs:sequence>"""
        ),
        "Root",
    )

    remark = schema["properties"]["remark"]
    assert remark["minItems"] == 1
    assert remark["maxItems"] == 6


def test_an_extension_has_its_base_type_object_properties_first():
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


def test_an_element_that_can_hold_nothing_is_not_an_object_property():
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


def test_an_object_whose_content_is_a_choice_says_so():
    schema = object_schema(
        root(
            """
            <xs:element name="operator">
              <xs:complexType><xs:choice>
                <xs:element name="chamberOfCommerceNumber" type="xs:string"/>
                <xs:element name="europeanNumber" type="xs:string"/>
              </xs:choice></xs:complexType>
            </xs:element>
            <xs:element name="layer" type="t:Layer"/>""",
            types=LAYER,
        ),
        "Root",
    )
    properties = schema["properties"]
    assert properties["operator"]["bedrock:choice"] is True
    # each alternative can be absent
    assert properties["operator"]["properties"]["europeanNumber"]["type"] == [
        "string",
        "null",
    ]
    assert "bedrock:choice" not in properties["layer"]
