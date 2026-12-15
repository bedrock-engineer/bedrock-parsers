"""The parser against small hand-written object schemas: the format version,
missing fields, reading an attribute such as `gml:id`, and locations."""

import pytest
from bro_xml_parser import NotTheRegistrationObject, Parser
from bro_xml_parser.parser import epsg

NS = "urn:test"
GML = "http://www.opengis.net/gml/3.2"


def schema(properties: dict, *, version: str = "2.0") -> dict:
    return {
        "bro:format": version,
        "bro:namespaces": {"t": NS, "gml": GML},
        "type": "object",
        "properties": properties,
    }


def text(at: str, **keywords) -> dict:
    return {"bro:at": at, "bro:decode": "text", **keywords}


def document(body: str) -> bytes:
    return f"""<dispatchDocument xmlns:t="{NS}" xmlns:gml="{GML}">
      <t:Root>{body}</t:Root>
    </dispatchDocument>""".encode()


def test_a_schema_of_another_major_format_is_refused():
    with pytest.raises(ValueError, match="format 1.0"):
        Parser(schema({}, version="1.0"))


def test_a_schema_without_a_format_is_refused():
    with pytest.raises(ValueError, match="format unknown"):
        Parser({"bro:namespaces": {}, "properties": {}})


def test_a_newer_minor_format_is_read():
    Parser(schema({}, version="2.7"))


def test_a_document_that_holds_no_registration_object_is_refused():
    deregistered = b"""<dispatchDocument xmlns:brocom="urn:brocom">
      <brocom:BRO_DO><brocom:broId>CPT1</brocom:broId></brocom:BRO_DO>
    </dispatchDocument>"""
    parser = Parser(
        {**schema({}), "bro:source": {"registrationObjects": ["Root", "Root_DP"]}}
    )
    with pytest.raises(
        NotTheRegistrationObject, match="holds BRO_DO, not Root or Root_DP"
    ):
        parser.parse(deregistered)
    parser.parse(document(""))


@pytest.mark.parametrize("element", ["Root", "Root_DP"])
def test_the_object_says_which_registration_object_was_read(element):
    parser = Parser(
        {
            **schema({"registrationObject": {"bro:decode": "elementName"}}),
            "bro:source": {"registrationObjects": ["Root", "Root_DP"]},
        }
    )
    xml = document("").replace(b"t:Root", f"t:{element}".encode())

    assert parser.parse(xml) == {"registrationObject": element, "warnings": []}


def test_a_missing_optional_field_is_null():
    parsed = Parser(schema({"name": text("./t:name")})).parse(document(""))

    assert parsed == {"name": None, "warnings": []}


def test_a_missing_object_is_null():
    layer = {"bro:at": "./t:layer", "properties": {"top": text("./t:top")}}
    parsed = Parser(schema({"layer": layer})).parse(document(""))

    assert parsed["layer"] is None


def test_a_nil_object_is_null_like_a_missing_one():
    layer = {"bro:at": "./t:layer", "properties": {"top": text("./t:top")}}
    nil = '<t:layer xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:nil="true"/>'
    parsed = Parser(schema({"layer": layer})).parse(document(nil))

    assert parsed["layer"] is None


def test_an_object_has_every_key_even_when_its_fields_are_missing():
    layer = {"bro:at": "./t:layer", "properties": {"top": text("./t:top")}}
    parsed = Parser(schema({"layer": layer})).parse(document("<t:layer/>"))

    assert parsed["layer"] == {"top": None}


def test_an_id_is_read_from_the_gml_id_attribute():
    layer = {
        "bro:at": "./t:layer",
        "properties": {"id": text("./@gml:id"), "top": text("./t:top")},
    }
    parsed = Parser(schema({"layer": layer})).parse(
        document('<t:layer gml:id="obs_1"><t:top>2</t:top></t:layer>')
    )

    assert parsed["layer"] == {"id": "obs_1", "top": "2"}


CRS = {
    "EPSG:28992": {"name": "RD", "pos": ["easting", "northing"]},
    "EPSG:4258": {"name": "ETRS89", "pos": ["latitude", "longitude"]},
}


def location(srs_name: str, pos: str) -> dict:
    parser = Parser(
        {
            **schema({"where": {"bro:at": "./t:where", "bro:decode": "gmlLocation"}}),
            "bro:crs": CRS,
        }
    )
    return parser.parse(
        document(f'<t:where srsName="{srs_name}"><gml:pos>{pos}</gml:pos></t:where>')
    )


@pytest.mark.parametrize(
    "srs_name, code",
    [
        ("urn:ogc:def:crs:EPSG::28992", "EPSG:28992"),
        ("urn:ogc:def:crs:EPSG:9.9.1:28992", "EPSG:28992"),
        ("http://www.opengis.net/def/crs/EPSG/0/28992", "EPSG:28992"),
        ("https://www.opengis.net/def/crs/EPSG/0/4258", "EPSG:4258"),
        ("EPSG:28992", None),
        ("urn:ogc:def:crs:OGC:1.3:CRS84", None),
        ("http://example.org/def/crs/EPSG/0/28992", None),
        ("urn:ogc:def:crs:EPSG::28992:extra", None),
    ],
)
def test_a_crs_is_read_from_its_ogc_urn_or_url(srs_name, code):
    assert epsg(srs_name) == code


def test_a_location_has_x_east_whatever_its_crs_axis_order():
    rd = location("urn:ogc:def:crs:EPSG::28992", "155000 463000")
    etrs89 = location("http://www.opengis.net/def/crs/EPSG/0/4258", "52.15 5.38")

    assert rd["where"] == {"x": 155000.0, "y": 463000.0, "epsg": "EPSG:28992"}
    assert etrs89["where"] == {"x": 5.38, "y": 52.15, "epsg": "EPSG:4258"}


def test_a_location_in_a_crs_bro_does_not_allow_is_null_with_a_warning():
    parsed = location("urn:ogc:def:crs:EPSG::32631", "500000 5800000")

    assert parsed["where"] is None
    assert parsed["warnings"] == [
        'Location CRS "urn:ogc:def:crs:EPSG::32631" is not one BRO allows'
    ]
