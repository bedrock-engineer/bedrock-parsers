"""What `to_arrow` and the schemas in the package give, for files and for bytes."""

import re

import pytest
from bro_xml_parser import relational_schema, sql, to_arrow, types


def test_the_tables_come_parents_first_with_the_source_files_in_front(examples):
    tables = to_arrow("cpt", examples("cpt"))
    schema = relational_schema("cpt")
    assert list(tables) == [
        "source_file",
        *(table["name"] for table in schema["tables"]),
    ]
    files = examples("cpt")
    assert tables["source_file"]["file_name"].to_pylist() == [f.name for f in files]
    assert tables["source_file"]["content"][0].as_py() == files[0].read_bytes()
    assert tables["cpt"].num_rows == len(files)


def test_a_file_can_be_a_path_or_a_name_with_its_content(examples):
    file, *_ = examples("cpt")
    from_path = to_arrow("cpt", file)
    assert from_path == to_arrow("cpt", str(file))
    assert from_path == to_arrow("cpt", [(file.name, file.read_bytes())])


def test_files_with_the_same_data_give_one_object(examples):
    file, *_ = examples("cpt")
    content = file.read_bytes()
    # the second is the same file, the third another file with the same data
    files = [("a.xml", content), ("b.xml", content), ("c.xml", content + b"\n")]
    tables = to_arrow("cpt", files)
    source_file = tables["source_file"]
    assert source_file["file_name"].to_pylist() == ["a.xml", "c.xml"]
    assert len(set(source_file["object_hash"].to_pylist())) == 1
    assert tables["cpt"].num_rows == 1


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
    (warning,) = row["warnings"]
    assert reason in warning
    assert all(table.num_rows == 0 for table in tables.values())


@pytest.mark.parametrize("points", [None, "duckdb-spatial", "postgis"])
@pytest.mark.parametrize("bro_type", types())
def test_the_sql_creates_the_tables_that_to_arrow_gives_and_no_other(bro_type, points):
    created = re.findall(
        r"^create table if not exists (\w+)", sql(bro_type, points), re.MULTILINE
    )
    assert created == list(to_arrow(bro_type, []))


def test_the_database_fills_in_when_a_file_was_loaded():
    assert "loaded_at" not in to_arrow("cpt", [])["source_file"].column_names
    assert "loaded_at timestamptz not null default" in sql("cpt")


def test_an_unknown_bro_type_or_database_names_the_ones_there_are():
    assert "cpt" in types()
    with pytest.raises(ValueError, match="No BRO type CPT, only bhrg, bhrgt, cpt"):
        to_arrow("CPT", [])
    with pytest.raises(
        ValueError, match="No points for mysql, only for duckdb-spatial"
    ):
        sql("cpt", "mysql")
