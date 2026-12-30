# Fill a database or GeoPackage with BRO-XML files

The Python package `bro-xml-parser` reads BRO-XML files into Arrow tables, and has the SQL that creates those
tables in a database, with their keys. It does not connect to a database itself: the database's own Python
package does that.

```
pip install bro-xml-parser
```

There is an example for each:

| You want | Example | Needs, next to `bro-xml-parser` |
|---|---|---|
| A map in QGIS | [GeoPackage](#geopackage-and-sqlite) | Nothing |
| A database in one file, for analysis | [DuckDB](#duckdb) | `duckdb` |
| A database that several people use | [Postgres](#postgres) | `adbc-driver-postgresql` |
| A SQLite database | [GeoPackage](#geopackage-and-sqlite), which is one | Nothing |

- `to_arrow(files)` gives every table by its name in the database, such as `cpt_dissipation_test`. The files can be of
  different BRO registration types. A table comes after the ones it points to, so you can load them in this order. Leave its
  `key` and `file_content` as they are: the SQL is for the object hash and needs the files, see
  [Keys](../relational-schema.md#keys).
- `sql(["cpt", "bhrgt"])` gives the SQL that creates those tables, in DuckDB or Postgres. Tables that are already there stay.
  The tables go into the default database schema.
- `geopackage_sql(["cpt", "bhrgt"])` gives the same for a GeoPackage.
- `views_sql(["cpt", "bhrgt"])` gives the SQL that creates [views](#the-views) over the tables of several BRO registration types.
- To leave tables out, give `to_arrow` and `tables_sql` the same `tables`, see [Only some tables](#only-some-tables).

The examples below load every file in the folder `bro-xml`, whatever its BRO registration type. The main table of a BRO
registration type has the name of the BRO registration type, so `bro_registration_types` is the list of those in the
folder. Loading the same file again adds nothing. A file that can't be read, or that misses a
[required value](bro-keywords.md#required-values), gives a Python warning and is left out.

## GeoPackage and SQLite

A GeoPackage is a SQLite database that QGIS can open. Python can already write one, so this needs no other
package:

```python
import json
import sqlite3
import struct
from datetime import date, datetime
from pathlib import Path

from bro_xml_parser import geopackage_sql, to_arrow, types


def point(x, y):
    """A point in ETRS89 (EPSG:4258), as a GeoPackage stores it."""
    return struct.pack("<2sBBiBIdd", b"GP", 0, 1, 4258, 1, 1, x, y)


def in_utc(time):
    """A date with a time, as a GeoPackage stores it: `2020-05-15T12:50:56.000Z`."""
    return time.isoformat(timespec="milliseconds").replace("+00:00", "Z")


tables = to_arrow(Path("bro-xml").glob("*.xml"))
bro_registration_types = [name for name in types() if name in tables]

# SQLite stores lists, dates and times as text
sqlite3.register_adapter(list, json.dumps)
sqlite3.register_adapter(date, date.isoformat)
sqlite3.register_adapter(datetime, in_utc)
connection = sqlite3.connect("ground_investigation.gpkg")
connection.create_function("point", 2, point)
connection.executescript(geopackage_sql(bro_registration_types))
for name, rows in tables.items():
    columns = rows.column_names
    connection.executemany(
        f"insert into {name} ({', '.join(columns)}) values (:{', :'.join(columns)}) "
        "on conflict do nothing",
        rows.to_pylist(),
    )
    if "standardized_location_x" in columns:
        connection.execute(
            f"update {name} set geom = point(standardized_location_x, standardized_location_y)"
        )
connection.commit()
connection.close()
```

Drag the file into QGIS and choose the layers you want. Every table is a layer, and those with a location, such as
`cpt`, are on the map.

To see the layers of a borehole when you click it, add the relations between the tables to your project once: **Project →
Properties → Relations → Discover Relations**.

- **A GMN, GLD, GAR or FRD is not on the map**, because it has no location of its own. It names its monitoring wells by
  `bro_id`, so join it to `gmw`.
- **Each table has a number, `fid`,** which a GeoPackage needs. The keys of the relational schema are there too.
- **There are no [views](#the-views)**, because each BRO registration type is a layer of its own.

## DuckDB

```python
from pathlib import Path

import duckdb
from bro_xml_parser import tables_sql, to_arrow, types, views_sql

tables = to_arrow(Path("bro-xml").glob("*.xml"))
bro_registration_types = [name for name in types() if name in tables]

connection = duckdb.connect("ground_investigation.duckdb")
connection.execute(tables_sql(bro_registration_types))
for name, rows in tables.items():
    connection.register("rows", rows)
    connection.execute(f"insert or ignore into {name} by name select * from rows")
connection.execute(views_sql(bro_registration_types))
```

## Postgres

This uses [ADBC](https://arrow.apache.org/adbc/), which loads Arrow tables into Postgres
(`adbc-driver-postgresql`).

```python
from pathlib import Path

import adbc_driver_postgresql.dbapi as postgres
from bro_xml_parser import tables_sql, to_arrow, types, views_sql

tables = to_arrow(Path("bro-xml").glob("*.xml"))
bro_registration_types = [name for name in types() if name in tables]

with postgres.connect("postgresql://…") as connection, connection.cursor() as cursor:
    cursor.executescript(tables_sql(bro_registration_types))
    for name, rows in tables.items():
        columns = ", ".join(rows.column_names)
        cursor.adbc_ingest("new_rows", rows, mode="create", temporary=True)
        cursor.execute(
            f"insert into {name} ({columns}) select {columns} from new_rows "
            "on conflict do nothing"
        )
        cursor.execute("drop table new_rows")
    cursor.executescript(views_sql(bro_registration_types))
    connection.commit()
```

## Only some tables

The results of a CPT are nearly all of its data. To leave them out, name the tables you do want, in `to_arrow`
and in `sql` or `geopackage_sql`:

```python
tables = ["cpt", "cpt_dissipation_test"]
connection.execute(tables_sql("cpt", tables=tables))
rows = to_arrow(Path("bro-xml").glob("*.xml"), tables=tables)
```

- **The tables that they lie in come along**, because their foreign keys point to them, and so does
  `source_file`. `cpt_dissipation_test_result` brings `cpt_dissipation_test` and `cpt`.
- **Give the names only**, not columns. `to_arrow` can leave columns out too, but a database would never get
  them: loading a file again adds nothing to the rows that are there.
- **To add a table later**, run `tables_sql` with it, and load the files again with it in `tables`. The rows of
  the other tables are there already, so only the new table gets rows. If you no longer have the
  files, they are in the column `content` of `source_file`.
- **The views** work with any tables, because they only use the main tables, which always come along.
- **A type checker knows the names** of the BRO registration types, tables and columns: an editor completes them, and
  pyright or mypy flags one that isn't there. Give a list or dict that you make beforehand its type, such as
  `tables: list[TableName] = [...]`, because a plain `list[str]` could hold any name.

## The views

`views_sql` creates `bro_location` and `bro_registration_history`. They put the BRO registration types that you name
together, see [BRO relational schema](bro-relational-schema.md#the-views-that-put-bro-registration-types-together).

- **Leave them out** if you don't need them. The tables work without them.
- **Create the tables first**, for each BRO registration type that you name.
- **To add files later**, run `views_sql` with every BRO registration type in the database, not only those of the new
  files. It replaces the views.

## Points

A location is three columns: `_x`, `_y` and `_epsg`. Only a GeoPackage also has a point. If you need points somewhere else, make
them with your own tool.

- **`standardized_location`** is always in ETRS89 (EPSG:4258), with the longitude as x.
- **`delivered_location`** is mostly in RD (EPSG:28992), but not always. Look at `delivered_location_epsg` before you make one
  layer of them.

In PostGIS, add a column that the database fills in, with an index:

```sql
create extension if not exists postgis;
alter table cpt add column standardized_location geometry(Point, 4258)
  generated always as (st_setsrid(st_makepoint(standardized_location_x, standardized_location_y), 4258)) stored;
create index on cpt using gist (standardized_location);
```

DuckDB can't add such a column to a table that is already there, so make a view:

```sql
install spatial;
load spatial;
create view location_point as
select *, st_setcrs(st_point(standardized_location_x, standardized_location_y), 'EPSG:4258') as standardized_location
from bro_location;
```

GeoPandas needs no database:

```python
from pathlib import Path

import geopandas
from bro_xml_parser import to_arrow

cpt = to_arrow(Path("bro-xml").glob("*.xml"))["cpt"].to_pandas()
points = geopandas.points_from_xy(
    cpt["standardized_location_x"], cpt["standardized_location_y"]
)
cpt = geopandas.GeoDataFrame(cpt, geometry=points, crs="EPSG:4258")
```

## The files themselves

The first table, `source_file`, holds every file, with what the parser could not read in it. See
[Relational schema](../relational-schema.md#the-source-files). To leave it out, skip `source_file` in the loop.

## Queries

Every CPT and BHR-GT within 100 m of a spot in RD, in DuckDB with the spatial extension or in PostGIS:

```sql
select bro_id, bro_registration_type
from bro_location
where delivered_location_epsg = 'EPSG:28992'
  and st_dwithin(st_point(delivered_location_x, delivered_location_y), st_point(121500, 487000), 100)
```

## Delete an object

Delete its rows from the last table to the first, because each table comes after the ones it points to.
`source_file` is not one of them, because it has a row per file:

```python
from bro_xml_parser import relational_schema

for table in reversed(relational_schema("cpt")["tables"]):
    connection.execute(
        f"delete from {table['name']} where object_hash = ?", [object_hash]
    )
```
