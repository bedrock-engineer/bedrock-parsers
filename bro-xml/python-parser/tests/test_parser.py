"""The parser against small hand-written object schemas: the format version,
missing and required object properties, reading an attribute such as `gml:id`, locations, and what it warns about."""

import pytest
from bro_xml_parser import (
    NotTheRegistrationObject,
    Parsed,
    Parser,
    RejectedRequest,
    RequiredValueMissing,
)
from bro_xml_parser.parser import decode_rows, epsg

NS = "urn:test"
GML = "http://www.opengis.net/gml/3.2"


def schema(properties: dict, *, version: str = "3.0") -> dict:
    return {
        "bedrock:format": version,
        "bedrock:namespaces": {"t": NS, "gml": GML},
        "type": "object",
        "properties": properties,
    }


def text(at: str, **keywords) -> dict:
    """A text that can be null."""
    return {
        "type": ["string", "null"],
        "bedrock:at": at,
        "bedrock:decode": "text",
        **keywords,
    }


LAYER = {
    "type": ["object", "null"],
    "bedrock:at": "./t:layer",
    "properties": {"top": text("./t:top")},
}


def document(body: str) -> bytes:
    return f"""<dispatchDocument xmlns:t="{NS}" xmlns:gml="{GML}">
      <t:Root>{body}</t:Root>
    </dispatchDocument>""".encode()


def test_a_schema_of_another_major_format_is_refused():
    with pytest.raises(ValueError, match="format 1.0"):
        Parser(schema({}, version="1.0"))


def test_a_schema_without_a_format_is_refused():
    with pytest.raises(ValueError, match="format unknown"):
        Parser({"bedrock:namespaces": {}, "properties": {}})


def test_a_newer_minor_format_is_read():
    Parser(schema({}, version="3.7"))


def test_a_document_that_holds_no_registration_object_is_refused():
    deregistered = b"""<dispatchDocument xmlns:brocom="urn:brocom">
      <brocom:BRO_DO><brocom:broId>CPT1</brocom:broId></brocom:BRO_DO>
    </dispatchDocument>"""
    parser = Parser({**schema({}), "bro:registrationObjects": ["Root", "Root_DP"]})
    with pytest.raises(
        NotTheRegistrationObject, match="holds BRO_DO, not Root or Root_DP"
    ):
        parser.parse(deregistered)
    parser.parse(document(""))


def test_a_rejection_by_bro_is_refused_with_its_reason():
    rejection = b"""<dispatchDataResponse xmlns="http://www.broservices.nl/xsd/dscpt/1.1"
        xmlns:brocom="http://www.broservices.nl/xsd/brocommon/3">
      <brocom:responseType>rejection</brocom:responseType>
      <brocom:requestReference>-</brocom:requestReference>
      <brocom:rejectionReason>Registratieobject CPT999999999999 bestaat niet.</brocom:rejectionReason>
    </dispatchDataResponse>"""
    with pytest.raises(
        RejectedRequest, match="BRO rejected the request: Registratieobject"
    ) as error:
        Parser(schema({})).parse(rejection)
    assert error.value.reason == "Registratieobject CPT999999999999 bestaat niet."
    assert error.value.errors == []


def test_a_rejection_says_each_error_in_the_request_in_order():
    rejection = b"""<dispatchCharacteristicsResponse
        xmlns="http://www.broservices.nl/xsd/dscpt/1.1"
        xmlns:brocom="http://www.broservices.nl/xsd/brocommon/3">
      <brocom:responseType>rejection</brocom:responseType>
      <brocom:rejectionReason>Er zijn fouten geconstateerd.</brocom:rejectionReason>
      <brocom:criterionError>
        <brocom:sequenceNumber>0</brocom:sequenceNumber>
        <brocom:specification>Begin mag niet na eind liggen.</brocom:specification>
      </brocom:criterionError>
      <brocom:criterionError>
        <brocom:sequenceNumber>1</brocom:sequenceNumber>
        <brocom:specification>Straal mag niet groter zijn dan 10.</brocom:specification>
      </brocom:criterionError>
    </dispatchCharacteristicsResponse>"""
    with pytest.raises(RejectedRequest) as error:
        Parser(schema({})).parse(rejection)
    assert error.value.reason == "Er zijn fouten geconstateerd."
    assert error.value.errors == [
        "Begin mag niet na eind liggen.",
        "Straal mag niet groter zijn dan 10.",
    ]
    assert str(error.value) == (
        "BRO rejected the request: Er zijn fouten geconstateerd. "
        "Begin mag niet na eind liggen.; Straal mag niet groter zijn dan 10."
    )


