"""What `tables` and the schemas in the package give, for files and for bytes."""

import re
import warnings
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, date, datetime

import pyarrow as pa
import pytest
from bro_xml_parser import (
    Parser,
    geopackage_sql,
    object_schema,
    relational_schema,
    tables,
    tables_sql,
    types,
    views_sql,
)


def test_the_tables_come_parents_first_with_the_source_files_in_front(examples):
    found = tables(examples("cpt"))
    schema = relational_schema("cpt")
    assert list(found) == [
        "source_file",
        *(table["name"] for table in schema["tables"]),
    ]
    files = examples("cpt")
    assert found["source_file"]["file_name"].to_pylist() == [f.name for f in files]
    assert found["source_file"]["content"][0].as_py() == files[0].read_bytes()
    assert found["cpt"].num_rows == len(files)


def test_a_file_can_be_a_path_or_a_name_with_its_content(examples):
    file, *_ = examples("cpt")
    from_path = tables(file)
    assert from_path == tables(str(file))
    assert from_path == tables([(file.name, file.read_bytes())])
    assert from_path == tables((file.name, file.read_bytes()))


def test_a_tuple_of_two_paths_is_two_files(examples):
    files = tuple(examples("cpt")[:2])
    assert tables(files) == tables(list(files))


def test_files_of_every_bro_registration_type_can_be_read_together(
    examples, example_tables
):
    # the BRO registration types mixed, and not in the order of the tables
    files = [
        file
        for bro_registration_type in types()
        for file in examples(bro_registration_type)
    ]
    found = tables(sorted(files, key=lambda file: file.name, reverse=True))
    of_file = {
        row["file_name"]: row["bro_registration_type"]
        for row in found["source_file"].to_pylist()
    }
    assert of_file == {file.name: file.parent.name for file in files}
    names = ["source_file"]
    for bro_registration_type in types():
        for name, rows in example_tables(bro_registration_type).items():
            if name != "source_file":
                names.append(name)
                order = [
                    (column, "ascending")
                    for column in primary_key(bro_registration_type, name)
                ]
                assert sorted_by(found[name], order) == sorted_by(rows, order), name
    assert list(found) == names


def sorted_by(table: pa.Table, order: list[tuple[str, str]]) -> pa.Table:
    """`table` in `order`. Arrow sorts no dictionary, so the object hash is sorted as text."""
    i = table.schema.get_field_index("object_hash")
    if i >= 0:
        text = table.column(i).cast(pa.string())
        table = table.set_column(i, table.field(i).with_type(pa.string()), text)
    return table.sort_by(order)


def primary_key(bro_registration_type: str, name: str) -> list[str]:
    for table in relational_schema(bro_registration_type)["tables"]:
        if table["name"] == name:
            return table["primaryKey"]
    raise KeyError(name)


def test_the_sql_of_several_bro_registration_types_has_the_tables_of_each_once():
    def created(statements: str) -> list[str]:
        return re.findall(
            r"^create table if not exists (\w+)", statements, re.MULTILINE
        )

    for function in tables_sql, geopackage_sql:
        both = created(function(["cpt", "bhrgt", "cpt"]))
        assert len(both) == len(set(both))
        assert set(both) == {*created(function("cpt")), *created(function("bhrgt"))}


def dispatch_document(namespace: str, content: bytes) -> bytes:
    uri = f"http://www.broservices.nl/xsd/{namespace}".encode()
    return b'<dispatchDocument xmlns="%s">%s</dispatchDocument>' % (uri, content)


def rejection(reason: bytes) -> bytes:
    """BRO's response to a request it rejects, with the reason."""
    return (
        b"""<dispatchCharacteristicsResponse
        xmlns:brocom="http://www.broservices.nl/xsd/brocommon/3">
      <brocom:responseType>rejection</brocom:responseType>
      <brocom:rejectionReason>%s</brocom:rejectionReason>
    </dispatchCharacteristicsResponse>"""
        % reason
    )


