# Arrow tables and databases

There are two ways to get the tables of BRO-XML files:

- **As Arrow tables**, with the parser alone (`bro-xml-parser`). Polars, pandas, DuckDB and most other
  dataframe libraries read them without a copy.
- **In a database**, with `bro-xml-databases`. It creates the tables with their keys, and loads the files into
  Postgres, SQLite or a GeoPackage.

Both give the same tables: those of the [relational schema](../relational-schema.md) of the BRO type, and
`source_file` and `source_file_warning`, with the files themselves.

## Arrow tables

`to_arrow("cpt", files)` reads files into a table each, by name. A file is a path, or a name with its content:

```python
from pathlib import Path

import polars as pl
from bro_xml_parser import to_arrow

tables = to_arrow("cpt", Path("cpt").glob("*.xml"))
surveys = pl.from_arrow(tables["geotechnical_cpt_survey"])
```

- `source_file` and `source_file_warning` come first, then the tables of the BRO type. Each table comes after
  the ones it points to.
- `source_file` has each file once. Files with the same data give one object, so their rows are there once.
- A file that the parser can't read is only in `source_file`, without an `object_hash`, and the reason is in
  `source_file_warning`.
- `loaded_at` is left out: a database fills it in.

The parser has its own copy of the object schemas and the relational schemas, so it needs nothing else:
`object_schema("cpt")`, `relational_schema("cpt")`, and `types()` for the BRO types it reads.

## A database

`bro-databases load` loads files into a database. It is a Postgres URI, or a SQLite file, which is a GeoPackage
when its name ends in `.gpkg`:

```
uv run bro-databases load cpt ground_investigation.gpkg cpt/
```

It creates the tables when they aren't there, from the relational schema (`bro-xml/databases/output/` has the
DDL of each). Then, per 200 files, in one transaction:

1. A file that is in `source_file` already is skipped, without parsing it.
2. The others are parsed, and kept in `source_file` with their warnings.
3. The rows of each object that is not in the tables yet are added.

When the relational schema changes, the tables are dropped, and made again from the files in `source_file`. No
file has to be fetched again. `--without-files` keeps no `source_file`: the tables can't be made again then.

Deleting a row deletes the rows that point to it (`on delete cascade`), so to delete an object, delete its row
in the first table.
