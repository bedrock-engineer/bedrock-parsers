"""The rules that turn an object schema into tables, on small cases, and the
committed relational schema and DDL of each type against what the generator writes."""

import json

import pytest
from bro_xml_tables.paths import (
    CHOICES,
    DDL,
    RELATIONAL_SCHEMA_SCHEMA,
    RELATIONAL_SCHEMAS,
)
from bro_xml_tables.postgres.ddl import ddl
from bro_xml_tables.project import project
from bro_xml_tables.relational_schema import (
    build,
    check_name,
    relational_schema_of,
    snake,
)
from jsonschema import Draft202012Validator

TYPES = sorted(p.stem for p in CHOICES.glob("*.json"))


def test_snake_case_splits_before_a_capital_never_before_a_digit():
    assert snake("porePressureU1Before") == "pore_pressure_u1_before"
    assert snake("inclinationEW") == "inclination_ew"
    assert snake("magneticFieldStrengthX") == "magnetic_field_strength_x"
    assert snake("broId") == "bro_id"


def test_snake_case_makes_any_other_character_an_underscore():
    # BHR-G: an XML name can hold a dot
    assert snake("fraction0to0.2um") == "fraction0to0_2um"


def test_a_name_reserved_too_long_or_with_another_character_is_refused():
    with pytest.raises(ValueError, match="reserved"):
        check_name("offset", "cpt")
    with pytest.raises(ValueError, match="longer than"):
        check_name("x" * 64, "cpt")
    with pytest.raises(ValueError, match="not a name"):
        check_name("fraction0to0.2um", "bhrg")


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
    (column,) = relational_schema.table("sieve").columns
    # paths join field names with /, which an XML name cannot hold
    assert (column.name, column.field) == ("fraction0to0_2um", "fraction0to0.2um")
    parsed = {"broId": "X1", "sieve": [{"fraction0to0.2um": 1.5}]}
    (row,) = project(relational_schema, parsed, "X1")["sieve"]
    assert row["fraction0to0_2um"] == 1.5


@pytest.mark.parametrize("name", TYPES)
def test_the_committed_relational_schema_and_ddl_are_what_the_generator_writes(name):
    relational_schema = build(name)
    committed = json.loads(
        (RELATIONAL_SCHEMAS / f"{name}.json").read_text(encoding="utf-8")
    )
    assert committed == json.loads(json.dumps(relational_schema.to_json()))
    assert (DDL / f"{name}.sql").read_text(encoding="utf-8") == ddl(relational_schema)


