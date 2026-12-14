"""The SQL of each task in `tables/tasks/<type>.sql`, run against a database.

    bro-tables tasks <type> <postgres URI>

Runs every task, then again under EXPLAIN ANALYZE, and reports its row count and
execution time.
"""

from __future__ import annotations

import re

import adbc_driver_postgresql.dbapi as adbc

from .paths import TABLES

TASK = re.compile(r"^-- task: (\S+)\n(.*?)(?=^-- task: |\Z)", re.DOTALL | re.MULTILINE)


def tasks(name: str) -> dict[str, str]:
    text = (TABLES / "tasks" / f"{name}.sql").read_text(encoding="utf-8")
    return {
        task: "\n".join(line for line in body.splitlines() if not line.startswith("--"))
        .strip()
        .rstrip(";")
        for task, body in TASK.findall(text)
    }


# ADBC sends a query as COPY (…) TO STDOUT, which EXPLAIN cannot be part of.
EXPLAIN = """create function pg_temp.explain_analyze(query text) returns setof text
language plpgsql as $$
declare line text;
begin
  for line in execute 'explain (analyze, format text) ' || query loop
    return next line;
  end loop;
end $$"""


def run(name: str, uri: str) -> list[dict]:
    result = []
    with adbc.connect(uri) as connection, connection.cursor() as cursor:
        cursor.execute(EXPLAIN)
        for task, sql in tasks(name).items():
            cursor.execute(sql)
            rows = len(cursor.fetchall())
            cursor.execute(
                "select * from pg_temp.explain_analyze($1)", parameters=(sql,)
            )
            plan = "\n".join(r[0] for r in cursor.fetchall())
            time = re.search(r"Execution Time: ([\d.]+) ms", plan)
            result.append(
                {
                    "task": task,
                    "rows": rows,
                    "ms": float(time.group(1)) if time else None,
                }
            )
    return result


def main(argv: list[str]) -> None:
    name, uri = argv
    for r in run(name, uri):
        print(f"{r['task']:16s} {r['rows']:7d} rows {r['ms']:9.2f} ms")
