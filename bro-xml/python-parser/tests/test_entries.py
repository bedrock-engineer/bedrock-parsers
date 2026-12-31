"""What `entries` gives: a row for each BRO entry, holding what `tables` holds."""

import warnings
from collections import Counter

import pyarrow as pa
import pytest
from bro_xml_parser import entries, tables, types
from bro_xml_parser.entries import Group, Leaf, arrow_schema, shape
from bro_xml_parser.files import relational_schema


def column_values(bro_registration_type: str, rows: list[dict]) -> Counter:
    """How often each value is in each column, as the entries hold them: (table, column,
    value). A column of an object that is absent holds None, as in its table."""
    found: Counter = Counter()

    def collect(group: Group, row: dict | None, table: str) -> None:
        for name, node in group.fields.items():
            item = None if row is None else row[name]
            if isinstance(node, Leaf):
                found[(table, node.column["name"], repr(item))] += 1
            elif isinstance(node, Group):
                collect(node, item, table)
            elif item is not None:
                for instance in item if node.many else [item]:
                    collect(node.shape, instance, node.table)

    main = relational_schema(bro_registration_type)["tables"][0]["name"]
    for row in rows:
        collect(shape(bro_registration_type), row, main)
    return found


def table_values(found: dict[str, pa.Table], bro_registration_type: str) -> Counter:
    """How often each value is in each column of the tables: (table, column, value)."""
    counted: Counter = Counter()
    for table in relational_schema(bro_registration_type)["tables"]:
        for column in table["columns"]:
            if "objectPath" in column:
                for item in found[table["name"]][column["name"]].to_pylist():
                    counted[(table["name"], column["name"], repr(item))] += 1
    return counted


@pytest.mark.parametrize("bro_registration_type", types())
def test_the_entries_hold_what_the_tables_hold(bro_registration_type, examples):
    files = examples(bro_registration_type)
    rows = entries(files)[bro_registration_type].to_pylist()
    assert column_values(bro_registration_type, rows) == table_values(
        tables(files), bro_registration_type
    )


def test_the_entries_of_real_documents_hold_what_the_tables_hold(
    corpus_type, documents
):
    files = documents(corpus_type)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # the documents that can't be read
        rows = entries(files)[corpus_type].to_pylist()
        found = tables(files)
    assert column_values(corpus_type, rows) == table_values(found, corpus_type)


def test_each_row_has_the_name_of_its_file_and_its_warnings(examples):
    files = examples("cpt")
    source = entries(files)["cpt"]["source"].to_pylist()
    assert [s["fileName"] for s in source] == [f.name for f in files]
    assert all(isinstance(s["warnings"], list) for s in source)


def test_a_list_is_a_list_and_what_can_be_absent_is_a_struct():
    schema = arrow_schema("cpt")
    assert pa.types.is_struct(schema.field("additionalInvestigation").type)
    survey = schema.field("conePenetrometerSurvey").type
    assert pa.types.is_list(survey.field("dissipationTest").type)
    assert pa.types.is_list(
        survey.field("conePenetrationTest").type.field("cptResult").type
    )


def test_a_value_read_from_inside_another_lies_beside_it(examples):
    schema = arrow_schema("cpt")
    assert schema.field("researchReportDate").type == pa.string()
    assert schema.field("researchReportDateVoidReason").type == pa.string()
    rows = entries(examples("cpt"))["cpt"].to_pylist()
    assert all(
        (row["researchReportDate"] is None)
        != (row["researchReportDateVoidReason"] is None)
        for row in rows
    )


def test_a_code_is_its_code(examples):
    (row, *_) = entries(examples("cpt"))["cpt"].to_pylist()
    assert isinstance(row["qualityRegime"], str)
    assert isinstance(row["cptStandard"], str)


def test_the_unit_and_the_code_list_are_in_the_metadata_of_a_field():
    survey = arrow_schema("cpt").field("conePenetrometerSurvey").type
    result = survey.field("conePenetrationTest").type.field("cptResult").type.value_type
    assert result.field("coneResistance").metadata[b"unit"] == b"MPa"
    standard = arrow_schema("cpt").field("cptStandard")
    assert standard.metadata[b"codeList"] == b"urn:bro:cpt:CPTStandard"


def test_a_shared_table_is_in_each_of_its_places():
    # a BHR-G soil lies in a layer, a layer component and a thin stratum
    log = arrow_schema("bhrg").field("boreholeSampleDescription").type
    layer = log.field("descriptiveBoreholeLog").type.value_type.field("layer").type
    soil = layer.value_type.field("soil").type
    component = layer.value_type.field("layerComponent").type.value_type.field("soil")
    assert pa.types.is_struct(soil)
    assert component.type == soil


def test_a_file_that_cant_be_read_is_left_out_with_a_warning(examples):
    file = examples("cpt")[0]
    with pytest.warns(UserWarning, match=r"1 file is left out of the entries\. x\.xml"):
        found = entries([("x.xml", b"<not/>"), file])
    assert found["cpt"]["source"].to_pylist()[0]["fileName"] == file.name


def test_the_same_file_twice_gives_two_rows(examples):
    file = examples("cpt")[0]
    assert entries([file, file])["cpt"].num_rows == 2


def test_files_of_several_types_give_a_table_for_each(examples):
    found = entries([examples("cpt")[0], examples("gmw")[0]])
    assert list(found) == ["cpt", "gmw"]
    assert found["cpt"].schema == arrow_schema("cpt")
