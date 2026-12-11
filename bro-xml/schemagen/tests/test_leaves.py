"""Plain XSD leaves: an element with simple content is a leaf decoded by its type."""

from bro_xml_schemagen import object_schema

from .xsd import root


def test_the_root_is_an_object_that_names_its_namespaces():
    schema = object_schema(root('<xs:element name="name" type="xs:string"/>'), "Root")

    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["bro:namespaces"] == {"t": "urn:test"}
    assert schema["type"] == "object"
    assert schema["required"] == ["name"]
    assert schema["additionalProperties"] is False


def test_each_builtin_type_has_its_decode_and_cardinality():
    schema = object_schema(
        root(
            """
            <xs:element name="name" type="xs:string"/>
            <xs:element name="count" type="xs:nonNegativeInteger" minOccurs="0"/>
            <xs:element name="depth" type="xs:decimal"/>
            <xs:element name="ratio" type="xs:double" minOccurs="0"/>
            <xs:element name="done" type="xs:boolean"/>
            <xs:element name="day" type="xs:date"/>
            <xs:element name="moment" type="xs:dateTime" nillable="true"/>
            """
        ),
        "Root",
    )

    assert schema["properties"] == {
        "name": {
            "type": ["string", "null"],
            "bro:at": "./t:name",
            "bro:decode": "text",
            "bro:occurs": "1..1",
        },
        "count": {
            "type": ["integer", "null"],
            "bro:at": "./t:count",
            "bro:decode": "integer",
            "bro:occurs": "0..1",
        },
        "depth": {
            "type": ["number", "null"],
            "bro:at": "./t:depth",
            "bro:decode": "number",
            "bro:occurs": "1..1",
        },
        "ratio": {
            "type": ["number", "null"],
            "bro:at": "./t:ratio",
            "bro:decode": "number",
            "bro:occurs": "0..1",
        },
        "done": {
            "type": ["boolean", "null"],
            "bro:at": "./t:done",
            "bro:decode": "boolean",
            "bro:occurs": "1..1",
        },
        "day": {
            "type": ["string", "null"],
            "format": "bro-date",
            "bro:at": "./t:day",
            "bro:decode": "date",
            "bro:occurs": "1..1",
        },
        "moment": {
            "type": ["string", "null"],
            "format": "bro-date",
            "bro:at": "./t:moment",
            "bro:decode": "date",
            "bro:occurs": "1..1",
            "bro:nillable": True,
        },
    }


def test_a_restricted_simple_type_decodes_as_its_builtin_base():
    schema = object_schema(
        root(
            '<xs:element name="code" type="t:Code"/>',
            types="""
            <xs:simpleType name="Code">
              <xs:restriction base="xs:string"><xs:pattern value="[A-Z]{3}\\d+"/></xs:restriction>
            </xs:simpleType>""",
        ),
        "Root",
    )

    assert schema["properties"]["code"]["bro:decode"] == "text"
