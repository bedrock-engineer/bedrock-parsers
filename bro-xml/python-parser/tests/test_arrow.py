"""What `to_arrow` and the schemas in the package give, for files and for bytes."""

from pathlib import Path

import duckdb
import pytest
from bro_xml_parser import relational_schema, to_arrow, types

TESTDATA = Path(__file__).resolve().parents[2] / "testdata"
CPTS = sorted((TESTDATA / "cpt").glob("*.xml"))


def test_the_tables_come_parents_first_with_the_source_files_in_front():
    tables = to_arrow("cpt", CPTS)
    assert list(tables) == [
        "source_file",
        "source_file_warning",
        *(table["name"] for table in relational_schema("cpt")["tables"]),
    ]
    source_file = tables["source_file"]
    assert source_file["file_name"].to_pylist() == [f.name for f in CPTS]
    assert source_file["content"][0].as_py() == CPTS[0].read_bytes()
    assert tables["geotechnical_cpt_survey"].num_rows == len(CPTS)


def test_a_file_can_be_a_path_or_a_name_with_its_content():
    file = CPTS[0]
    from_path = to_arrow("cpt", file)
    assert from_path == to_arrow("cpt", str(file))
    assert from_path == to_arrow("cpt", [(file.name, file.read_bytes())])


def test_files_with_the_same_data_give_one_object():
    content = CPTS[0].read_bytes()
    # the second is the same file, the third another file with the same data
    files = [("a.xml", content), ("b.xml", content), ("c.xml", content + b"\n")]
    tables = to_arrow("cpt", files)
    source_file = tables["source_file"]
    assert source_file["file_name"].to_pylist() == ["a.xml", "c.xml"]
    assert len(set(source_file["object_hash"].to_pylist())) == 1
    assert tables["geotechnical_cpt_survey"].num_rows == 1


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b"not xml", "The file is not XML"),
        (b"<other/>", "Root element not found"),
        (b"<dispatchDocument><BRO_DO/></dispatchDocument>", "holds BRO_DO"),
    ],
)
def test_a_file_that_can_not_be_read_is_only_a_source_file(content, reason):
    tables = to_arrow("cpt", [("x.xml", content)])
    (row,) = tables.pop("source_file").to_pylist()
    assert (row["content"], row["object_hash"]) == (content, None)
    (warning,) = tables.pop("source_file_warning").to_pylist()
    assert warning["warning_index"] == 1
    assert reason in warning["warning"]
    assert all(table.num_rows == 0 for table in tables.values())


def test_the_database_fills_in_when_a_file_was_loaded():
    assert "loaded_at" not in to_arrow("cpt", [])["source_file"].column_names


def test_an_unknown_bro_type_names_the_ones_there_are():
    assert "cpt" in types()
    with pytest.raises(ValueError, match="No BRO type CPT, only bhrg, bhrgt, cpt"):
        to_arrow("CPT", [])


def test_a_dataframe_library_joins_the_tables_by_their_keys():
    tables = to_arrow("cpt", CPTS)
    connection = duckdb.connect()
    for name, table in tables.items():
        connection.register(name, table)
    joined = connection.execute(
        "select count(distinct s.bro_id) from geotechnical_cpt_survey s "
        "join source_file f using (object_hash)"
    ).fetchone()
    assert joined == (len(CPTS),)
