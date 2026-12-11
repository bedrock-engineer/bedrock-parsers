"""GML's idioms: points, property elements that wrap an object, substitution
groups, references, and open (`xs:any`) content."""

from bro_xml_schemagen import object_schema

from .xsd import gml_root


def test_a_gml_point_is_a_location():
    schema = object_schema(
        gml_root('<xs:element name="location" type="gml:PointType"/>'), "Root"
    )

    assert schema["properties"]["location"] == {
        "anyOf": [{"$ref": "#/$defs/Location"}, {"type": "null"}],
        "bro:at": "./t:location",
        "bro:decode": "gmlLocation",
        "bro:occurs": "1..1",
    }
    assert schema["bro:latitudeFirst"] == ["EPSG:4258", "EPSG:4326", "EPSG:4289"]


def test_a_point_property_is_a_location_read_from_the_property():
    schema = object_schema(
        gml_root('<xs:element name="where" type="gml:PointPropertyType"/>'), "Root"
    )

    assert schema["properties"]["where"]["bro:decode"] == "gmlLocation"
    assert schema["properties"]["where"]["bro:at"] == "./t:where"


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
    )

    assert schema["properties"]["where"]["bro:decode"] == "gmlLocation"
    assert schema["properties"]["where"]["bro:at"] == "./t:where"


def test_an_object_whose_only_field_is_a_location_stays_an_object():
    schema = object_schema(
        gml_root(
            '<xs:element name="site" type="t:Site"/>',
            types="""
            <xs:complexType name="Site">
              <xs:sequence><xs:element name="location" type="gml:PointType"/></xs:sequence>
            </xs:complexType>""",
        ),
        "Root",
    )

    site = schema["properties"]["site"]
    assert site["properties"]["location"]["bro:decode"] == "gmlLocation"


def test_a_property_element_is_read_as_the_object_it_wraps():
    schema = object_schema(
        gml_root('<xs:element name="resultTime" type="gml:TimeInstantPropertyType"/>'),
        "Root",
    )

    result_time = schema["properties"]["resultTime"]
    assert result_time["bro:at"] == "./t:resultTime/gml:TimeInstant"
    assert result_time["properties"] == {
        "timePosition": {
            "type": ["string", "null"],
            "format": "bro-date",
            "bro:at": "./gml:timePosition",
            "bro:decode": "date",
            "bro:occurs": "1..1",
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
    )

    point = schema["properties"]["point"]
    assert point["bro:each"] == "./t:point/t:Pair"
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
    )

    phenomenon_time = schema["properties"]["phenomenonTime"]
    assert phenomenon_time["bro:at"] == "./t:phenomenonTime"
    assert list(phenomenon_time["properties"]) == ["timeInstant", "timePeriod"]
    assert phenomenon_time["properties"]["timeInstant"]["bro:at"] == "./gml:TimeInstant"
    assert phenomenon_time["properties"]["timeInstant"]["bro:occurs"] == "0..1"
    assert list(phenomenon_time["properties"]["timePeriod"]["properties"]) == [
        "beginPosition",
        "endPosition",
    ]


def test_a_reference_or_a_property_of_an_abstract_feature_is_its_link():
    schema = object_schema(
        gml_root(
            """
            <xs:element name="observedProperty" type="gml:ReferenceType" nillable="true"/>
            <xs:element name="featureOfInterest" type="gml:FeaturePropertyType"/>
            """
        ),
        "Root",
    )

    assert schema["properties"]["observedProperty"] == {
        "type": ["string", "null"],
        "bro:at": "./t:observedProperty/@xlink:href",
        "bro:decode": "text",
        "bro:occurs": "1..1",
        "bro:nillable": True,
    }
    assert (
        schema["properties"]["featureOfInterest"]["bro:at"]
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
    )

    assert schema["properties"]["info"]["bro:decode"] == "text"
    assert schema["properties"]["info"]["bro:at"] == "./t:info"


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
    )

    inner = schema["properties"]["part"]["properties"]["part"]
    assert inner["bro:decode"] == "text"
    assert inner["bro:at"] == "./t:part"


def test_open_content_is_read_as_its_text():
    schema = object_schema(
        gml_root('<xs:element name="result" type="xs:anyType"/>'), "Root"
    )

    assert schema["properties"]["result"] == {
        "type": ["string", "null"],
        "bro:at": "./t:result",
        "bro:decode": "text",
        "bro:occurs": "1..1",
    }