@pytest.mark.parametrize("element", ["Root", "Root_DP"])
def test_the_object_says_which_registration_object_was_read(element):
    parser = Parser(
        {
            **schema({"registrationObject": {"bedrock:decode": "elementName"}}),
            "bro:registrationObjects": ["Root", "Root_DP"],
        }
    )
    xml = document("").replace(b"t:Root", f"t:{element}".encode())

    assert parser.parse(xml) == Parsed({"registrationObject": element}, [])


def test_a_missing_optional_object_property_is_null():
    parsed = Parser(schema({"name": text("./t:name")})).parse(document(""))

    assert parsed == Parsed({"name": None}, [])


def test_a_missing_object_is_null():
    layer = LAYER
    parsed = Parser(schema({"layer": layer})).parse(document(""))

    assert parsed.object["layer"] is None


def test_a_nil_object_is_null_like_a_missing_one():
    layer = LAYER
    nil = '<t:layer xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:nil="true"/>'
    parsed = Parser(schema({"layer": layer})).parse(document(nil))

    assert parsed.object["layer"] is None


def test_an_object_has_every_key_even_when_its_object_properties_are_missing():
    layer = LAYER
    parsed = Parser(schema({"layer": layer})).parse(document("<t:layer/>"))

    assert parsed.object["layer"] == {"top": None}


def required(at: str, decode: str = "text") -> dict:
    return {"type": "string", "bedrock:at": at, "bedrock:decode": decode}


def refused(properties: dict, body: str) -> RequiredValueMissing:
    with pytest.raises(RequiredValueMissing) as error:
        Parser(schema(properties)).parse(document(body))
    return error.value


@pytest.mark.parametrize("body", ["", "<t:name/>"])
def test_a_file_without_a_required_value_is_refused(body):
    error = refused({"name": required("./t:name"), "note": text("./t:note")}, body)

    assert str(error) == "Required value missing: name"


def test_a_required_value_that_can_not_be_read_is_missing_and_says_why():
    day = required("./t:day", "date")
    error = refused({"day": day}, "<t:day>late</t:day>")

    assert error.missing == ["day"]
    assert error.warnings == ['Failed to parse date value: "late" at day']


def test_a_required_object_that_is_missing_is_named_once_without_its_object_properties():
    top = {"top": required("./t:top")}
    layer = {"type": "object", "bedrock:at": "./t:layer", "properties": top}

    assert refused({"layer": layer}, "").missing == ["layer"]
    assert refused({"layer": layer}, "<t:layer/>").missing == ["layer/top"]
    # an object that may be missing still has to be complete when it is there
    optional = {**layer, "type": ["object", "null"]}
    assert Parser(schema({"layer": optional})).parse(document("")).object == {
        "layer": None
    }
    assert refused({"layer": optional}, "<t:layer/>").missing == ["layer/top"]


def test_a_required_value_missing_in_many_elements_is_named_once():
    layers = {
        "type": "array",
        "bedrock:each": "./t:layer",
        "minItems": 1,
        "items": {"type": "object", "properties": {"top": required("./t:top")}},
    }

    body = "<t:layer><t:top>1</t:top></t:layer><t:layer/><t:layer/>"
    assert refused({"layers": layers}, body).missing == ["layer[2]/top (2 times)"]
    # a list that needs at least one item
    assert refused({"layers": layers}, "").missing == ["layers"]


