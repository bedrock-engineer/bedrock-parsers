"""The tables of each relational schema, the same for every database, made in SQLite."""

import pytest
from bro_xml_databases.tables import metadata
from bro_xml_schemagen.relational_schemas import read, types
from sqlalchemy import create_engine, insert, inspect
from sqlalchemy.exc import IntegrityError


@pytest.fixture
def engine():
    engine = create_engine("sqlite://")
    yield engine
    engine.dispose()


@pytest.mark.parametrize("name", types())
def test_every_table_of_the_relational_schema_is_made(engine, name):
    relational_schema = read(name)
    metadata(relational_schema).create_all(engine)
    assert set(inspect(engine).get_table_names()) == {
        t.name for t in relational_schema.tables
    }


def test_a_value_and_the_reason_it_is_missing_cannot_both_be_given(engine):
    relational_schema = read("cpt")
    meta = metadata(relational_schema)
    meta.create_all(engine)
    root = relational_schema.tables[0]
    row = {"object_hash": "a" * 64}
    for column in root.columns:
        if not column.nullable:
            row[column.name] = {"float64": 1.0, "bool": True}.get(column.type, "x")
    required = [c.columns for c in root.choice if not c.nullable]
    for columns in required:
        row[columns[0]] = "x"
    table = meta.tables[root.name]
    with engine.begin() as connection:
        connection.execute(insert(table).values(row))
    with pytest.raises(IntegrityError), engine.begin() as connection:
        both = dict.fromkeys(required[0], "x")
        connection.execute(
            insert(table).values({**row, "object_hash": "b" * 64, **both})
        )
