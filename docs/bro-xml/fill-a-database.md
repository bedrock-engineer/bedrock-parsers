# Fill a database or GeoPackage with BRO-XML files

The Python package `bro-xml-parser` reads BRO-XML files into Arrow tables, and has the SQL that creates those
tables in a database, with their keys. It does not connect to a database itself: the database's own Python
package does that. There is an example for each:

| You want | Example | Needs, next to `bro-xml-parser` |
|---|---|---|
| A map in QGIS | [GeoPackage](#geopackage-and-sqlite) | Nothing |
| A database in one file, for analysis | [DuckDB](#duckdb) | `duckdb` |
| A database that several people use | [Postgres](#postgres) | `adbc-driver-postgresql` |
| A SQLite database | [GeoPackage](#geopackage-and-sqlite), which is one | Nothing |

- `to_arrow("cpt", files)` gives every table by its name in the database, such as `cpt_dissipation_test`. A
  table comes after the ones it points to, so you can load them in this order.
- `sql("cpt")` gives the SQL that creates those tables, in DuckDB or Postgres. Tables that are already there stay.
  The tables go into the default database schema.
- `geopackage_sql("cpt")` gives the same for a GeoPackage.
- `views_sql(["cpt", "bhrgt"])` gives the SQL that creates [views](#the-views) over the tables of several BRO types.

The examples below load CPTs and BHR-GTs. Loading the same file again adds nothing. A file
that can't be read, or that misses a [required value](bro-keywords.md#required-values), gives a Python warning and is left out.

## GeoPackage and SQLite

A GeoPackage is a SQLite database that QGIS can open. Python can already write one, so this needs no other
package:

```python
import json
import sqlite3
import struct
from pathlib import Path

from bro_xml_parser import geopackage_sql, to_arrow

files = {
    "cpt": Path("cpt").glob("*.xml"),
    "bhrgt": Path("bhrgt").glob("*.xml"),
}


def point(x, y):
    """A point in ETRS89 (EPSG:4258), as a GeoPackage stores it."""
    return struct.pack("<2sBBiBIdd", b"GP", 0, 1, 4258, 1, 1, x, y)


sqlite3.register_adapter(list, json.dumps)  # SQLite has no lists
connection = sqlite3.connect("ground_investigation.gpkg")
connection.create_function("point", 2, point)
for bro_type, paths in files.items():
    connection.executescript(geopackage_sql(bro_type))
    for name, rows in to_arrow(bro_type, paths).items():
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
- **There are no [views](#the-views)**, because each BRO type is a layer of its own.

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
for bro_type, paths in files.items():
    connection.execute(sql(bro_type))
    for name, rows in to_arrow(bro_type, paths).items():
        connection.register("rows", rows)
        connection.execute(f"insert or ignore into {name} by name select * from rows")
connection.execute(views_sql(files))
```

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
    for bro_type, paths in files.items():
        cursor.executescript(sql(bro_type))
        for name, rows in to_arrow(bro_type, paths).items():
            columns = ", ".join(rows.column_names)
            cursor.adbc_ingest("new_rows", rows, mode="create", temporary=True)
            cursor.execute(
                f"insert into {name} ({columns}) select {columns} from new_rows "
                "on conflict do nothing"
            )
            cursor.execute("drop table new_rows")
    cursor.executescript(views_sql(files))
    connection.commit()
```

## The views

`views_sql` creates `bro_location` and `bro_registration_history`. They put the BRO types that you name together, see
[BRO relational schema](bro-relational-schema.md#the-views-that-put-bro-types-together).

- **Leave them out** if you don't need them. The tables work without them.
- **Create the tables first**, for each BRO type that you name.
- **To add a BRO type later**, run `views_sql` again with all of them.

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

cpt = to_arrow("cpt", Path("cpt").glob("*.xml"))["cpt"].to_pandas()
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
select bro_id, bro_type
from bro_location
where delivered_location_epsg = 'EPSG:28992'
  and st_dwithin(st_point(delivered_location_x, delivered_location_y), st_point(121500, 487000), 100)
```

## Delete an object

Delete its rows from the last table to the first, because each table comes after the ones it points to. Leave out
`source_file`, which has a row per file:

```python
tables = [name for name in to_arrow("cpt", []) if name != "source_file"]
for name in reversed(tables):
    connection.execute(f"delete from {name} where object_hash = ?", [object_hash])
```