def test_an_id_is_read_from_the_gml_id_attribute():
    layer = {
        "bedrock:at": "./t:layer",
        "properties": {"id": text("./@gml:id"), "top": text("./t:top")},
    }
    parsed = Parser(schema({"layer": layer})).parse(
        document('<t:layer gml:id="obs_1"><t:top>2</t:top></t:layer>')
    )

    assert parsed.object["layer"] == {"id": "obs_1", "top": "2"}


def test_a_list_can_be_read_from_attributes():
    ids = {
        "type": "array",
        "bedrock:each": "./t:layer/@gml:id",
        "items": {"type": ["string", "null"], "bedrock:decode": "text"},
    }
    body = '<t:layer gml:id="a"/><t:layer/><t:layer gml:id="b"/>'

    assert Parser(schema({"ids": ids})).parse(document(body)).object == {
        "ids": ["a", "b"]
    }


CRS = {
    "EPSG:28992": {"name": "RD", "pos": ["easting", "northing"]},
    "EPSG:4258": {"name": "ETRS89", "pos": ["latitude", "longitude"]},
}


def location(srs_name: str, pos: str) -> Parsed:
    return located(f'<t:where srsName="{srs_name}"><gml:pos>{pos}</gml:pos></t:where>')


def located(where: str) -> Parsed:
    parser = Parser(
        {
            **schema(
                {
                    "where": {
                        "type": ["object", "null"],
                        "bedrock:at": "./t:where",
                        "bedrock:decode": "gmlLocation",
                    }
                }
            ),
            "bedrock:crs": CRS,
        }
    )
    return parser.parse(document(where))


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

    assert rd.object["where"] == {"x": 155000.0, "y": 463000.0, "epsg": "EPSG:28992"}
    assert etrs89.object["where"] == {"x": 5.38, "y": 52.15, "epsg": "EPSG:4258"}


def test_a_location_in_a_crs_bro_does_not_allow_is_null_with_a_warning():
    parsed = location("urn:ogc:def:crs:EPSG::32631", "500000 5800000")

    assert parsed.object["where"] is None
    assert parsed.warnings == [
        'Location in a CRS that BRO does not allow: "urn:ogc:def:crs:EPSG::32631" at where'
    ]


@pytest.mark.parametrize(
    "pos, where, warning",
    [
        ("155000", None, 'Location that is not two coordinates: "155000" at where'),
        (
            "here there",
            None,
            'Location that is not two coordinates: "here there" at where',
        ),
        (
            "155000 463000 7.5",
            {"x": 155000.0, "y": 463000.0, "epsg": "EPSG:28992"},
            'Location of which only the first two coordinates were read: "155000 463000 7.5" at where',
        ),
    ],
)
def test_a_location_without_exactly_two_coordinates_warns(pos, where, warning):
    parsed = location("urn:ogc:def:crs:EPSG::28992", pos)

    assert parsed == Parsed({"where": where}, [warning])


@pytest.mark.parametrize("on", ["t:where", "gml:Point", "gml:pos"])
def test_a_srs_dimension_that_is_not_the_number_of_coordinates_warns(on):
    def element(name: str, inside: str, srs: bool = False) -> str:
        attributes = ' srsName="urn:ogc:def:crs:EPSG::28992"' if srs else ""
        if name == on:
            attributes += ' srsDimension="3"'
        return f"<{name}{attributes}>{inside}</{name}>"

    point = element("gml:Point", element("gml:pos", "155000 463000"), srs=True)
    parsed = located(element("t:where", point))

    warning = 'Location with srsDimension 3, but other coordinates: "155000 463000"'
    assert parsed == Parsed(
        {"where": {"x": 155000.0, "y": 463000.0, "epsg": "EPSG:28992"}},
        [f"{warning} at where"],
    )


def test_a_location_without_a_crs_warns():
    assert location("", "155000 463000") == Parsed(
        {"where": None}, ['Location without a srsName: "155000 463000" at where']
    )


@pytest.mark.parametrize("decode", ["boolean", "date"])
def test_a_value_of_another_type_is_null_with_a_warning(decode):
    parser = Parser(schema({"value": text("./t:value", **{"bedrock:decode": decode})}))

    assert parser.parse(document("<t:value>maybe</t:value>")) == Parsed(
        {"value": None}, [f'Failed to parse {decode} value: "maybe" at value']
    )
    assert parser.parse(document("<t:value/>")) == Parsed({"value": None}, [])


