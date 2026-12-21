"""The committed DDL of each type and database against what its relational schema gives."""

import pytest
from bro_xml_databases.paths import POSTGRES_DDL, SQLITE_DDL
from bro_xml_databases.postgres.ddl import ddl as postgres_ddl
from bro_xml_databases.sqlite.ddl import ddl as sqlite_ddl
from bro_xml_schemagen.relational_schemas import read, types


@pytest.mark.parametrize("name", types())
@pytest.mark.parametrize(
    ("folder", "ddl"), [(POSTGRES_DDL, postgres_ddl), (SQLITE_DDL, sqlite_ddl)]
)
def test_the_committed_ddl_is_what_the_relational_schema_gives(name, folder, ddl):
    assert (folder / f"{name}.sql").read_text(encoding="utf-8") == ddl(read(name))
