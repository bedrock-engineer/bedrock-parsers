"""The SQL files and the copies in each parser, against what schemagen generates."""

import re

import pytest
from bro_xml_schemagen.copy_to_parsers import copied, files
from bro_xml_schemagen.paths import PARSER_SCHEMAS, SQL
from bro_xml_schemagen.relational_schemas import names as relational_schema_names
from bro_xml_schemagen.sql import generate, names

GENERATED = {path: text for name in names() for path, text in generate(name).items()}


def test_the_committed_sql_is_what_the_relational_schemas_give():
    committed = {path: text.decode() for path, text in files(SQL).items()}
    assert sorted(committed) == sorted(GENERATED)
    assert [path for path in GENERATED if committed[path] != GENERATED[path]] == []


def test_every_table_and_index_has_a_name_of_its_own_that_postgres_does_not_cut_off():
    created = [
        name
        for path, text in GENERATED.items()
        # a GeoPackage has the same tables
        if not path.startswith("geopackage/")
        for name in re.findall(
            r"^create (?:table|index) if not exists (\w+)", text, re.MULTILINE
        )
    ]
    assert len(set(created)) == len(created)
    assert [name for name in created if len(name) > 63] == []


def test_a_geopackage_has_the_same_tables_and_indexes():
    def created(text: str) -> list[str]:
        return re.findall(
            r"^create (?:table|index) if not exists (\w+)", text, re.MULTILINE
        )

    for name in relational_schema_names():
        geopackage = GENERATED[f"geopackage/{name}.sql"]
        assert created(geopackage) == created(GENERATED[f"{name}.sql"])


@pytest.mark.parametrize("parser", PARSER_SCHEMAS, ids=lambda p: p.parent.name)
def test_each_parser_has_a_copy_of_what_schemagen_generates(parser):
    in_parser, generated = files(parser), copied()
    assert sorted(in_parser) == sorted(generated)
    different = [path for path in generated if in_parser[path] != generated[path]]
    assert different == [], "run `just schemas`"
