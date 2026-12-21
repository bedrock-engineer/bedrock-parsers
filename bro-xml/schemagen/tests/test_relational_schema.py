"""The rules that turn an object schema into tables, on small cases, and the
committed relational schema of each BRO type against what the generator writes. What
the rows look like is in bro-xml/python-parser/tests/test_rows.py."""

import json

import pytest
from bro_xml_schemagen.paths import (
    RELATIONAL_SCHEMA_SCHEMA,
    RELATIONAL_SCHEMA_SUFFIX,
    RELATIONAL_SCHEMAS,
)
from bro_xml_schemagen.relational_schemas import generate, names, read
from bro_xml_schemagen.relational_schemas.generator import (
    check_name,
    relational_schema_of,
    snake,
)
from bro_xml_schemagen.relational_schemas.model import Column, Table, to_text
from bro_xml_schemagen.relational_schemas.shared_tables import build, together
from jsonschema import Draft202012Validator

NAMES = names()


def committed(name: str) -> dict:
    path = RELATIONAL_SCHEMAS / f"{name}{RELATIONAL_SCHEMA_SUFFIX}"
    return json.loads(path.read_text(encoding="utf-8"))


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


def test_a_field_with_a_dot_in_its_name_keeps_it_in_its_path():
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
    (column,) = relational_schema.table("x_sieve").value_columns
    # paths join field names with /, which an XML name cannot hold
    assert (column.name, column.object_path) == (
        "fraction0to0_2um",
        "/fraction0to0.2um",
    )


@pytest.mark.parametrize("name", NAMES)
def test_the_committed_relational_schema_is_what_the_generator_writes(name):
    path = RELATIONAL_SCHEMAS / f"{name}{RELATIONAL_SCHEMA_SUFFIX}"
    assert path.read_text(encoding="utf-8") == to_text(generate(name).to_json())
    # and what a loader reads from it is the same relational schema
    assert read(name) == generate(name)


