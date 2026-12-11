"""A measure: a number with a `uom` attribute, as GML's `MeasureType`."""

from bro_xml_schemagen import object_schema

from .xsd import root

MEASURES = """
<xs:complexType name="Measure">
  <xs:simpleContent>
    <xs:extension base="xs:double"><xs:attribute name="uom" type="xs:string" use="required"/></xs:extension>
  </xs:simpleContent>
</xs:complexType>
<xs:complexType name="Depth">
  <xs:simpleContent>
    <xs:restriction base="t:Measure"><xs:attribute name="uom" type="xs:string" use="required" fixed="m"/></xs:restriction>
  </xs:simpleContent>
</xs:complexType>"""


def test_a_measure_whose_unit_is_fixed_is_a_quantity_in_that_unit():
    schema = object_schema(
        root(
            '<xs:element name="depth" type="t:Depth" nillable="true"/>', types=MEASURES
        ),
        "Root",
    )

    assert schema["properties"]["depth"] == {
        "type": ["number", "null"],
        "bro:at": "./t:depth",
        "bro:decode": "quantity",
        "bro:unit": "m",
        "bro:occurs": "1..1",
        "bro:nillable": True,
    }


def test_a_measure_with_an_open_unit_carries_its_unit_in_the_value():
    schema = object_schema(
        root('<xs:element name="value" type="t:Measure"/>', types=MEASURES), "Root"
    )

    assert schema["properties"]["value"]["anyOf"] == [
        {"$ref": "#/$defs/Measure"},
        {"type": "null"},
    ]
    assert schema["properties"]["value"]["bro:decode"] == "measure"
    assert "Measure" in schema["$defs"]
