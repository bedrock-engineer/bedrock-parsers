"""The supplement: what BRO publishes beside its XSD, by output object property path."""

import pytest
from bro_xml_schemagen import Supplement, object_schema

from .xsd import gml_root, root

LAYER = """
<xs:complexType name="Layer">
  <xs:sequence>
    <xs:element name="top" type="xs:decimal"/>
    <xs:element name="remark" type="xs:string" minOccurs="0"/>
  </xs:sequence>
</xs:complexType>"""


def supplemented(xsd, data: dict) -> dict:
    return object_schema(xsd, "Root", supplement=Supplement.from_json(data))


def cited(name: str, properties) -> dict:
    return {
        name: {"source": {"description": "a citation"}, "objectProperties": properties}
    }


def test_a_not_used_object_property_is_left_out():
    schema = supplemented(
        root('<xs:element name="layer" type="t:Layer"/>', types=LAYER),
        cited("notUsed", ["layer.remark"]),
    )

    assert list(schema["properties"]["layer"]["properties"]) == ["top"]


def test_an_element_reads_an_open_slot_as_the_element_named():
    schema = supplemented(
        gml_root(
            '<xs:element name="phenomenonTime" type="gml:TimeObjectPropertyType"/>'
        ),
        cited("elements", {"phenomenonTime": "gml:TimeInstant"}),
    )

    phenomenon_time = schema["properties"]["phenomenonTime"]
    assert phenomenon_time["bedrock:at"] == "./t:phenomenonTime/gml:TimeInstant"
    assert list(phenomenon_time["properties"]) == ["timePosition"]


def test_an_element_takes_the_alternative_as_walked_in_place():
    """In place the walk knows `t:Quality` is already above `quality`, so it stops
    there; a fresh walk of `t:Category` would go one level deeper."""
    schema = supplemented(
        root(
            '<xs:element name="qualifier" type="t:Quality"/>',
            types="""
            <xs:element name="Category">
              <xs:complexType><xs:sequence>
                <xs:element name="value" type="xs:string"/>
                <xs:element name="quality" type="t:Quality" minOccurs="0"/>
              </xs:sequence></xs:complexType>
            </xs:element>
            <xs:element name="Text" type="xs:string"/>
            <xs:complexType name="Quality">
              <xs:choice><xs:element ref="t:Category"/><xs:element ref="t:Text"/></xs:choice>
            </xs:complexType>""",
        ),
        cited("elements", {"qualifier": "t:Category"}),
    )

    qualifier = schema["properties"]["qualifier"]
    assert qualifier["bedrock:at"] == "./t:qualifier/t:Category"
    assert qualifier["properties"]["quality"]["bedrock:decode"] == "text"


def test_a_decode_types_an_untyped_leaf():
    schema = supplemented(
        root('<xs:element name="value" type="xs:anyType"/>'),
        cited("decodes", {"value": "integer"}),
    )

    assert schema["properties"]["value"]["bedrock:decode"] == "integer"
    assert schema["properties"]["value"]["type"] == "integer"


def test_an_id_reads_the_gml_id_first():
    schema = supplemented(
        gml_root('<xs:element name="resultTime" type="gml:TimeInstantPropertyType"/>'),
        cited("ids", ["resultTime"]),
    )

    result_time = schema["properties"]["resultTime"]
    assert list(result_time["properties"]) == ["id", "timePosition"]
    assert result_time["properties"]["id"]["bedrock:at"] == "./@gml:id"
    assert result_time["required"][0] == "id"


def test_a_required_object_property_can_not_be_null():
    schema = supplemented(
        root('<xs:element name="layer" type="t:Layer" minOccurs="0"/>', types=LAYER),
        cited("required", ["layer", "layer.remark"]),
    )

    layer = schema["properties"]["layer"]
    assert (layer["type"], layer["properties"]["remark"]["type"]) == (
        "object",
        "string",
    )


def test_an_object_property_that_the_xsd_requires_already_is_an_error():
    with pytest.raises(ValueError, match="layer.top: the XSD requires it already"):
        supplemented(
            root('<xs:element name="layer" type="t:Layer"/>', types=LAYER),
            cited("required", ["layer.top"]),
        )


def test_an_object_property_that_matches_no_object_property_is_an_error():
    with pytest.raises(ValueError, match="matches no object property: layer.bottom"):
        supplemented(
            root('<xs:element name="layer" type="t:Layer"/>', types=LAYER),
            cited("decodes", {"layer.bottom": "text"}),
        )


def test_a_not_used_object_property_that_matches_no_object_property_is_an_error():
    with pytest.raises(ValueError, match="matches no object property: layer.bottom"):
        supplemented(
            root('<xs:element name="layer" type="t:Layer"/>', types=LAYER),
            cited("notUsed", ["layer.bottom"]),
        )


def test_an_element_naming_no_global_element_is_an_error():
    with pytest.raises(ValueError, match="No global element gml:TimeMoment"):
        supplemented(
            gml_root(
                '<xs:element name="phenomenonTime" type="gml:TimeObjectPropertyType"/>'
            ),
            cited("elements", {"phenomenonTime": "gml:TimeMoment"}),
        )


def test_a_section_without_a_source_is_an_error():
    with pytest.raises(ValueError, match="decodes cites no source"):
        supplemented(
            root('<xs:element name="value" type="xs:anyType"/>'),
            {"decodes": {"objectProperties": {"value": "integer"}}},
        )
    with pytest.raises(ValueError, match="decodes cites no source"):
        supplemented(
            root('<xs:element name="value" type="xs:anyType"/>'),
            {
                "decodes": {
                    "source": "a bare string",
                    "objectProperties": {"value": "integer"},
                }
            },
        )
