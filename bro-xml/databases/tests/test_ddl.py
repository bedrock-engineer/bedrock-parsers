"""The committed Postgres DDL of each type against what its relational schema gives."""

import pytest
from bro_xml_databases.paths import POSTGRES_DDL
from bro_xml_databases.postgres.ddl import ddl
from bro_xml_schemagen.relational_schemas import read, types


@pytest.mark.parametrize("name", types())
def test_the_committed_ddl_is_what_the_relational_schema_gives(name):
    assert (POSTGRES_DDL / f"{name}.sql").read_text(encoding="utf-8") == ddl(read(name))