def test_files_with_the_same_data_give_one_object(examples):
    file, *_ = examples("cpt")
    content = file.read_bytes()
    # the second is the same file, the third another file with the same data
    files = [("a.xml", content), ("b.xml", content), ("c.xml", content + b"\n")]
    found = tables(files)
    source_file = found["source_file"]
    assert source_file["file_name"].to_pylist() == ["a.xml", "c.xml"]
    assert len(set(source_file["object_hash"].to_pylist())) == 1
    assert found["cpt"].num_rows == 1


@pytest.mark.parametrize(
    ("content", "bro_registration_type", "reason"),
    [
        (b"not xml", None, "The file is not XML"),
        (b"<other/>", None, "Root element not found"),
        (rejection(b"Te veel objecten"), None, "BRO rejected the request: Te veel"),
        (b"<dispatchDocument/>", None, "namespace of dispatchDocument: none"),
        (dispatch_document("dssfr/2.0", b"<SFR_O/>"), None, "xsd/dssfr/2.0"),
        (dispatch_document("dscpt/1.1", b"<BRO_DO/>"), "cpt", "holds BRO_DO"),
        (dispatch_document("dsgmw/1.1", b"<BRO_DO/>"), "gmw", "holds BRO_DO"),
        (dispatch_document("dscpt/1.1", b""), "cpt", "dispatchDocument is empty"),
        (dispatch_document("dscpt/1.1", b"<CPT_O>"), None, "The file is not XML"),
    ],
)
def test_a_file_that_can_not_be_read_is_only_a_source_file(
    content, bro_registration_type, reason
):
    with pytest.warns(
        UserWarning, match=f"x.xml is left out of the tables. .*{reason}"
    ):
        found = tables([("x.xml", content)])
    (row,) = found.pop("source_file").to_pylist()
    assert (row["content"], row["object_hash"]) == (content, None)
    assert row["bro_registration_type"] == bro_registration_type
    assert (bro_registration_type in found) if bro_registration_type else not found
    (warning,) = row["warnings"]
    assert reason in warning
    assert all(table.num_rows == 0 for table in found.values())


def without(content: bytes, element: str) -> bytes:
    """The file without one of its elements."""
    left, times = re.subn(
        rf"<((?:\w+:)?{element})\b.*?</\1>".encode(), b"", content, flags=re.DOTALL
    )
    assert times == 1
    return left


@pytest.mark.parametrize(
    ("bro_registration_type", "element"),
    [
        ("cpt", "qualityRegime"),
        ("cpt", "deliveredLocation"),
        ("gmw", "deliveredLocation"),
        ("gmw", "deliveredVerticalPosition"),
        ("gmw", "standardizedLocation"),
    ],
)
def test_a_file_without_a_required_value_is_left_out_and_the_others_are_not(
    bro_registration_type, element, examples
):
    file = examples(bro_registration_type)[0]
    incomplete = without(file.read_bytes(), element)
    with pytest.warns(UserWarning, match="x.xml is left out of the tables"):
        found = tables([("x.xml", incomplete), (file.name, file.read_bytes())])
    assert found[bro_registration_type].num_rows == 1
    left_out, loaded = found["source_file"].to_pylist()
    assert left_out["warnings"] == [f"Required value missing: {element}"]
    assert (left_out["object_hash"], loaded["warnings"]) == (None, [])


def test_a_date_with_a_time_is_in_utc_and_one_that_can_be_partial_is_text(examples):
    found = tables(examples("cpt")[0])
    cpt = found["cpt"]

    assert cpt.schema.field("object_registration_time").type == pa.timestamp(
        "us", tz="UTC"
    )
    assert cpt["object_registration_time"][0].as_py() == datetime(
        2017, 1, 13, 14, 22, 13, tzinfo=UTC
    )
    assert cpt.schema.field("research_report_date").type == pa.string()