def test_only_the_schema_says_which_numbers_stand_for_no_value():
    """`bedrock:nil` does, and only CSV columns have it."""
    parser = Parser(
        schema({"depth": text("./t:depth", **{"bedrock:decode": "number"})})
    )

    assert parser.parse(document("<t:depth>-999999</t:depth>")) == Parsed(
        {"depth": -999999.0}, []
    )
    assert parser.parse(document("<t:depth>NaN</t:depth>")) == Parsed(
        {"depth": None}, ['Failed to parse float value: "NaN" at depth']
    )


DAY, MOMENT, PARTIAL = "date", "dateTime", "partialDate"


def read_date(decode: str, value: str) -> Parsed:
    keywords = {"bro:voidReason": "./t:voidReason"} if decode == PARTIAL else {}
    when = text("./t:when", **{"bedrock:decode": decode, **keywords})
    return Parser(schema({"when": when})).parse(document(f"<t:when>{value}</t:when>"))


@pytest.mark.parametrize(
    "decode, value",
    [
        (DAY, "2020-02-29"),
        (MOMENT, "2020-05-15T14:50:56+02:00"),
        (MOMENT, "2020-05-15T14:50:56.123Z"),
        (PARTIAL, "2020"),
        (PARTIAL, "2020-05"),
        (PARTIAL, "2020-05-15"),
    ],
)
def test_a_date_is_the_text_as_it_is(decode, value):
    assert read_date(decode, value) == Parsed({"when": value}, [])


@pytest.mark.parametrize(
    "decode, value, problem",
    [
        (DAY, "2020", "Failed to parse date value"),
        (DAY, "2019-02-29", "Failed to parse date value"),
        (DAY, "2020-05-15T14:50:56Z", "Failed to parse date value"),
        (MOMENT, "2020-05-15", "Failed to parse date-time value"),
        (MOMENT, "2020-05-15T25:00:00Z", "Failed to parse date-time value"),
        (MOMENT, "2020-05-15T14:50:56", "Date-time without an offset from UTC"),
        (PARTIAL, "2020-13", "Failed to parse date value"),
        (PARTIAL, "20", "Failed to parse date value"),
    ],
)
def test_a_date_of_another_kind_or_that_does_not_exist_is_null(decode, value, problem):
    assert read_date(decode, value) == Parsed(
        {"when": None}, [f'{problem}: "{value}" at when']
    )


def test_an_element_that_is_not_in_the_schema_warns_once():
    layer = LAYER
    parsed = Parser(schema({"layer": layer})).parse(
        document(
            "<t:layer><t:top>2</t:top><t:soil><t:name>clay</t:name><t:color>gray</t:color></t:soil></t:layer>"
        )
    )

    assert parsed == Parsed(
        {"layer": {"top": "2"}}, ['Element not read: "claygray" at layer/soil']
    )


def test_elements_after_the_first_warn_when_the_schema_has_one():
    parsed = Parser(schema({"name": text("./t:name")})).parse(
        document("<t:name>a</t:name><t:name>b</t:name><t:name>c</t:name>")
    )

    assert parsed == Parsed(
        {"name": "a"}, ['Element not read: 2 times, the first is "b" at name[2]']
    )


def test_text_beside_the_elements_of_an_object_warns():
    layer = LAYER
    parsed = Parser(schema({"layer": layer})).parse(
        document("<t:layer>wet<t:top>2</t:top></t:layer>")
    )

    assert parsed.warnings == ['Text not read: "wet" at layer']


def test_an_empty_element_that_is_not_in_the_schema_does_not_warn():
    assert Parser(schema({})).parse(document("<t:soil/>")) == Parsed({}, [])


def test_a_second_bro_entry_warns():
    two = b"<r>%s%s</r>" % (document(""), document("<t:name>b</t:name>"))

    assert Parser(schema({})).parse(two).warnings == [
        "The document holds 2 BRO entries, only the first was read"
    ]


