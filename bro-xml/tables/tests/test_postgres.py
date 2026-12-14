"""Loading the corpus into a real Postgres with PostGIS.

Runs when BRO_TABLES_POSTGRES holds the URI of a database the tests may drop and
create each type's schema in; skipped otherwise.
"""

import os
import tempfile
from pathlib import Path

import adbc_driver_postgresql.dbapi as adbc
import pytest
from bro_xml_parser import NotTheRegistrationObject, Parser
from bro_xml_tables.corpus import documents
from bro_xml_tables.coverage import stored
from bro_xml_tables.layout import build
from bro_xml_tables.load import files, load
from bro_xml_tables.paths import CORPUS, object_schema
from bro_xml_tables.project import project
from bro_xml_tables.reconcile import reconcile
from bro_xml_tables.tasks import run

URI = os.environ.get("BRO_TABLES_POSTGRES")
pytestmark = pytest.mark.skipif(not URI, reason="BRO_TABLES_POSTGRES is not set")
TYPES = sorted(p.name.removesuffix(".tar.zst") for p in CORPUS.glob("*.tar.zst"))


def query(sql: str) -> list[tuple]:
    with adbc.connect(URI) as connection, connection.cursor() as cursor:
        cursor.execute(sql)
        return cursor.fetchall()


@pytest.fixture(scope="module", params=TYPES)
def loaded(request):
    name = request.param
    layout = build(name)
    with adbc.connect(URI) as connection, connection.cursor() as cursor:
        cursor.execute(f"drop schema if exists {layout.schema} cascade")
        connection.commit()
    with tempfile.TemporaryDirectory() as directory:
        for bro_id, xml in documents(name):
            (Path(directory) / f"{bro_id}.xml").write_bytes(xml)
        report = load(name, URI, files([directory]))
        yield name, layout, report, directory


def test_every_document_loads(loaded):
    name, _, report, _ = loaded
    assert report.failed == []
    assert report.loaded + report.deregistered == len(documents(name))


def test_the_database_holds_every_value_the_projection_made(loaded):
    name, layout, _, _ = loaded
    parser = Parser(object_schema(name))
    expected = {}
    for bro_id, xml in documents(name):
        try:
            parsed = parser.parse(xml)
        except NotTheRegistrationObject:
            continue
        for path, count in stored(layout, project(layout, parsed, bro_id)).items():
            expected[path] = expected.get(path, 0) + count
    found = {}
    for table in layout.tables:
        counts = ", ".join(f"count({c.name})" for c in table.columns)
        row = query(f"select {counts} from {layout.schema}.{table.name}")[0]
        for column, count in zip(table.columns, row, strict=True):
            if count:
                found[f"{table.at}.{column.field}".strip(".")] = count
    assert found == expected


def test_loading_the_same_documents_again_changes_nothing(loaded):
    name, _, _, directory = loaded
    report = load(name, URI, files([directory]))
    assert (report.loaded, report.unchanged) == (0, len(documents(name)))


def test_a_new_layout_rebuilds_the_tables_from_the_stored_documents(loaded):
    name, layout, _, _ = loaded
    tables = [t.name for t in layout.tables]
    before = [query(f"select count(*) from {layout.schema}.{t}")[0][0] for t in tables]
    with adbc.connect(URI) as connection, connection.cursor() as cursor:
        cursor.execute(f"update {layout.schema}.layout set sha256 = 'an older layout'")
        connection.commit()
    load(name, URI, [])
    after = [query(f"select count(*) from {layout.schema}.{t}")[0][0] for t in tables]
    assert after == before


def test_every_task_runs(loaded):
    name, _, _, _ = loaded
    results = run(name, URI)
    assert all(r["ms"] is not None for r in results)
    assert all(r["rows"] > 0 for r in results)


def test_the_tables_agree_with_bros_own_summary_of_each_object(loaded):
    name, _, _, _ = loaded
    result = reconcile(URI, name)
    assert result["notInSummaries"] == []
    assert result["differences"] == []
