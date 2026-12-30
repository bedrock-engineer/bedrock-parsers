"""What `to_arrow` and the schemas in the package give, for files and for bytes."""

import itertools
import re
import warnings
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, date, datetime

import pyarrow as pa
import pytest
from bro_xml_parser import (
    OBJECT_HASH,
    Key,
    Parser,
    geopackage_sql,
    object_schema,
    relational_schema,
    tables_sql,
    to_arrow,
    types,
    views_sql,
)


def test_the_tables_come_parents_first_with_the_source_files_in_front(examples):
    tables = to_arrow(examples("cpt"))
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
    from_path = to_arrow(file)
    assert from_path == to_arrow(str(file))
    assert from_path == to_arrow([(file.name, file.read_bytes())])
    assert from_path == to_arrow((file.name, file.read_bytes()))


def test_a_tuple_of_two_paths_is_two_files(examples):
    files = tuple(examples("cpt")[:2])
    assert to_arrow(files) == to_arrow(list(files))


def test_files_of_every_bro_registration_type_can_be_read_together(
    examples, example_tables
):
    # the BRO registration types mixed, and not in the order of the tables
    files = [
        file
        for bro_registration_type in types()
        for file in examples(bro_registration_type)
    ]
    tables = to_arrow(sorted(files, key=lambda file: file.name, reverse=True))
    found = {
        row["file_name"]: row["bro_registration_type"]
        for row in tables["source_file"].to_pylist()
    }
    assert found == {file.name: file.parent.name for file in files}
    names = ["source_file"]
    for bro_registration_type in types():
        for name, rows in example_tables(bro_registration_type).items():
            if name != "source_file":
                names.append(name)
                order = [
                    (column, "ascending")
                    for column in primary_key(bro_registration_type, name)
                ]
                assert tables[name].sort_by(order) == rows.sort_by(order), name
    assert list(tables) == names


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
    """BRO's answer to a request it rejects, with the reason."""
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
    tables = to_arrow(files)
    source_file = tables["source_file"]
    assert source_file["file_name"].to_pylist() == ["a.xml", "c.xml"]
    assert len(set(source_file["object_hash"].to_pylist())) == 1
    assert tables["cpt"].num_rows == 1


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
        tables = to_arrow([("x.xml", content)])
    (row,) = tables.pop("source_file").to_pylist()
    assert (row["content"], row["object_hash"]) == (content, None)
    assert row["bro_registration_type"] == bro_registration_type
    assert (bro_registration_type in tables) if bro_registration_type else not tables
    (warning,) = row["warnings"]
    assert reason in warning
    assert all(table.num_rows == 0 for table in tables.values())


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
        tables = to_arrow([("x.xml", incomplete), (file.name, file.read_bytes())])
    assert tables[bro_registration_type].num_rows == 1
    left_out, loaded = tables["source_file"].to_pylist()
    assert left_out["warnings"] == [f"Required value missing: {element}"]
    assert (left_out["object_hash"], loaded["warnings"]) == (None, [])


def test_a_date_with_a_time_is_in_utc_and_one_that_can_be_partial_is_text(examples):
    tables = to_arrow(examples("cpt")[0])
    cpt = tables["cpt"]

    assert cpt.schema.field("object_registration_time").type == pa.timestamp(
        "us", tz="UTC"
    )
    assert cpt["object_registration_time"][0].as_py() == datetime(
        2017, 1, 13, 14, 22, 13, tzinfo=UTC
    )
    assert cpt.schema.field("research_report_date").type == pa.string()


def test_a_date_that_is_always_whole_is_a_date(examples):
    frd = to_arrow(examples("frd"))["frd"]

    assert frd.schema.field("research_first_date").type == pa.date32()
    assert date(1985, 1, 28) in frd["research_first_date"].to_pylist()


def test_the_time_of_a_groundwater_level_is_a_timestamp(examples):
    point = to_arrow(examples("gld"))["gld_point"]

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
    tables = to_arrow([file, ("x.xml", changed)])
    # the CPT is still in the tables
    assert tables["cpt"].num_rows == 2
    as_it_is, with_the_value = tables["source_file"]["warnings"].to_pylist()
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
        to_arrow(examples(bro_registration_type))


@pytest.mark.parametrize("bro_registration_type", types())
def test_the_sql_creates_the_tables_that_to_arrow_gives_and_no_other(
    bro_registration_type, example_tables
):
    created = re.findall(
        r"^create table if not exists (\w+)",
        tables_sql(bro_registration_type),
        re.MULTILINE,
    )
    assert created == list(example_tables(bro_registration_type))


