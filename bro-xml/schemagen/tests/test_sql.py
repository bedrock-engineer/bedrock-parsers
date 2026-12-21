"""The SQL files and the copies in each parser, against what schemagen generates."""

import re

import pytest
from bro_xml_schemagen.copy_to_parsers import copied, files
from bro_xml_schemagen.paths import PARSER_SCHEMAS, SQL
from bro_xml_schemagen.sql import generate, names

GENERATED = {path: text for name in names() for path, text in generate(name).items()}


def test_the_committed_sql_is_what_the_relational_schemas_give():
    committed = {path: text.decode() for path, text in files(SQL).items()}
    assert sorted(committed) == sorted(GENERATED)
    assert [path for path in GENERATED if committed[path] != GENERATED[path]] == []


def test_a_bro_type_with_a_location_has_three_files_that_differ_only_in_the_points():
    for suffix in ("-duckdb-spatial", "-postgis"):
        with_points = [p for p in GENERATED if p.endswith(f"{suffix}.sql")]
        assert with_points == [
            f"{name}{suffix}.sql" for name in ("bhrg", "bhrgt", "cpt", "gmw")
        ]
        for path in with_points:
            plain = GENERATED[path.replace(suffix, "")].splitlines()
            lines = GENERATED[path].splitlines()
            assert [line for line in plain if line not in lines] == []
            more = [line for line in lines if line not in plain]
            assert all("geometry" in line or "using gist" in line for line in more), (
                more
            )


def test_every_table_and_index_has_a_name_of_its_own_that_postgres_does_not_cut_off():
    created = [
        name
        for path, text in GENERATED.items()
        if not path.endswith(("-duckdb-spatial.sql", "-postgis.sql"))
        for name in re.findall(
            r"^create (?:table|index) if not exists (\w+)", text, re.MULTILINE
        )
    ]
    assert len(set(created)) == len(created)
    assert [name for name in created if len(name) > 63] == []


@pytest.mark.parametrize("parser", PARSER_SCHEMAS, ids=lambda p: p.parent.name)
def test_each_parser_has_a_copy_of_what_schemagen_generates(parser):
    in_parser, generated = files(parser), copied()
    assert sorted(in_parser) == sorted(generated)
    different = [path for path in generated if in_parser[path] != generated[path]]
    assert different == [], "run `just schemas`"