@pytest.mark.parametrize("name", NAMES)
def test_the_committed_relational_schema_is_valid_against_its_schema(name):
    schema = json.loads(RELATIONAL_SCHEMA_SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = [
        f"{e.json_path}: {e.message}"
        for e in Draft202012Validator(schema).iter_errors(committed(name))
    ]
    assert not errors, "\n".join(errors)


@pytest.mark.parametrize("name", NAMES)
def test_every_key_names_columns_and_tables_that_are_there(name):
    earlier: dict[str, dict] = {}
    for table in committed(name)["tables"]:
        columns = {c["name"]: c for c in table["columns"]}
        assert len(columns) == len(table["columns"]), table["name"]
        assert table["name"] not in earlier
        foreign_keys = table.get("foreignKeys", [])
        for foreign_key in foreign_keys:
            # a table comes after the ones it points to, by their primary key
            parent = earlier[foreign_key["references"]["table"]]
            assert foreign_key["references"]["columns"] == parent["primaryKey"]
            assert len(foreign_key["columns"]) == len(parent["primaryKey"])
        assert all(columns[c]["nullable"] is False for c in table["primaryKey"])
        for group in [*table.get("choice", []), *foreign_keys]:
            assert set(group["columns"]) <= set(columns)
        for point in table.get("points", []):
            assert {point["x"], point["y"], point["epsg"]} <= set(columns)
        # a column says where its value is in the object, or is part of a key
        in_keys = {c for k in foreign_keys for c in k["columns"]}
        in_keys |= set(table["primaryKey"])
        without_path = {n for n, c in columns.items() if "objectPath" not in c}
        # source_file is about the file, not about an object, and in a shared table
        # not every BRO type fills every column
        if name != "source-file" and not table["name"].startswith("bro_"):
            assert without_path == in_keys, table["name"]
        earlier[table["name"]] = table


def test_no_two_relational_schemas_have_a_table_with_the_same_name():
    shared = {table["name"] for table in committed("bro")["tables"]}
    tables = [table["name"] for name in NAMES for table in committed(name)["tables"]]
    own = [table for table in tables if table not in shared]
    assert len(own) == len(set(own))


@pytest.mark.parametrize("name", sorted(set(NAMES) - {"bro", "source-file"}))
def test_a_shared_table_is_the_same_in_every_bro_type(name):
    def same(table: dict) -> dict:
        """Without what each BRO type has of its own."""
        differs = ("objectPath", "const", "codeList", "description")
        columns = [
            {key: value for key, value in column.items() if key not in differs}
            for column in table["columns"]
        ]
        return {**table, "columns": columns}

    shared = {t["name"]: same(t) for t in committed("bro")["tables"]}
    tables = {t["name"]: t for t in committed(name)["tables"]}
    # the main table points to each of them, so that every object has a row there
    pointed_to = [k["references"]["table"] for k in tables[name]["foreignKeys"]]
    assert pointed_to == [table for table in tables if table in shared]
    for table in pointed_to:
        assert same(tables[table]) == shared[table]
        (bro_type,) = [c for c in tables[table]["columns"] if c["name"] == "bro_type"]
        assert bro_type["const"] == name


def test_a_shared_table_has_the_columns_of_all_bro_types_together():
    def table(*columns: Column) -> Table:
        bro_id = Column("bro_id", "string", nullable=False, object_path="/broId")
        return Table("bro_x", columns=[bro_id, *columns], primary_key=["bro_id"])

    one = table(
        Column("a", "string", nullable=False, code_list="urn:one"),
        Column("c", "float64", nullable=False, unit="m"),
    )
    two = table(
        Column("a", "string", nullable=False, code_list="urn:two"),
        Column("b", "bool", nullable=False),
        Column("c", "float64", unit="m"),
    )
    columns = together([one, two], {"b": "ours"}).columns
    # not nullable only when it is so in every BRO type, and all of them have it
    assert [(c.name, c.nullable, c.code_list, c.description) for c in columns] == [
        ("bro_id", False, "", ""),
        ("bro_type", False, "", "The BRO type of the object, such as cpt."),
        ("a", False, "", ""),
        ("b", True, "", "ours"),
        ("c", True, "", ""),
    ]
    with pytest.raises(ValueError, match="bro_x.c differs between the BRO types"):
        together([one, table(Column("c", "string"))], {})


def test_a_shared_table_is_filled_from_the_fields_of_each_bro_type():
    def ground_level(name: str) -> str:
        columns = build(name).table("bro_location").columns
        return next(c.object_path for c in columns if c.name == "ground_level_position")

    assert ground_level("cpt") == "/deliveredVerticalPosition/offset"
    assert ground_level("gmw") == "/deliveredVerticalPosition/groundLevelPosition"
    # a GMN names its wells, so it has no location of its own
    assert "bro_location" not in [t.name for t in build("gmn").tables]


def test_the_file_leaves_out_what_is_empty_and_has_a_line_per_column():
    text = {"type": ["string", "null"]}
    depth = {"type": "number", "bedrock:decode": "quantity", "bedrock:unit": "m"}
    layer = {"type": "array", "items": {"properties": {"depth": depth, "note": text}}}
    schema = {"properties": {"broId": {"type": "string"}, "layer": layer}}
    relational_schema = relational_schema_of(
        "x", schema, {"omit": {"layer/note": "why"}}
    )
    assert (
        to_text(relational_schema.to_json())
        == """{
  "name": "x",
  "tables": [
    {
      "name": "x",
      "columns": [
        {"name": "object_hash", "type": "string", "nullable": false, "minLength": 64, "maxLength": 64},
        {"name": "bro_id", "type": "string", "nullable": false, "objectPath": "/broId"}
      ],
      "primaryKey": ["object_hash"]
    },
    {
      "name": "x_layer",
      "objectPath": "/layer",
      "columns": [
        {"name": "object_hash", "type": "string", "nullable": false, "minLength": 64, "maxLength": 64},
        {"name": "layer_index", "type": "int32", "nullable": false},
        {"name": "depth", "type": "float64", "nullable": false, "unit": "m", "objectPath": "/depth"}
      ],
      "primaryKey": ["object_hash", "layer_index"],
      "foreignKeys": [
        {"columns": ["object_hash"], "references": {"table": "x", "columns": ["object_hash"]}}
      ]
    }
  ],
  "omitted": [
    {"objectPath": "/layer/note", "reason": "why"}
  ]
}
"""
    )


def test_an_object_held_once_is_part_of_its_table_and_one_that_can_be_absent_a_table():
    relational_schema = build("cpt")
    names = {t.name for t in relational_schema.tables}
    # Lists (dissipationTest), CSV blocks, and objects that can be absent.
    assert {"cpt_dissipation_test", "cpt_result"} <= names
    assert {"cpt_additional_investigation", "cpt_zero_load_measurement"} <= names
    # trajectory is held once: its fields are columns of the survey.
    assert "cpt_trajectory" not in names
    survey = relational_schema.table("cpt")
    final_depth = next(c for c in survey.columns if c.name == "final_depth")
    assert final_depth.object_path == "/conePenetrometerSurvey/trajectory/finalDepth"
    # parameters is held once too, but the choices make it a table.
    assert "cpt_parameters" in names


def test_a_wrapped_value_is_a_column_named_after_its_wrapper():
    test = build("cpt").table("cpt_dissipation_test")
    first = test.value_columns[0]
    assert (first.name, first.object_path) == (
        "phenomenon_time",
        "/phenomenonTime/timePosition",
    )


def test_a_field_the_schema_requires_and_does_not_let_be_nil_is_not_null():
    survey = build("cpt").table("cpt")
    columns = {c.name: c.nullable for c in survey.columns}
    # finalDepth is 1..1; predrilledDepth is 1..1 but nillable.
    assert (columns["predrilled_depth"], columns["final_depth"]) == (True, False)


def small_relational_schema(choices: dict) -> list:
    """A registration object holding two optional objects, `a` and `b`, which both
    have a required `location`."""
    point = {"type": "object", "bedrock:decode": "gmlLocation"}
    optional = {
        "type": ["object", "null"],
        "properties": {"location": point, "note": {"type": "string"}},
    }
    schema = {"properties": {"broId": {"type": "string"}, "a": optional, "b": optional}}
    return relational_schema_of("x", schema, choices).tables


def test_an_inlined_optional_object_gives_nullable_columns_named_after_it_on_a_clash():
    (root,) = small_relational_schema({"inline": {"a": "why", "b": "why"}})
    columns = {c.name: (c.object_path, c.nullable) for c in root.value_columns}
    # Both have `location` and `note`: each gets its object's name in front, but
    # not twice (`a_location`, not `a_location_location`).
    assert columns == {
        "bro_id": ("/broId", False),
        "a_location_x": ("/a/location/x", True),
        "a_location_y": ("/a/location/y", True),
        "a_location_epsg": ("/a/location/epsg", True),
        "a_note": ("/a/note", True),
        "b_location_x": ("/b/location/x", True),
        "b_location_y": ("/b/location/y", True),
        "b_location_epsg": ("/b/location/epsg", True),
        "b_note": ("/b/note", True),
    }


def test_a_location_is_three_columns_that_the_table_names_a_point():
    (root,) = small_relational_schema({"inline": {"a": "why", "b": "why"}})
    assert [(p.name, p.x, p.y, p.epsg) for p in root.points] == [
        ("a_location", "a_location_x", "a_location_y", "a_location_epsg"),
        ("b_location", "b_location_x", "b_location_y", "b_location_epsg"),
    ]


def test_a_point_has_the_crs_that_the_object_schema_fixes():
    location = build("cpt").table("bro_location")
    assert [(p.name, p.crs) for p in location.points] == [
        ("standardized_location", "EPSG:4258"),
        ("delivered_location", ""),
    ]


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
    relational_schema = relational_schema_of("x", schema, {})
    assert [c.name for c in relational_schema.table("x").value_columns] == ["bro_id"]
    monitoring_tube = relational_schema.table("x_monitoring_tube")
    assert monitoring_tube.primary_key == ["object_hash", "monitoring_tube_index"]
    assert [(c.name, c.object_path) for c in monitoring_tube.value_columns] == [
        ("bro_id", "/broId"),
        ("tube_number", "/tubeNumber"),
    ]


def test_a_choice_that_says_what_the_rule_says_already_is_refused():
    with pytest.raises(ValueError, match="is a table already"):
        small_relational_schema({"table": {"a": "why"}})


def test_a_row_is_keyed_by_its_position_in_each_list_it_lies_in():
    relational_schema = build("cpt")
    assert relational_schema.table("cpt").primary_key == ["object_hash"]
    # held once per survey: the survey's key
    assert relational_schema.table("cpt_zero_load_measurement").primary_key == [
        "object_hash"
    ]
    assert relational_schema.table("cpt_dissipation_test").primary_key == [
        "object_hash",
        "dissipation_test_index",
    ]
    result = relational_schema.table("cpt_dissipation_test_result")
    assert result.primary_key == [
        "object_hash",
        "dissipation_test_index",
        "dissipation_test_result_index",
    ]
    # the parent's key is the start of the key, and the foreign key
    (foreign_key,) = result.foreign_keys
    assert foreign_key.references.table == "cpt_dissipation_test"
    assert foreign_key.columns == ["object_hash", "dissipation_test_index"]


def test_a_list_of_values_is_one_column():
    code = {"$ref": "#/$defs/Coded", "bedrock:decode": "code"}
    fixed = {**code, "properties": {"codeSpace": {"const": "urn:colour"}}}
    schema = {
        "properties": {
            "method": {"type": "array", "items": code, "minItems": 1},
            "colour": {"type": "array", "items": fixed, "description": "Kleuren"},
            "note": {"type": "array", "items": {"type": "string"}},
        }
    }
    (root,) = relational_schema_of("x", schema, {}).tables
    assert [
        (c.name, c.type, c.object_path, c.code_list, c.description, c.nullable)
        for c in root.value_columns
    ] == [
        ("method", "list<string>", "/method", "", "", False),
        ("method_code_space", "list<string>", "/method/codeSpace", "", "", False),
        ("colour", "list<string>", "/colour", "urn:colour", "Kleuren", False),
        ("note", "list<string>", "/note", "", "", False),
    ]


def test_a_list_of_numbers_is_refused():
    depth = {"type": "array", "items": {"type": "number", "bedrock:decode": "number"}}
    with pytest.raises(ValueError, match="depth is a list of number values"):
        relational_schema_of("x", {"properties": {"depth": depth}}, {})


def layers(choices: dict | None = None, types=("t:Soil", "t:Soil")):
    """Layers, each with a soil that can be absent and components that always have
    one: the same object (XSD type), with the same fields, in two places."""
    fields = {"name": {"type": "string"}, "colour": {"type": "string"}}
    layer_soil, component_soil = (
        {"bedrock:type": t, "properties": fields} for t in types
    )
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
    return relational_schema_of("x", schema, choices or {})


def parents(table) -> list[str]:
    return [k.references.table for k in table.foreign_keys]


def test_the_same_object_in_several_places_is_one_table_pointing_to_one_of_them():
    relational_schema = layers()
    soil = relational_schema.table("x_soil")
    assert [(k.references.table, k.object_path) for k in soil.foreign_keys] == [
        ("x_layer", "/soil"),
        ("x_component", "/soil"),
    ]
    # a soil is held once in a component, but has the table it has in a layer
    assert relational_schema.table("x_component").value_columns == []
    # it points to a layer by the layer's key, to a component by the component's,
    # which starts with the layer's
    assert soil.primary_key == ["object_hash", "soil_index"]
    assert soil.parent_columns == ["layer_index", "component_index"]
    # a row lies in a layer when only the layer's key is set
    assert soil.points_to_condition(soil.foreign_keys[0]) == (
        "layer_index is not null and component_index is null"
    )


def test_an_object_kept_apart_follows_the_rule_in_each_place():
    relational_schema = layers({"separate": {"layer/component/soil": "why"}})
    assert parents(relational_schema.table("x_soil")) == ["x_layer"]
    # held once in a component: its fields are columns there
    columns = relational_schema.table("x_component").value_columns
    assert [c.object_path for c in columns] == ["/soil/name", "/soil/colour"]


def test_objects_with_the_same_fields_but_different_xsd_types_are_not_shared():
    relational_schema = layers(types=("t:Soil", "t:SoilArchive"))
    assert parents(relational_schema.table("x_soil")) == ["x_layer"]
    # held once in a component: its fields are columns there
    columns = relational_schema.table("x_component").value_columns
    assert [c.object_path for c in columns] == ["/soil/name", "/soil/colour"]


def test_table_names_that_clash_grow_their_path_until_unique():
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
            # GLD: `constraint` is reserved, but with the BRO type in front it is not
            "qualifier": listed("a", constraint=listed("e", "f")),
        }
    }
    names = [t.name for t in relational_schema_of("x", schema, {}).tables]
    assert names == [
        "x",
        "x_event",
        "x_event_survey",
        "x_survey",
        "x_qualifier",
        "x_constraint",
    ]