def test_each_csv_cell_and_row_that_cannot_be_read_is_a_problem():
    columns = [
        {"name": "depth", "type": "number", "nil": ["-999999"]},
        {"name": "remark", "type": "string", "nil": []},
    ]

    rows, problems = decode_rows("1,a;x,b;-999999,;y,c;2;3,d,e;4,f,", columns, ";", ",")

    assert rows == [
        {"depth": 1.0, "remark": "a"},
        {"depth": None, "remark": "b"},
        {"depth": None, "remark": None},
        {"depth": None, "remark": "c"},
        {"depth": 3.0, "remark": "d"},
        {"depth": 4.0, "remark": "f"},
    ]
    number, short, long = (
        'Cell in CSV column "depth" not of type number',
        "CSV row with fewer than 2 cells, left out",
        "CSV row with more than 2 cells, the rest left out",
    )
    assert problems == [
        (number, '"x" in row 2'),
        (number, '"y" in row 4'),
        (short, "row 5"),
        (long, "row 6"),
    ]


LAYERS = {
    "type": "array",
    "bedrock:each": "./t:layer",
    "items": {
        "properties": {
            "top": text("./t:top", **{"bedrock:decode": "date"}),
            "color": text("./t:color", **{"bedrock:decode": "code"}),
            "rooted": text("./@rooted", **{"bedrock:decode": "boolean"}),
        }
    },
}


def layers(body: str) -> list[str]:
    return Parser(schema({"layers": LAYERS})).parse(document(body)).warnings


def test_a_warning_has_the_path_with_the_number_of_each_repeated_element():
    assert layers(
        "<t:layer><t:top>2019-01-01</t:top></t:layer><t:layer><t:top>late</t:top></t:layer>"
    ) == ['Failed to parse date value: "late" at layer[2]/top']


def test_a_warning_about_an_attribute_has_the_attribute_in_its_path():
    assert layers('<t:layer rooted="maybe"/>') == [
        'Failed to parse boolean value: "maybe" at layer/@rooted'
    ]


def test_the_same_problem_in_many_elements_warns_once_with_the_first_place():
    assert layers(
        "<t:layer/><t:layer><t:color>red</t:color><t:top>late</t:top></t:layer>"
        "<t:layer><t:color>gray</t:color></t:layer>"
    ) == [
        'Failed to parse date value: "late" at layer[2]/top',
        'Code without a codeSpace attribute: 2 times, the first is "red" at layer[2]/color',
    ]


def test_text_directly_in_the_bro_entry_has_the_name_of_its_element_as_path():
    assert layers("loose") == ['Text not read: "loose" at Root']


def test_a_warning_about_a_csv_block_says_which_block():
    result = {
        "bedrock:decoder": {
            "name": "columns",
            "record": {"at": "./t:record", "name": "Result"},
            "columns": ["depth"],
            "values": "./t:result/t:values",
            "count": "./t:count",
            "rowSeparator": {"default": ";"},
        },
        "items": {"properties": {"depth": {"type": ["number", "null"]}}},
    }
    tests = {
        "type": "array",
        "bedrock:each": "./t:test",
        "items": {"properties": {"result": result}},
    }
    parsed = Parser(schema({"tests": tests})).parse(
        document(
            "<t:test><t:result><t:values>1;2</t:values></t:result></t:test>"
            "<t:test><t:record>Other</t:record><t:count>3</t:count>"
            "<t:result><t:values>1;x</t:values></t:result></t:test>"
        )
    )

    assert parsed.warnings == [
        'CSV block with another record than "Result": "Other" at test[2]/result/values',
        'Cell in CSV column "depth" not of type number: "x" in row 2 at test[2]/result/values',
        'CSV block with another number of rows: 2 instead of "3" at test[2]/result/values',
    ]


def test_a_long_text_is_cut_off_and_put_on_one_line():
    assert layers(f"<t:layer><t:top>very\n   late{'!' * 60}</t:top></t:layer>") == [
        f'Failed to parse date value: "very late{"!" * 51}…" at layer/top'
    ]
