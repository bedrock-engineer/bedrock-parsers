"""GML's idioms: points, property elements that wrap an object, substitution
groups, references, and open (`xs:any`) content."""

import pytest
from bro_xml_schemagen import object_schema

from .xsd import gml_root

CRS = {
    "EPSG:28992": {"name": "RD", "pos": ["easting", "northing"]},
    "EPSG:4258": {"name": "ETRS89", "pos": ["latitude", "longitude"]},
}


def test_a_gml_point_is_a_location():
    schema = object_schema(
        gml_root('<xs:element name="location" type="gml:PointType"/>'), "Root", crs=CRS
    )

    assert schema["properties"]["location"] == {
        "$ref": "#/$defs/Location",
        "bedrock:at": "./t:location",
        "bedrock:decode": "gmlLocation",
    }
    assert schema["bedrock:crs"] == CRS
    assert schema["$defs"]["Location"]["properties"]["epsg"] == {
        "enum": ["EPSG:28992", "EPSG:4258"]
    }


def test_a_schema_with_a_location_needs_the_crss_it_can_be_in():
    with pytest.raises(ValueError, match="needs the CRSs"):
        object_schema(
            gml_root('<xs:element name="location" type="gml:PointType"/>'), "Root"
        )


def test_a_point_property_is_a_location_read_from_the_property():
    schema = object_schema(
        gml_root('<xs:element name="where" type="gml:PointPropertyType"/>'),
        "Root",
        crs=CRS,
    )

    assert schema["properties"]["where"]["bedrock:decode"] == "gmlLocation"
    assert schema["properties"]["where"]["bedrock:at"] == "./t:where"


def test_a_bare_point_property_is_a_location_read_from_the_property():
    """BRO's GML profile declares `gml:PointPropertyType` without the association
    attributes, so only its shape says it holds a point."""
    schema = object_schema(
        gml_root(
            '<xs:element name="where" type="t:BarePointProperty"/>',
            types="""
            <xs:complexType name="BarePointProperty">
              <xs:sequence><xs:element ref="gml:Point"/></xs:sequence>
            </xs:complexType>""",
        ),
        "Root",
        crs=CRS,
    )

    assert schema["properties"]["where"]["bedrock:decode"] == "gmlLocation"
    assert schema["properties"]["where"]["bedrock:at"] == "./t:where"


def test_an_object_whose_only_object_property_is_a_location_stays_an_object():
    schema = object_schema(
        gml_root(
            '<xs:element name="site" type="t:Site"/>',
            types="""
            <xs:complexType name="Site">
              <xs:sequence><xs:element name="location" type="gml:PointType"/></xs:sequence>
            </xs:complexType>""",
        ),
        "Root",
        crs=CRS,
    )

    site = schema["properties"]["site"]
    assert site["properties"]["location"]["bedrock:decode"] == "gmlLocation"


def test_a_property_element_is_read_as_the_object_it_wraps():
    schema = object_schema(
        gml_root('<xs:element name="resultTime" type="gml:TimeInstantPropertyType"/>'),
        "Root",
        crs=CRS,
    )

    result_time = schema["properties"]["resultTime"]
    assert result_time["bedrock:at"] == "./t:resultTime/gml:TimeInstant"
    assert result_time["properties"] == {
        "timePosition": {
            "type": "string",
            "format": "date-time",
            "bedrock:at": "./gml:timePosition",
            "bedrock:decode": "dateTime",
        }
    }


def test_a_wrapper_without_attributes_around_one_global_object_is_a_property():
    """BRO's WaterML profile drops the association attributes (`wml2:point` holds a
    `wml2:MeasurementTVP`), but the wrapper still holds its object by `ref`."""
    schema = object_schema(
        gml_root(
            """
            <xs:element name="point" maxOccurs="unbounded">
              <xs:complexType><xs:sequence><xs:element ref="t:Pair"/></xs:sequence></xs:complexType>
            </xs:element>""",
            types="""
            <xs:element name="Pair">
              <xs:complexType><xs:sequence>
                <xs:element name="time" type="xs:string"/>
                <xs:element name="value" type="xs:decimal"/>
              </xs:sequence></xs:complexType>
            </xs:element>""",
        ),
        "Root",
        crs=CRS,
    )

    point = schema["properties"]["point"]
    assert point["bedrock:each"] == "./t:point/t:Pair"
    assert list(point["items"]["properties"]) == ["time", "value"]


def test_an_element_holding_one_local_object_keeps_its_level():
    schema = object_schema(
        gml_root(
            """
            <xs:element name="site">
              <xs:complexType><xs:sequence>
                <xs:element name="well">
                  <xs:complexType><xs:sequence><xs:element name="depth" type="xs:decimal"/></xs:sequence></xs:complexType>
                </xs:element>
              </xs:sequence></xs:complexType>
            </xs:element>"""
        ),
        "Root",
        crs=CRS,
    )

    site = schema["properties"]["site"]
    assert list(site["properties"]) == ["well"]
    assert list(site["properties"]["well"]["properties"]) == ["depth"]