def test_a_date_that_is_always_whole_is_a_date(examples):
    frd = tables(examples("frd"))["frd"]

    assert frd.schema.field("research_first_date").type == pa.date32()
    assert date(1985, 1, 28) in frd["research_first_date"].to_pylist()


def test_the_time_of_a_groundwater_level_is_a_timestamp(examples):
    point = tables(examples("gld"))["gld_point"]

    assert point.schema.field("time").type == pa.timestamp("us", tz="UTC")
    assert point["time"].null_count == 0


def test_a_value_that_is_in_no_table_gives_a_warning(examples):
    file = examples("cpt")[0]
    start = b"<conePenetrometerSurvey"
    before, after = file.read_bytes().split(start)
    tag, inside = after.split(b">", 1)
    feature = (
        b'<sampledFeature xmlns="http://www.opengis.net/sampling/2.0" '
        b'xmlns:x="http://www.w3.org/1999/xlink" x:href="urn:a"/>'
    )
    changed = before + start + tag + b">" + feature + inside
    found = tables([file, ("x.xml", changed)])
    # the CPT is still in the tables
    assert found["cpt"].num_rows == 2
    as_it_is, with_the_value = found["source_file"]["warnings"].to_pylist()
    assert as_it_is == []
    assert with_the_value == [
        "Not in the tables: conePenetrometerSurvey/sampledFeature"
    ]


def values_in(node, name: str = "") -> Iterator[str]:
    """The name of the object property of each value in an object, at any level."""
    if isinstance(node, list):
        for item in node:
            yield from values_in(item, name)
    elif isinstance(node, dict) and "code" in node:
        yield name
    elif isinstance(node, dict):
        for inside, value in node.items():
            yield from values_in(value, inside)
    elif node is not None:
        yield name


@pytest.mark.parametrize("bro_registration_type", types())
def test_every_value_of_an_object_is_in_a_table(
    bro_registration_type, examples, example_tables
):
    parser = Parser(object_schema(bro_registration_type))
    in_objects = Counter(
        name
        for file in examples(bro_registration_type)
        for name in values_in(parser.parse(file.read_bytes()).object)
    )
    in_tables = Counter()
    for table in relational_schema(bro_registration_type)["tables"]:
        for column in table["columns"]:
            # a column without an object path is part of a key
            inside, _, name = column.get("objectPath", "").rpartition("/")
            # a code counts once, also when its code list has a column too
            if name and not (inside and name == "codeSpace"):
                cells = example_tables(bro_registration_type)[table["name"]][
                    column["name"]
                ]
                in_tables[name] += sum(
                    len(cell) if isinstance(cell, list) else 1
                    for cell in cells.drop_null().to_pylist()
                )
    assert +in_tables == in_objects


@pytest.mark.parametrize("bro_registration_type", types())
def test_no_example_misses_a_required_value(bro_registration_type, examples):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        tables(examples(bro_registration_type))


@pytest.mark.parametrize("bro_registration_type", types())
def test_the_sql_creates_the_tables_that_tables_gives_and_no_other(
    bro_registration_type, example_tables
):
    created = re.findall(
        r"^create table if not exists (\w+)",
        tables_sql(bro_registration_type),
        re.MULTILINE,
    )
    assert created == list(example_tables(bro_registration_type))


def test_the_database_fills_in_when_a_file_was_loaded():
    assert "loaded_at" not in tables([])["source_file"].column_names
    assert "loaded_at timestamptz not null default" in tables_sql("cpt")


def test_an_unknown_bro_registration_type_names_the_ones_there_are():
    assert "cpt" in types()
    with pytest.raises(
        ValueError, match="No BRO registration type CPT, only bhrg, bhrgt, cpt"
    ):
        tables_sql("CPT")
    with pytest.raises(ValueError, match="No BRO registration type CPT"):
        geopackage_sql(["cpt", "CPT"])
    with pytest.raises(ValueError, match="No BRO registration type CPT"):
        views_sql(["CPT"])


