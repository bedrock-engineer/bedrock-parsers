"""The rules that turn an object schema into tables, on small cases, and the
committed layout and DDL of each type against what the generator writes."""

import json

import pytest
from bro_xml_tables.ddl import ddl
from bro_xml_tables.layout import build, check_name, snake
from bro_xml_tables.paths import CHOICES, DDL, LAYOUTS
from bro_xml_tables.project import ewkb_point, project

TYPES = sorted(p.stem for p in CHOICES.glob("*.json"))


def test_snake_case_splits_before_a_capital_never_before_a_digit():
    assert snake("porePressureU1Before") == "pore_pressure_u1_before"
    assert snake("inclinationEW") == "inclination_ew"
    assert snake("magneticFieldStrengthX") == "magnetic_field_strength_x"
    assert snake("broId") == "bro_id"


def test_a_name_postgres_reserves_or_cannot_hold_is_refused():
    with pytest.raises(ValueError, match="reserved"):
        check_name("offset", "cpt")
    with pytest.raises(ValueError, match="longer than"):
        check_name("x" * 64, "cpt")


def test_a_point_is_ewkb_with_its_srid():
    point = ewkb_point({"x": 1.0, "y": 2.0, "epsg": "EPSG:28992"})
    # little-endian, point with the SRID flag, SRID 28992, x 1.0, y 2.0
    assert point.hex() == "010100002040710000000000000000f03f0000000000000040"


@pytest.mark.parametrize("name", TYPES)
def test_the_committed_layout_and_ddl_are_what_the_generator_writes(name):
    layout = build(name)
    committed = json.loads((LAYOUTS / f"{name}.json").read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(layout.to_json()))
    assert (DDL / f"{name}.sql").read_text(encoding="utf-8") == ddl(layout)


def test_every_object_is_a_table_and_a_wrapped_value_a_column():
    layout = build("cpt")
    names = [t.name for t in layout.tables]
    # Objects held once (trajectory) or in a list (dissipationTest), and CSV blocks.
    assert {"trajectory", "dissipation_test", "cone_penetration_test_result"} <= set(
        names
    )
    # phenomenonTime only wraps timePosition: a column named after the wrapper.
    test = layout.table("cone_penetration_test")
    first = test.columns[0]
    assert (first.name, first.field) == (
        "phenomenon_time",
        "phenomenonTime.timePosition",
    )


def test_a_field_the_schema_requires_and_does_not_let_be_nil_is_not_null():
    trajectory = build("cpt").table("trajectory")
    columns = {c.name: c.nullable for c in trajectory.columns}
    # finalDepth is 1..1; predrilledDepth is 1..1 but nillable.
    assert columns == {"predrilled_depth": True, "final_depth": False}


def test_a_table_that_repeats_is_keyed_by_seq_and_its_children_refer_to_it():
    layout = build("cpt")
    assert layout.table("geotechnical_cpt_survey").key == ["bro_id"]
    assert layout.table("dissipation_test").key == ["bro_id", "seq"]
    result = layout.table("dissipation_test_result")
    assert result.parent_key == ["bro_id", "dissipation_test_seq"]


def test_rows_are_numbered_in_document_order_under_their_parent():
    layout = build("cpt")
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
    rows = project(layout, parsed, "CPT1")
    assert [(r["seq"], r["penetration_length"]) for r in rows["dissipation_test"]] == [
        (1, 3.0),
        (2, 7.0),
    ]
    assert [
        (r["seq"], r["dissipation_test_seq"]) for r in rows["dissipation_test_result"]
    ] == [
        (1, 1),
        (2, 1),
        (3, 2),
    ]
    assert rows["additional_investigation"] == []
