"""The SQL files and the copies in each parser, against what schemagen generates."""

import re

import pytest
from bro_xml_schemagen.copy_to_parsers import copied, files
from bro_xml_schemagen.paths import PARSER_SCHEMAS, SQL
from bro_xml_schemagen.relational_schemas import names, read
from bro_xml_schemagen.sql.generator import FLAVORS, sql


@pytest.mark.parametrize("flavor", FLAVORS)
@pytest.mark.parametrize("name", names())
def test_the_committed_sql_is_what_the_relational_schema_gives(name, flavor):
    committed = (SQL / flavor / f"{name}.sql").read_text(encoding="utf-8")
    assert committed == sql(read(name), flavor)


@pytest.mark.parametrize("name", names())
def test_every_index_has_a_name_of_its_own_that_postgres_does_not_cut_off(name):
    created = re.findall(
        r"^create index if not exists (\w+)", sql(read(name), "postgis"), re.MULTILINE
    )
    tables = [table.name for table in read(name).tables]
    assert len(set(created + tables)) == len(created + tables)
    assert [index for index in created if len(index) > 63] == []


@pytest.mark.parametrize("parser", PARSER_SCHEMAS, ids=lambda p: p.parent.name)
def test_each_parser_has_a_copy_of_what_schemagen_generates(parser):
    in_parser, generated = files(parser), copied()
    assert sorted(in_parser) == sorted(generated)
    different = [path for path in generated if in_parser[path] != generated[path]]
    assert different == [], "run `just schemas`"
