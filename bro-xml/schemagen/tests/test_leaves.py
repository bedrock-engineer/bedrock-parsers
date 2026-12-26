"""Plain XSD leaves: an element with simple content is a leaf decoded by its type."""

from bro_xml_schemagen import object_schema

from .xsd import root


def test_the_root_is_an_object_that_names_its_namespaces():
    schema = object_schema(root('<xs:element name="name" type="xs:string"/>'), "Root")

    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["bedrock:namespaces"] == {"t": "urn:test"}
    assert schema["type"] == "object"
    assert schema["required"] == ["name"]
    assert schema["additionalProperties"] is False


def test_each_builtin_type_has_its_decode_and_is_null_only_when_it_may_be_missing():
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
        "name": {"type": "string", "bedrock:at": "./t:name", "bedrock:decode": "text"},
        "count": {
            "type": ["integer", "null"],
            "bedrock:at": "./t:count",
            "bedrock:decode": "integer",
        },
        "depth": {
            "type": "number",
            "bedrock:at": "./t:depth",
            "bedrock:decode": "number",
        },
        "ratio": {
            "type": ["number", "null"],
            "bedrock:at": "./t:ratio",
            "bedrock:decode": "number",
        },
        "done": {
            "type": "boolean",
            "bedrock:at": "./t:done",
            "bedrock:decode": "boolean",
        },
        "day": {
            "type": "string",
            "format": "date",
            "bedrock:at": "./t:day",
            "bedrock:decode": "date",
        },
        "moment": {
            "type": ["string", "null"],
            "format": "date-time",
            "bedrock:at": "./t:moment",
            "bedrock:decode": "dateTime",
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

    assert schema["properties"]["code"]["bedrock:decode"] == "text"
