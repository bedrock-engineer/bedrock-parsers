"""Which of a layout's constraints the corpus breaks, and how often.

Projects every corpus document and evaluates each not-null in DuckDB, so all violations show at once, with the documents and quality regimes they
occur in, instead of Postgres stopping at the first.
"""

from __future__ import annotations

import duckdb
import pyarrow as pa
from bro_xml_parser import NotTheRegistrationObject, Parser

from .corpus import documents
from .layout import Layout, build
from .paths import object_schema
from .project import arrow, project


def projected(name: str, layout: Layout):
    parser = Parser(object_schema(name))
    rows: dict[str, list[dict]] = {}
    regimes: dict[str, str] = {}
    for bro_id, xml in documents(name):
        try:
            parsed = parser.parse(xml)
        except NotTheRegistrationObject:
            continue
        regimes[bro_id] = parsed.get("qualityRegime") or ""
        for table, table_rows in project(layout, parsed, bro_id).items():
            rows.setdefault(table, []).extend(table_rows)
    return arrow(layout, rows), regimes


def violations(name: str) -> list[dict]:
    layout = build(name)
    tables, regimes = projected(name, layout)
    con = duckdb.connect()
    con.register(
        "regime", pa.table({"bro_id": list(regimes), "regime": list(regimes.values())})
    )
    result = []
    for table in layout.tables:
        con.register(table.name, tables[table.name])
        for column in table.columns:
            tests = []
            if not column.nullable:
                tests.append(("not null", f"t.{column.name} is null"))
            for kind, condition in tests:
                rows = con.execute(
                    f"""select count(*), count(distinct t.bro_id),
                    list(distinct r.regime), min(t.{column.name}), max(t.{column.name})
                    from "{table.name}" t join regime r using (bro_id) where {condition}"""
                ).fetchall()[0]
                if rows[0]:
                    result.append(
                        {
                            "table": table.name,
                            "column": column.name,
                            "constraint": kind,
                            "rows": rows[0],
                            "documents": rows[1],
                            "regimes": sorted(rows[2]),
                            "min": rows[3],
                            "max": rows[4],
                        }
                    )
    return result
