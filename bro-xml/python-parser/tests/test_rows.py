"""What the rows of a parsed object look like, on small cases of the rules in
bro-xml/schemagen/tests/test_relational_schema.py."""

from bro_xml_parser import project
from bro_xml_schemagen.relational_schemas import read
from bro_xml_schemagen.relational_schemas.generator import relational_schema_of


def test_a_field_with_a_dot_in_its_name_is_read_from_its_field():
    fractions = {
        "type": "array",
        "items": {
            "properties": {
                "fraction0to0.2um": {"type": "number", "bedrock:decode": "number"}
            }
        },
    }
    schema = {"properties": {"broId": {"type": "string"}, "sieve": fractions}}
    relational_schema = relational_schema_of("x", schema, {})
    parsed = {"broId": "X1", "sieve": [{"fraction0to0.2um": 1.5}]}
    (row,) = project(relational_schema.to_json(), parsed, "X1")["x_sieve"]
    assert row["fraction0to0_2um"] == 1.5


def test_a_location_is_its_x_y_and_epsg():
    relational_schema = relational_schema_of(
        "x",
        {
            "properties": {
                "location": {"type": "object", "bedrock:decode": "gmlLocation"}
            }
        },
        {},
    )
    parsed = {"location": {"x": 4.9, "y": 52.4, "epsg": "EPSG:4258"}}
    (row,) = project(relational_schema.to_json(), parsed, "X1")["x"]
    # each keeps the CRS its document gives
    assert (row["location_x"], row["location_y"], row["location_epsg"]) == (
        4.9,
        52.4,
        "EPSG:4258",
    )


def test_rows_are_numbered_in_document_order_within_their_parent():
    relational_schema = read("cpt")
    parsed = {
        "broId": "CPT1",
        "conePenetrometerSurvey": {
            "dissipationTest": [
                {
                    "penetrationLength": 3.0,
                    "disResult": [{"elapsedTime": 0.0}, {"elapsedTime": 1.0}],
                },
                {"penetrationLength": 7.0, "disResult": [{"elapsedTime": 0.0}]},
            ]
        },
    }
    rows = project(relational_schema.to_json(), parsed, "CPT1")
    assert [
        (r["dissipation_test_index"], r["penetration_length"])
        for r in rows["cpt_dissipation_test"]
    ] == [(1, 3.0), (2, 7.0)]
    assert [
        (r["dissipation_test_index"], r["dissipation_test_result_index"])
        for r in rows["cpt_dissipation_test_result"]
    ] == [(1, 1), (1, 2), (2, 1)]
    assert rows["cpt_additional_investigation"] == []


def test_a_list_of_values_is_one_cell_in_document_order():
    code = {"$ref": "#/$defs/Coded", "bedrock:decode": "code"}
    optional = {
        "type": ["object", "null"],
        "properties": {
            "note": {"type": "array", "items": {"type": "string"}},
            "name": {"type": "string"},
        },
    }
    schema = {
        "properties": {
            "method": {"type": "array", "items": code, "minItems": 1},
            "remark": {"type": "array", "items": {"type": "string"}},
            "report": optional,
        }
    }
    relational_schema = relational_schema_of("x", schema, {"inline": {"report": "why"}})
    parsed = {
        "method": [
            {"code": "b", "codeSpace": "urn:1"},
            {"code": "a", "codeSpace": "urn:2"},
        ],
        "remark": [],
        "report": None,
    }
    (row,) = project(relational_schema.to_json(), parsed, "X1")["x"]
    assert (row["method"], row["method_code_space"]) == (["b", "a"], ["urn:1", "urn:2"])
    # no values is an empty list; no object that has the list is null
    assert (row["remark"], row["note"]) == ([], None)


def test_a_shared_table_numbers_its_rows_in_the_document_and_points_to_one_parent():
    # a soil that can be absent in a layer, and always there in its components
    fields = {"name": {"type": "string"}, "colour": {"type": "string"}}
    soil = {"bedrock:type": "t:Soil", "properties": fields}
    component = {"type": "array", "items": {"properties": {"soil": soil}}}
    layer = {
        "type": "array",
        "items": {
            "properties": {
                "soil": {**soil, "type": ["object", "null"]},
                "component": component,
            }
        },
    }
    schema = {"properties": {"broId": {"type": "string"}, "layer": layer}}
    relational_schema = relational_schema_of("x", schema, {})
    parsed = {
        "broId": "X1",
        "layer": [
            {"soil": {"name": "clay"}, "component": [{"soil": {"name": "sand"}}]},
            {"component": [{"soil": {"name": "peat"}}]},
        ],
    }
    rows = project(relational_schema.to_json(), parsed, "X1")["x_soil"]
    assert [
        (r["soil_index"], r["name"], r["layer_index"], r["component_index"])
        for r in rows
    ] == [
        (1, "clay", 1, None),
        (2, "sand", 1, 1),
        (3, "peat", 2, 1),
    ]


def test_a_shared_table_has_a_row_per_object_with_its_bro_type():
    parsed = {
        "broId": "GMW1",
        "deliveredVerticalPosition": {"offset": 0.0, "groundLevelPosition": 1.5},
    }
    rows = project(read("gmw").to_json(), parsed, "hash")
    (location,) = rows["bro_location"]
    assert (location["object_hash"], location["bro_id"]) == ("hash", "GMW1")
    assert (location["bro_type"], location["ground_level_position"]) == ("gmw", 1.5)
    # a GMW may come without a location: the row is there, without one
    assert location["delivered_location_x"] is None
    assert [row["bro_type"] for row in rows["bro_registration_history"]] == ["gmw"]