def test_a_view_has_the_bro_registration_types_asked_for_that_have_its_columns():
    def bro_registration_types(statements: str) -> dict[str, list[str]]:
        views = statements.split("create or replace view ")[1:]
        return {
            view.split()[0]: re.findall(r"'(\w+)' as bro_registration_type", view)
            for view in views
        }

    assert bro_registration_types(views_sql(["gmw", "cpt", "gld"])) == {
        "bro_location": ["gmw", "cpt"],
        "bro_registration_history": ["gmw", "cpt", "gld"],
    }
    assert bro_registration_types(views_sql(["gld"])) == {
        "bro_registration_history": ["gld"]
    }
    assert views_sql([]) == ""


def created(statements: str) -> list[str]:
    return re.findall(r"^create table if not exists (\w+)", statements, re.MULTILINE)


@pytest.mark.parametrize("bro_registration_type", types())
def test_the_sql_with_every_table_is_the_sql_of_the_bro_type(bro_registration_type):
    names = [
        table["name"] for table in relational_schema(bro_registration_type)["tables"]
    ]
    for function in tables_sql, geopackage_sql:
        assert function(bro_registration_type, tables=names) == function(
            bro_registration_type
        )


def test_the_tables_asked_for_come_with_those_they_lie_in(examples):
    every = tables(examples("cpt"))
    found = tables(examples("cpt"), tables=["cpt_dissipation_test_result"])
    names = [
        "source_file",
        "cpt",
        "cpt_dissipation_test",
        "cpt_dissipation_test_result",
    ]
    assert list(found) == names
    for name in names:
        assert found[name] == every[name], name
    for function in tables_sql, geopackage_sql:
        statements = function("cpt", tables=["cpt_dissipation_test_result"])
        ours = [name for name in created(statements) if not name.startswith("gpkg_")]
        assert ours == names


def test_a_table_asked_for_is_there_without_rows(examples):
    found = tables(examples("cpt"), tables=["bhrgt_layer", "cpt"])
    assert found["bhrgt_layer"].num_rows == 0
    assert (
        found["bhrgt_layer"].schema == tables(examples("bhrgt"))["bhrgt_layer"].schema
    )
    assert created(tables_sql(["bhrgt", "cpt"], tables=["bhrgt_layer", "cpt"])) == list(
        found
    )


def test_a_table_that_is_not_there_is_refused_with_what_is():
    with pytest.raises(
        ValueError, match="no table cpt_results: did you mean cpt_result"
    ):
        tables([], tables=["cpt_results"])
    with pytest.raises(
        ValueError, match="no table x. The tables of a BRO registration type are in"
    ):
        tables_sql("cpt", tables=["x"])
    with pytest.raises(ValueError, match="bhrgt_layer is not a table of cpt"):
        tables_sql("cpt", tables=["bhrgt_layer"])


def test_the_files_left_out_give_one_warning_together(examples):
    unreadable = [(f"x{n}.xml", f"<not xml {n}".encode()) for n in range(7)]
    with warnings.catch_warnings(record=True) as given:
        warnings.simplefilter("always")
        found = tables([*unreadable, *examples("cpt")])
    (warning,) = given
    message = str(warning.message)
    assert message.startswith("7 files are left out of the tables")
    assert "x0.xml: The file is not XML" in message
    assert message.endswith("; and 2 more")
    assert sum(1 for row in found["source_file"].to_pylist() if row["warnings"]) >= 7


def test_files_with_the_same_name_are_counted_each(examples):
    with warnings.catch_warnings(record=True) as given:
        warnings.simplefilter("always")
        tables([("x.xml", b"<one"), ("x.xml", b"<two")])
    (warning,) = given
    assert str(warning.message).startswith("2 files are left out of the tables")