@pytest.mark.parametrize("name", TYPES)
def test_the_committed_relational_schema_is_valid_against_its_schema(name):
    schema = json.loads(RELATIONAL_SCHEMA_SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    committed = json.loads(
        (RELATIONAL_SCHEMAS / f"{name}.json").read_text(encoding="utf-8")
    )
    errors = [
        f"{e.json_path}: {e.message}"
        for e in Draft202012Validator(schema).iter_errors(committed)
    ]
    assert not errors, "\n".join(errors)


def test_an_object_held_once_is_part_of_its_table_and_one_that_can_be_absent_a_table():
    relational_schema = build("cpt")
    names = {t.name for t in relational_schema.tables}
    # Lists (dissipationTest), CSV blocks, and objects that can be absent.
    assert {"dissipation_test", "cone_penetration_test_result"} <= names
    assert {"additional_investigation", "zero_load_measurement"} <= names
    # trajectory is held once: its fields are columns of the survey.
    assert "trajectory" not in names
    survey = relational_schema.table("geotechnical_cpt_survey")
    final_depth = next(c for c in survey.columns if c.name == "final_depth")
    assert final_depth.field == "conePenetrometerSurvey/trajectory/finalDepth"
    # parameters is held once too, but the choices make it a table.
    assert "parameters" in names


def test_a_wrapped_value_is_a_column_named_after_its_wrapper():
    test = build("cpt").table("dissipation_test")
    first = test.columns[0]
    assert (first.name, first.field) == (
        "phenomenon_time",
        "phenomenonTime/timePosition",
    )


def test_a_field_the_schema_requires_and_does_not_let_be_nil_is_not_null():
    survey = build("cpt").table("geotechnical_cpt_survey")
    columns = {c.name: c.nullable for c in survey.columns}
    # finalDepth is 1..1; predrilledDepth is 1..1 but nillable.
    assert (columns["predrilled_depth"], columns["final_depth"]) == (True, False)


def small_relational_schema(choices: dict) -> list:
    """A registration object holding two optional objects, `a` and `b`, which both
    have a required `location`."""
    point = {"type": "object", "bro:decode": "gmlLocation"}
    optional = {
        "type": ["object", "null"],
        "properties": {"location": point, "note": {"type": "string"}},
    }
    schema = {"properties": {"broId": {"type": "string"}, "a": optional, "b": optional}}
    return relational_schema_of("x", schema, {"root": "x", **choices}).tables


def test_an_inlined_optional_object_gives_nullable_columns_named_after_it_on_a_clash():
    (root,) = small_relational_schema({"inline": {"a": "why", "b": "why"}})
    columns = {c.name: (c.field, c.nullable) for c in root.columns}
    # Both have `location` and `note`: each gets its object's name in front, but
    # not twice (`a_location`, not `a_location_location`).
    assert columns == {
        "bro_id": ("broId", False),
        "a_location_x": ("a/location/x", True),
        "a_location_y": ("a/location/y", True),
        "a_location_epsg": ("a/location/epsg", True),
        "a_note": ("a/note", True),
        "b_location_x": ("b/location/x", True),
        "b_location_y": ("b/location/y", True),
        "b_location_epsg": ("b/location/epsg", True),
        "b_note": ("b/note", True),
    }


def test_a_location_is_three_columns_that_the_table_names_a_point():
    (root,) = small_relational_schema({"inline": {"a": "why", "b": "why"}})
    assert [(p.name, p.x, p.y, p.epsg) for p in root.points] == [
        ("a_location", "a_location_x", "a_location_y", "a_location_epsg"),
        ("b_location", "b_location_x", "b_location_y", "b_location_epsg"),
    ]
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


def test_a_bro_id_is_an_ordinary_column_and_the_key_is_the_object_hash():
    # GMN's measuring points list monitoring tubes, each a well's BRO-ID: a column
    # named after its field, like the network's own
    tube = {
        "properties": {"broId": {"type": "string"}, "tubeNumber": {"type": "integer"}}
    }
    schema = {
        "properties": {
            "broId": {"type": "string"},
            "monitoringTube": {"type": "array", "items": tube},
        }
    }
    relational_schema = relational_schema_of("x", schema, {"root": "x"})
    assert [c.name for c in relational_schema.table("x").columns] == ["bro_id"]
    monitoring_tube = relational_schema.table("monitoring_tube")
    assert monitoring_tube.key == ["object_hash", "monitoring_tube_index"]
    assert [(c.name, c.field) for c in monitoring_tube.columns] == [
        ("bro_id", "broId"),
        ("tube_number", "tubeNumber"),
    ]


def test_a_choice_that_says_what_the_rule_says_already_is_refused():
    with pytest.raises(ValueError, match="is a table already"):
        small_relational_schema({"table": {"a": "why"}})


def test_a_row_is_keyed_by_its_position_in_each_list_it_lies_in():
    relational_schema = build("cpt")
    assert relational_schema.table("geotechnical_cpt_survey").key == ["object_hash"]
    # held once per survey: the survey's key
    assert relational_schema.table("zero_load_measurement").key == ["object_hash"]
    assert relational_schema.table("dissipation_test").key == [
        "object_hash",
        "dissipation_test_index",
    ]
    result = relational_schema.table("dissipation_test_result")
    assert result.key == [
        "object_hash",
        "dissipation_test_index",
        "dissipation_test_result_index",
    ]
    # the parent's key is the start of the key, and the foreign key
    (place,) = result.places
    assert place.parent_key == ["object_hash", "dissipation_test_index"]


def test_rows_are_numbered_in_document_order_within_their_parent():
    relational_schema = build("cpt")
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


def test_a_list_of_values_is_a_table_with_a_row_per_value():
    code = {"$ref": "#/$defs/Coded", "bro:decode": "code"}
    schema = {
        "properties": {
            "broId": {"type": "string"},
            "procedure": {"type": "array", "items": code, "minItems": 1},
            "note": {"type": "array", "items": {"type": "string"}},
        }
    }
    relational_schema = relational_schema_of("x", schema, {"root": "x"})
    assert [c.name for c in relational_schema.table("x").columns] == ["bro_id"]
    procedure = relational_schema.table("procedure")
    # its index is named after its one column, which reads the value itself
    assert procedure.key == ["object_hash", "procedure_index"]
    assert [(c.name, c.type, c.field, c.nullable) for c in procedure.columns] == [
        ("procedure", "text", "", False),
        ("procedure_code_space", "text", "codeSpace", False),
    ]
    parsed = {
        "broId": "X1",
        "procedure": [
            {"code": "b", "codeSpace": "urn:x"},
            {"code": "a", "codeSpace": "urn:x"},
        ],
        "note": ["first", "second"],
    }
    rows = project(relational_schema, parsed, "X1")
    # the values, in document order
    assert [(r["procedure_index"], r["procedure"]) for r in rows["procedure"]] == [
        (1, "b"),
        (2, "a"),
    ]
    assert [r["note"] for r in rows["note"]] == ["first", "second"]


def layers(choices: dict | None = None, types=("t:Soil", "t:Soil")):
    """Layers, each with a soil that can be absent and components that always have
    one: the same object (XSD type), with the same fields, in two places."""
    fields = {"name": {"type": "string"}, "colour": {"type": "string"}}
    layer_soil, component_soil = ({"bro:type": t, "properties": fields} for t in types)
    schema = {
        "properties": {
            "broId": {"type": "string"},
            "layer": {
                "type": "array",
                "items": {
                    "properties": {
                        "soil": {**layer_soil, "type": ["object", "null"]},
                        "component": {
                            "type": "array",
                            "items": {"properties": {"soil": component_soil}},
                        },
                    }
                },
            },
        }
    }
    return relational_schema_of("x", schema, {"root": "x", **(choices or {})})


def test_the_same_object_in_several_places_is_one_table_pointing_to_one_of_them():
    relational_schema = layers()
    soil = relational_schema.table("soil")
    assert [(p.parent, p.at) for p in soil.places] == [
        ("layer", "soil"),
        ("component", "soil"),
    ]
    # a soil is held once in a component, but has the table it has in a layer
    assert relational_schema.table("component").columns == []
    # it points to a layer by the layer's key, to a component by the component's,
    # which starts with the layer's
    assert soil.key == ["object_hash", "soil_index"]
    assert soil.parent_columns == ["layer_index", "component_index"]
    parsed = {
        "broId": "X1",
        "layer": [
            {"soil": {"name": "clay"}, "component": [{"soil": {"name": "sand"}}]},
            {"component": [{"soil": {"name": "peat"}}]},
        ],
    }
    rows = project(relational_schema, parsed, "X1")["soil"]
    # numbered in the document; each row points to the one row it lies in
    assert [
        (r["soil_index"], r["name"], r["layer_index"], r["component_index"])
        for r in rows
    ] == [
        (1, "clay", 1, None),
        (2, "sand", 1, 1),
        (3, "peat", 2, 1),
    ]
    # a row lies in a layer when only the layer's key is set
    assert soil.place_condition(soil.places[0]) == (
        "layer_index is not null and component_index is null"
    )


def test_an_object_kept_apart_follows_the_rule_in_each_place():
    relational_schema = layers({"separate": {"layer/component/soil": "why"}})
    assert [p.parent for p in relational_schema.table("soil").places] == ["layer"]
    # held once in a component: its fields are columns there
    fields = [c.field for c in relational_schema.table("component").columns]
    assert fields == ["soil/name", "soil/colour"]


def test_objects_with_the_same_fields_but_different_xsd_types_are_not_shared():
    relational_schema = layers(types=("t:Soil", "t:SoilArchive"))
    assert [p.parent for p in relational_schema.table("soil").places] == ["layer"]
    # held once in a component: its fields are columns there
    fields = [c.field for c in relational_schema.table("component").columns]
    assert fields == ["soil/name", "soil/colour"]


def test_table_names_that_clash_or_are_reserved_grow_their_path_until_unique():
    def listed(*fields, **lists):
        properties = {f: {"type": "string"} for f in fields}
        return {"type": "array", "items": {"properties": {**properties, **lists}}}

    schema = {
        "properties": {
            "broId": {"type": "string"},
            # GMW: the event's survey comes first, but the plain name does not go
            # to whichever comes first
            "event": listed("a", survey=listed("c", "d")),
            "survey": listed("a", "b"),
            # GLD: `constraint` is reserved
            "qualifier": listed("a", constraint=listed("e", "f")),
        }
    }
    names = [t.name for t in relational_schema_of("x", schema, {"root": "x"}).tables]
    assert names == [
        "x",
        "event",
        "event_survey",
        "survey",
        "qualifier",
        "qualifier_constraint",
    ]


def test_a_choice_holds_one_value_and_one_that_can_be_absent_is_part_of_its_table():
    def number():
        return {"type": ["string", "null"], "bro:decode": "text"}

    operator = {
        "bro:choice": True,
        "properties": {"chamberOfCommerceNumber": number(), "europeanNumber": number()},
    }
    survey = {
        "bro:choice": True,
        "properties": {"cpt": number(), "boreholeResearch": number()},
    }
    schema = {
        "properties": {
            "broId": {"type": "string"},
            "boringOperator": {**operator, "type": ["object", "null"]},
            "survey": {"type": "array", "items": survey},
        }
    }
    relational_schema = relational_schema_of("x", schema, {"root": "x"})
    # an absent operator is both numbers null: no table of its own, and its
    # columns carry its name
    root = relational_schema.table("x")
    assert [c.name for c in root.columns] == [
        "bro_id",
        "boring_operator_chamber_of_commerce_number",
        "boring_operator_european_number",
    ]
    assert [(o.columns[0], o.required) for o in root.one_of] == [
        ("boring_operator_chamber_of_commerce_number", False)
    ]
    # each survey is one of the two
    (one_of,) = relational_schema.table("survey").one_of
    assert (one_of.columns, one_of.required) == (["cpt", "borehole_research"], True)