def test_the_database_fills_in_when_a_file_was_loaded():
    assert "loaded_at" not in to_arrow([])["source_file"].column_names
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


BRO_ID = Key("bro_key", pa.string(), lambda parsed: parsed["broId"])


def numbered() -> Key:
    """A key that numbers the objects, from 1."""
    numbers = itertools.count(1)
    return Key("cpt_number", pa.int32(), lambda parsed: next(numbers))


def test_the_default_key_is_the_object_hash(examples):
    assert to_arrow(examples("cpt"), key=OBJECT_HASH) == to_arrow(examples("cpt"))


def test_a_key_of_your_own_is_the_first_column_of_every_key(examples):
    by_hash = to_arrow(examples("cpt"))
    tables = to_arrow(examples("cpt"), key=numbered())
    assert list(tables) == list(by_hash)
    for name, table in tables.items():
        assert "object_hash" not in table.column_names, name
        assert table.schema.field("cpt_number").type == pa.int32(), name
        assert table.num_rows == by_hash[name].num_rows, name
    assert tables["cpt"]["cpt_number"].to_pylist() == [1, 2, 3, 4]
    assert tables["source_file"]["cpt_number"].to_pylist() == [1, 2, 3, 4]
    # the rows of a list still point to their object
    assert set(tables["cpt_result"]["cpt_number"].to_pylist()) <= {1, 2, 3, 4}


def test_numbers_of_your_own_go_on_in_the_next_call(examples):
    key = numbered()
    first, *rest = examples("cpt")
    numbers = [to_arrow(first, key=key)["cpt"], to_arrow(rest, key=key)["cpt"]]
    assert [t["cpt_number"].to_pylist() for t in numbers] == [[1], [2, 3, 4]]


def test_a_key_of_your_own_needs_no_object_hash(examples, monkeypatch):
    def no_hash(parsed):
        raise AssertionError("the object hash was made")

    monkeypatch.setattr("bro_xml_parser.arrow.object_hash", no_hash)
    assert to_arrow(examples("cpt"), key=numbered())["cpt"].num_rows == 4


def test_a_key_that_is_already_a_column_is_refused():
    with pytest.raises(ValueError, match="bro_id is already a column"):
        to_arrow([], key=Key("bro_id", pa.string(), lambda parsed: ""))


def test_a_key_of_your_own_named_object_hash_is_refused():
    with pytest.raises(ValueError, match="object_hash is the name of the object hash"):
        to_arrow([], key=Key("object_hash", pa.string(), lambda parsed: ""))


def corrected(content: bytes) -> bytes:
    """The file as BRO gives it after a correction of the offset."""
    content = content.replace(
        b"<brocom:corrected>nee</brocom:corrected>",
        b"<brocom:corrected>ja</brocom:corrected>"
        b"<brocom:latestCorrectionTime>2026-05-01T10:00:00+02:00"
        b"</brocom:latestCorrectionTime>",
    )
    return content.replace(b'offset uom="m">10.577', b'offset uom="m">10.600')


@pytest.mark.parametrize("newest_first", [True, False])
def test_of_two_objects_with_one_key_the_newest_is_in_the_tables(
    examples, newest_first
):
    (original,) = [f for f in examples("cpt") if f.stem == "CPT000000200287"]
    files = [
        ("old.xml", original.read_bytes()),
        ("new.xml", corrected(original.read_bytes())),
    ]
    if newest_first:
        files.reverse()
    with pytest.warns(UserWarning, match="old.xml is left out of the tables"):
        tables = to_arrow(files, key=BRO_ID)
    (cpt,) = tables["cpt"].to_pylist()
    assert cpt["delivered_vertical_position_offset"] == 10.6
    rows = {row["file_name"]: row for row in tables["source_file"].to_pylist()}
    assert rows["old.xml"]["bro_key"] == rows["new.xml"]["bro_key"] == "CPT000000200287"
    assert rows["new.xml"]["warnings"] == []
    assert any("new.xml has newer data" in w for w in rows["old.xml"]["warnings"])


def test_of_two_objects_with_one_key_and_the_same_times_the_first_is_in_the_tables(
    examples,
):
    # the GMW as it was first delivered (GMW_PPO) and as it is now (GMW_PO)
    files = {f.name: f for f in examples("gmw")}
    first = files["GMW000000012500.xml"]
    second = files["GMW000000012500.GMW_PO.xml"]
    key = Key("gmw_key", pa.string(), lambda parsed: parsed["broId"])
    with pytest.warns(UserWarning, match=f"{second.name} is left out of the tables"):
        tables = to_arrow([first, second], key=key)
    (gmw,) = tables["gmw"].to_pylist()
    assert (
        gmw["registration_object"]
        == to_arrow(first)["gmw"]["registration_object"][0].as_py()
    )
    rows = {row["file_name"]: row for row in tables["source_file"].to_pylist()}
    assert any("is not older" in w for w in rows[second.name]["warnings"])


