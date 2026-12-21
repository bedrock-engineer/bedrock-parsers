# Fill a database with BRO-XML files

The Python package `bro-xml-parser` reads BRO-XML files into Arrow tables, and has the SQL that creates those
tables in a database, with their keys. It does not connect to a database itself: the database's own Python
package does that.

- `to_arrow("cpt", files)` gives every table by its name in the database, such as `cpt_dissipation_test`. A
  table comes after the ones it points to, so you can load them in this order.
- `sql("cpt", "duckdb")` gives the SQL that creates those tables. Tables that are already there stay.
  They go into the default database schema.

There is SQL for four databases:

| Name | What you get |
|---|---|
| `duckdb`, `postgres` | The tables, with their keys |
| `duckdb-spatial`, `postgis` | The same, with a point for each location. Needs DuckDB's spatial extension, or PostGIS |

The examples below load CPTs and BHR-GTs. Loading the same file again adds nothing.

## DuckDB

```python
from pathlib import Path

import duckdb
from bro_xml_parser import sql, to_arrow

files = {
    "cpt": Path("cpt").glob("*.xml"),
    "bhrgt": Path("bhrgt").glob("*.xml"),
}

connection = duckdb.connect("ground_investigation.duckdb")
connection.execute("install spatial; load spatial")
for bro_type, paths in files.items():
    connection.execute(sql(bro_type, "duckdb-spatial"))
    for name, rows in to_arrow(bro_type, paths).items():
        connection.register("rows", rows)
        connection.execute(f"insert or ignore into {name} by name select * from rows")
```

Load the spatial extension each time you open this database. Without it, you can only read the columns that are not
points.

## Postgres

This uses [ADBC](https://arrow.apache.org/adbc/), which loads Arrow tables into Postgres
(`adbc-driver-postgresql`).

```python
from pathlib import Path

import adbc_driver_postgresql.dbapi as postgres
from bro_xml_parser import sql, to_arrow

files = {
    "cpt": Path("cpt").glob("*.xml"),
    "bhrgt": Path("bhrgt").glob("*.xml"),
}

with postgres.connect("postgresql://…") as connection, connection.cursor() as cursor:
    cursor.execute("create extension if not exists postgis")
    for bro_type, paths in files.items():
        cursor.executescript(sql(bro_type, "postgis"))
        for name, rows in to_arrow(bro_type, paths).items():
            columns = ", ".join(rows.column_names)
            cursor.adbc_ingest("new_rows", rows, mode="create", temporary=True)
            cursor.execute(
                f"insert into {name} ({columns}) select {columns} from new_rows "
                "on conflict do nothing"
            )
            cursor.execute("drop table new_rows")
    connection.commit()
```

## The files themselves

The first table, `source_file`, holds every file, with what the parser could not read in it. See
[Relational schema](../relational-schema.md#the-source-files). To leave it out, skip `source_file` in the loop.

To delete a CPT from Postgres, delete its row in `cpt`: its rows in the other CPT tables go with it. DuckDB can't do that, so there you delete the rows of each table, starting with the last one.
