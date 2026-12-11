"""What emit adds beyond the element tree: the format version, the XSD
documentation, and errors where two things would get the same name."""

import pytest
from bro_xml_schemagen import FORMAT, object_schema

from .xsd import root, xsd


def documented(text: str) -> str:
    return f"""
    <xs:element name="depth" type="xs:decimal">
      <xs:annotation><xs:documentation>{text}</xs:documentation></xs:annotation>
    </xs:element>"""


def test_the_root_names_the_format_version():
    schema = object_schema(root('<xs:element name="name" type="xs:string"/>'), "Root")

    assert schema["bro:format"] == FORMAT


def test_a_bro_definition_is_the_description_and_its_explanation_bro_explanation():
    schema = object_schema(
        root(
            documented(
                """Definition: The depth of the
                layer. Explanation: Measured from the surface."""
            )
        ),
        "Root",
    )

    depth = schema["properties"]["depth"]
    assert depth["description"] == "The depth of the layer."
    assert depth["bro:explanation"] == "Measured from the surface."


def test_other_documentation_is_the_description_whole():
    schema = object_schema(root(documented("How deep it is.")), "Root")

    assert schema["properties"]["depth"]["description"] == "How deep it is."
    assert "bro:explanation" not in schema["properties"]["depth"]


def test_two_fields_with_the_same_name_are_an_error():
    other = "urn:other"
    main = xsd(
        """
  <xs:element name="Root">
    <xs:complexType><xs:sequence>
      <xs:element name="depth" type="xs:decimal"/>
      <xs:element ref="o:depth"/>
    </xs:sequence></xs:complexType>
  </xs:element>""",
        imports=f'<xs:import namespace="{other}"/>',
        namespaces=f'xmlns:o="{other}"',
    )
    other_xsd = f"""<?xml version="1.0" encoding="UTF-8"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" targetNamespace="{other}"
    elementFormDefault="qualified">
  <xs:element name="depth" type="xs:string"/>
</xs:schema>"""

    with pytest.raises(ValueError, match="two fields are named depth"):
        object_schema([main, other_xsd], "Root")


def test_an_element_used_by_ref_has_the_global_elements_documentation():
    schema = object_schema(
        xsd(
            """
  <xs:element name="depth" type="xs:decimal">
    <xs:annotation><xs:documentation>How deep it is.</xs:documentation></xs:annotation>
  </xs:element>
  <xs:element name="Root">
    <xs:complexType><xs:sequence><xs:element ref="t:depth"/></xs:sequence></xs:complexType>
  </xs:element>"""
        ),
        "Root",
    )

    assert schema["properties"]["depth"]["description"] == "How deep it is."