def test_a_choice_holds_one_value_and_one_that_can_be_absent_is_part_of_its_table():
    def number():
        return {"type": ["string", "null"], "bedrock:decode": "text"}

    operator = {
        "bedrock:choice": True,
        "properties": {"chamberOfCommerceNumber": number(), "europeanNumber": number()},
    }
    survey = {
        "bedrock:choice": True,
        "properties": {"cpt": number(), "boreholeResearch": number()},
    }
    schema = {
        "properties": {
            "broId": {"type": "string"},
            "boringOperator": {**operator, "type": ["object", "null"]},
            "survey": {"type": "array", "items": survey},
        }
    }
    relational_schema = relational_schema_of("x", schema, {})
    # an absent operator is both numbers null: no table of its own, and its
    # columns carry its name
    root = relational_schema.table("x")
    assert [c.name for c in root.value_columns] == [
        "bro_id",
        "boring_operator_chamber_of_commerce_number",
        "boring_operator_european_number",
    ]
    assert [(c.columns[0], c.nullable) for c in root.choice] == [
        ("boring_operator_chamber_of_commerce_number", True)
    ]
    # each survey is one of the two
    (choice,) = relational_schema.table("x_survey").choice
    assert (choice.columns, choice.nullable) == (["cpt", "borehole_research"], False)
