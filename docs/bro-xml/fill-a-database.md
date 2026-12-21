# Fill a database with BRO-XML files

The Python package `bro-xml-parser` reads BRO-XML files into Arrow tables, and has the SQL that creates those
tables in a database, with their keys. It does not connect to a database itself: the database's own Python
package does that.

- `to_arrow("cpt", files)` gives every table by its name in the database, such as `cpt_dissipation_test`. A
  table comes after the ones it points to, so you can load them in this order.
- `sql("cpt")` gives the SQL that creates those tables, in DuckDB or Postgres. Tables that are already there stay.
  The tables go into the default database schema.
- `sql("cpt", points="duckdb-spatial")` and `sql("cpt", points="postgis")` give the same, but then `cpt` also
  has its locations as points. They need DuckDB's spatial extension, or PostGIS. A GMN, GLD, GAR or FRD has no
  location, so there `points` changes nothing.
- `views_sql(["cpt", "bhrgt"])` gives the SQL that creates [views](#the-views) over the tables of several BRO types.

The examples below load CPTs and BHR-GTs. Loading the same file again adds nothing. A file
that can't be read, or that misses a [required value](bro-keywords.md#required-values), gives a Python warning and is left out.

## DuckDB

```python
from pathlib import Path

import duckdb
from bro_xml_parser import sql, to_arrow, views_sql

files = {
    "cpt": Path("cpt").glob("*.xml"),
    "bhrgt": Path("bhrgt").glob("*.xml"),
}

connection = duckdb.connect("ground_investigation.duckdb")
connection.execute("install spatial; load spatial")
for bro_type, paths in files.items():
    connection.execute(sql(bro_type, points="duckdb-spatial"))
    for name, rows in to_arrow(bro_type, paths).items():
        connection.register("rows", rows)
        connection.execute(f"insert or ignore into {name} by name select * from rows")
connection.execute(views_sql(files, points="duckdb-spatial"))
```

Load the spatial extension each time you open this database. Without it, you can only read the columns that are not
points.

## Postgres

This uses [ADBC](https://arrow.apache.org/adbc/), which loads Arrow tables into Postgres
(`adbc-driver-postgresql`).

```python
from pathlib import Path

import adbc_driver_postgresql.dbapi as postgres
from bro_xml_parser import sql, to_arrow, views_sql

files = {
    "cpt": Path("cpt").glob("*.xml"),
    "bhrgt": Path("bhrgt").glob("*.xml"),
}

with postgres.connect("postgresql://…") as connection, connection.cursor() as cursor:
    cursor.execute("create extension if not exists postgis")
    for bro_type, paths in files.items():
        cursor.executescript(sql(bro_type, points="postgis"))
        for name, rows in to_arrow(bro_type, paths).items():
            columns = ", ".join(rows.column_names)
            cursor.adbc_ingest("new_rows", rows, mode="create", temporary=True)
            cursor.execute(
                f"insert into {name} ({columns}) select {columns} from new_rows "
                "on conflict do nothing"
            )
            cursor.execute("drop table new_rows")
    cursor.executescript(views_sql(files, points="postgis"))
    connection.commit()
```

## The views

`views_sql` creates `bro_location` and `bro_registration_history`. They put the BRO types that you name together, see
[BRO relational schema](bro-relational-schema.md#the-views-that-put-bro-types-together).

- **Leave them out** if you don't need them. The tables work without them.
- **Create the tables first**, for each BRO type that you name, and use the same `points`.
- **To add a BRO type later**, run `views_sql` again with all of them.

## The files themselves

The first table, `source_file`, holds every file, with what the parser could not read in it. See
[Relational schema](../relational-schema.md#the-source-files). To leave it out, skip `source_file` in the loop.

## Queries

Every CPT within 100 m of a spot in RD, in DuckDB with the spatial extension:

```sql
select bro_id, bro_type
from bro_location
where delivered_location_epsg = 'EPSG:28992'
  and st_dwithin(delivered_location, st_point(121500, 487000), 100)
```

## Delete an object

Delete its rows from the last table to the first, because each table comes after the ones it points to. Leave out
`source_file`, which has a row per file:

```python
tables = [name for name in to_arrow("cpt", []) if name != "source_file"]
for name in reversed(tables):
    connection.execute(f"delete from {name} where object_hash = ?", [object_hash])
```
