"""What the rows of a parsed object look like, on small cases of the rules in
bro-xml/schemagen/tests/test_relational_schema.py, and the committed DDL of each type
against what its relational schema gives."""

import pytest
from bro_xml_schemagen.relational import read, types
from bro_xml_schemagen.relational.generator import relational_schema_of
from bro_xml_tables.paths import DDL
from bro_xml_tables.postgres.ddl import ddl
from bro_xml_tables.project import project


@pytest.mark.parametrize("name", types())
def test_the_committed_ddl_is_what_the_relational_schema_gives(name):
    assert (DDL / f"{name}.sql").read_text(encoding="utf-8") == ddl(read(name))


def test_a_field_with_a_dot_in_its_name_is_read_from_its_field():
    fractions = {
        "type": "array",
        "items": {
            "properties": {
                "fraction0to0.2um": {"type": "number", "bro:decode": "number"}
            }
        },
    }
    schema = {"properties": {"broId": {"type": "string"}, "sieve": fractions}}
    relational_schema = relational_schema_of("x", schema, {"root": "x"})
    parsed = {"broId": "X1", "sieve": [{"fraction0to0.2um": 1.5}]}
    (row,) = project(relational_schema, parsed, "X1")["sieve"]
    assert row["fraction0to0_2um"] == 1.5


def test_a_location_is_its_x_y_and_epsg():
    relational_schema = relational_schema_of(
        "x",
        {"properties": {"location": {"type": "object", "bro:decode": "gmlLocation"}}},
        {"root": "x"},
    )
    parsed = {"location": {"x": 4.9, "y": 52.4, "epsg": "EPSG:4258"}}
    (row,) = project(relational_schema, parsed, "X1")["x"]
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
    rows = project(relational_schema, parsed, "CPT1")
    assert [
        (r["dissipation_test_index"], r["penetration_length"])
        for r in rows["dissipation_test"]
    ] == [(1, 3.0), (2, 7.0)]
    assert [
        (r["dissipation_test_index"], r["dissipation_test_result_index"])
        for r in rows["dissipation_test_result"]
    ] == [(1, 1), (1, 2), (2, 1)]
    assert rows["additional_investigation"] == []


def test_a_list_of_values_is_a_row_per_value_in_document_order():
    code = {"$ref": "#/$defs/Coded", "bro:decode": "code"}
    schema = {
        "properties": {
            "broId": {"type": "string"},
            "method": {"type": "array", "items": code, "minItems": 1},
            "note": {"type": "array", "items": {"type": "string"}},
        }
    }
    relational_schema = relational_schema_of("x", schema, {"root": "x"})
    parsed = {
        "broId": "X1",
        "method": [
            {"code": "b", "codeSpace": "urn:x"},
            {"code": "a", "codeSpace": "urn:x"},
        ],
        "note": ["first", "second"],
    }
    rows = project(relational_schema, parsed, "X1")
    assert [(r["method_index"], r["method"]) for r in rows["method"]] == [
        (1, "b"),
        (2, "a"),
    ]
    assert [r["note"] for r in rows["note"]] == ["first", "second"]


def test_a_shared_table_numbers_its_rows_in_the_document_and_points_to_one_parent():
    # a soil that can be absent in a layer, and always there in its components
    fields = {"name": {"type": "string"}, "colour": {"type": "string"}}
    soil = {"bro:type": "t:Soil", "properties": fields}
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
    relational_schema = relational_schema_of("x", schema, {"root": "x"})
    parsed = {
        "broId": "X1",
        "layer": [
            {"soil": {"name": "clay"}, "component": [{"soil": {"name": "sand"}}]},
            {"component": [{"soil": {"name": "peat"}}]},
        ],
    }
    rows = project(relational_schema, parsed, "X1")["soil"]
    assert [
        (r["soil_index"], r["name"], r["layer_index"], r["component_index"])
        for r in rows
    ] == [
        (1, "clay", 1, None),
        (2, "sand", 1, 1),
        (3, "peat", 2, 1),
    ]