def test_the_content_of_the_files_can_be_left_out(examples):
    with_content = to_arrow(examples("cpt"))
    tables = to_arrow(examples("cpt"), file_content=False)
    source_file = tables.pop("source_file")
    assert "content" not in source_file.column_names
    assert source_file == with_content.pop("source_file").drop_columns(["content"])
    assert tables == with_content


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
    every = to_arrow(examples("cpt"))
    tables = to_arrow(examples("cpt"), tables=["cpt_dissipation_test_result"])
    names = [
        "source_file",
        "cpt",
        "cpt_dissipation_test",
        "cpt_dissipation_test_result",
    ]
    assert list(tables) == names
    for name in names:
        assert tables[name] == every[name], name
    for function in tables_sql, geopackage_sql:
        statements = function("cpt", tables=["cpt_dissipation_test_result"])
        ours = [name for name in created(statements) if not name.startswith("gpkg_")]
        assert ours == names


def test_only_the_columns_asked_for_are_made(examples):
    every = to_arrow(examples("cpt"))
    tables = to_arrow(examples("cpt"), tables={"cpt_result": ["depth"]})
    assert list(tables) == ["source_file", "cpt", "cpt_result"]
    # the table it lies in has all its columns
    assert tables["cpt"] == every["cpt"]
    # and it has the columns of its keys
    columns = ["object_hash", "result_index", "depth"]
    assert tables["cpt_result"] == every["cpt_result"].select(columns)


def test_the_columns_asked_for_can_be_with_a_key_of_your_own(examples):
    tables = to_arrow(
        examples("cpt"), key=BRO_ID, tables={"cpt_result": ["bro_key", "depth"]}
    )
    assert tables["cpt_result"].column_names == ["bro_key", "result_index", "depth"]


def test_the_object_hash_is_no_column_with_a_key_of_your_own():
    with pytest.raises(
        ValueError, match="cpt_result has no column object_hash: it has bro_key"
    ):
        to_arrow([], key=BRO_ID, tables={"cpt_result": ["object_hash", "depth"]})


def test_a_table_asked_for_is_there_without_rows(examples):
    tables = to_arrow(examples("cpt"), tables=["bhrgt_layer", "cpt"])
    assert tables["bhrgt_layer"].num_rows == 0
    assert (
        tables["bhrgt_layer"].schema
        == to_arrow(examples("bhrgt"))["bhrgt_layer"].schema
    )
    assert created(tables_sql(["bhrgt", "cpt"], tables=["bhrgt_layer", "cpt"])) == list(
        tables
    )


def test_a_table_or_column_that_is_not_there_is_refused_with_what_is():
    with pytest.raises(
        ValueError, match="no table cpt_results: did you mean cpt_result"
    ):
        to_arrow([], tables=["cpt_results"])
    with pytest.raises(
        ValueError, match="no table x. The tables of a BRO registration type are in"
    ):
        tables_sql("cpt", tables=["x"])
    with pytest.raises(ValueError, match="no column dept: did you mean depth"):
        to_arrow([], tables={"cpt_result": ["dept"]})
    with pytest.raises(
        ValueError, match="no column qc: it has object_hash, result_index"
    ):
        to_arrow([], tables={"cpt_result": ["qc"]})
    with pytest.raises(ValueError, match="bhrgt_layer is not a table of cpt"):
        tables_sql("cpt", tables=["bhrgt_layer"])


def test_the_files_left_out_give_one_warning_together(examples):
    unreadable = [(f"x{n}.xml", f"<not xml {n}".encode()) for n in range(7)]
    with warnings.catch_warnings(record=True) as given:
        warnings.simplefilter("always")
        tables = to_arrow([*unreadable, *examples("cpt")])
    (warning,) = given
    message = str(warning.message)
    assert message.startswith("7 files are left out of the tables")
    assert "x0.xml: The file is not XML" in message
    assert message.endswith("; and 2 more")
    assert sum(1 for row in tables["source_file"].to_pylist() if row["warnings"]) >= 7


def test_files_with_the_same_name_are_counted_each(examples):
    with warnings.catch_warnings(record=True) as given:
        warnings.simplefilter("always")
        to_arrow([("x.xml", b"<one"), ("x.xml", b"<two")])
    (warning,) = given
    assert str(warning.message).startswith("2 files are left out of the tables")