def test_an_abstract_element_is_each_element_that_may_stand_in_for_it():
    schema = object_schema(
        gml_root(
            '<xs:element name="phenomenonTime" type="gml:TimeObjectPropertyType"/>'
        ),
        "Root",
        crs=CRS,
    )

    phenomenon_time = schema["properties"]["phenomenonTime"]
    assert phenomenon_time["bedrock:at"] == "./t:phenomenonTime"
    assert list(phenomenon_time["properties"]) == ["timeInstant", "timePeriod"]
    assert (
        phenomenon_time["properties"]["timeInstant"]["bedrock:at"]
        == "./gml:TimeInstant"
    )
    # Only one of the elements that may stand in is there: each can be null.
    assert phenomenon_time["properties"]["timeInstant"]["type"] == ["object", "null"]
    assert list(phenomenon_time["properties"]["timePeriod"]["properties"]) == [
        "beginPosition",
        "endPosition",
    ]


def test_the_elements_standing_in_for_an_abstract_member_stand_in_for_its_head():
    schema = object_schema(
        gml_root(
            """
            <xs:element name="info">
              <xs:complexType><xs:sequence><xs:element ref="t:AbstractInfo"/></xs:sequence></xs:complexType>
            </xs:element>""",
            types="""
            <xs:complexType name="InfoType">
              <xs:sequence><xs:element name="text" type="xs:string"/></xs:sequence>
            </xs:complexType>
            <xs:element name="AbstractInfo" type="t:InfoType" abstract="true"/>
            <xs:element name="AbstractNote" type="t:InfoType" abstract="true" substitutionGroup="t:AbstractInfo"/>
            <xs:element name="Note" type="t:InfoType" substitutionGroup="t:AbstractNote"/>
            <xs:element name="Memo" type="t:InfoType" substitutionGroup="t:AbstractInfo"/>""",
        ),
        "Root",
        crs=CRS,
    )

    info = schema["properties"]["info"]["properties"]
    assert list(info) == ["memo", "note"]
    assert info["note"]["bedrock:at"] == "./t:Note"


def test_a_reference_or_a_property_of_an_abstract_feature_is_its_link():
    schema = object_schema(
        gml_root(
            """
            <xs:element name="observedProperty" type="gml:ReferenceType" nillable="true"/>
            <xs:element name="featureOfInterest" type="gml:FeaturePropertyType"/>
            """
        ),
        "Root",
        crs=CRS,
    )

    assert schema["properties"]["observedProperty"] == {
        "type": ["string", "null"],
        "bedrock:at": "./t:observedProperty/@xlink:href",
        "bedrock:decode": "text",
    }
    assert (
        schema["properties"]["featureOfInterest"]["bedrock:at"]
        == "./t:featureOfInterest/@xlink:href"
    )


def test_an_abstract_element_nothing_stands_in_for_is_read_as_its_text():
    schema = object_schema(
        gml_root(
            '<xs:element name="info" type="t:InfoPropertyType"/>',
            types="""
            <xs:element name="AbstractInfo" type="gml:AbstractGMLType" abstract="true"/>
            <xs:complexType name="InfoPropertyType">
              <xs:sequence><xs:element ref="t:AbstractInfo"/></xs:sequence>
              <xs:attribute name="nilReason" type="xs:string"/>
            </xs:complexType>""",
        ),
        "Root",
        crs=CRS,
    )

    assert schema["properties"]["info"]["bedrock:decode"] == "text"
    assert schema["properties"]["info"]["bedrock:at"] == "./t:info"


def test_an_element_of_a_type_it_is_nested_in_is_read_as_its_text():
    schema = object_schema(
        gml_root(
            '<xs:element name="part" type="t:Part"/>',
            types="""
            <xs:complexType name="Part">
              <xs:sequence>
                <xs:element name="name" type="xs:string"/>
                <xs:element name="part" type="t:Part" minOccurs="0"/>
              </xs:sequence>
            </xs:complexType>""",
        ),
        "Root",
        crs=CRS,
    )

    inner = schema["properties"]["part"]["properties"]["part"]
    assert inner["bedrock:decode"] == "text"
    assert inner["bedrock:at"] == "./t:part"


def test_open_content_is_read_as_its_text():
    schema = object_schema(
        gml_root('<xs:element name="result" type="xs:anyType"/>'), "Root", crs=CRS
    )

    assert schema["properties"]["result"] == {
        "type": "string",
        "bedrock:at": "./t:result",
        "bedrock:decode": "text",
    }
