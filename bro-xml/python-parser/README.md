# bro-xml-parser

Reads BRO-XML files into Python objects, into tables that refer to each other with keys, or into a table with a row
for each BRO entry. BRO-XML is the format of the Dutch key registry of the subsurface, the
[BRO](https://basisregistratieondergrond.nl/).

```
pip install bro-xml-parser
```

It reads eight BRO registration types:

| BRO registration type | What it is |
|---|---|
| `cpt` | Cone penetration test |
| `bhrgt` | Geotechnical borehole |
| `bhrg` | Geological borehole |
| `gmw` | Groundwater monitoring well |
| `gmn` | Groundwater monitoring network |
| `gld` | Groundwater level measurements |
| `gar` | Groundwater composition measurements |
| `frd` | Formation resistance measurements |

**This is a first version.** The names of tables and columns can still change between versions, so pin the version you use.

## Files into tables

`tables` reads files of any of these BRO registration types into [Arrow](https://arrow.apache.org/) tables, which
Polars, pandas, DuckDB and many other tools can use:

```python
from pathlib import Path

from bro_xml_parser import tables

found = tables(Path("bro-xml").glob("*.xml"))
found["cpt"]
found["cpt_dissipation_test"]
```

You get every table of each BRO registration type that is among the files, also when it is empty. The table
`source_file` has the files themselves, with what the parser could not read in them.

## Files for one analysis

`entries` reads files into one table per BRO registration type, with a row for each BRO entry. What lies in a list,
such as the results of a CPT, is a list in its row, so there are no keys and nothing to join:

```python
from pathlib import Path

import polars as pl
from bro_xml_parser import entries

cpt = pl.from_arrow(entries(Path("bro-xml").glob("*.xml"))["cpt"])
samples = (
    cpt.select(
        "broId",
        result=pl.col("conePenetrometerSurvey")
        .struct.field("conePenetrationTest")
        .struct.field("cptResult"),
    )
    .explode("result")
    .unnest("result")
)
```

Use `tables` for a database that keeps the data, and `entries` for data frames that you make again on each run. See
[Read BRO-XML files for one analysis](https://github.com/bedrock-engineer/bedrock-parsers/blob/main/docs/bro-xml/entries.md).

## Files into a database

The package also has the SQL that creates those tables in DuckDB, Postgres or a GeoPackage, with their keys. This
fills a DuckDB database (`pip install duckdb`):

```python
from pathlib import Path

import duckdb
from bro_xml_parser import tables, tables_sql, types, views_sql

found = tables(Path("bro-xml").glob("*.xml"))
bro_registration_types = [name for name in types() if name in found]

connection = duckdb.connect("ground_investigation.duckdb")
connection.execute(tables_sql(bro_registration_types))
for name, rows in found.items():
    connection.register("rows", rows)
    connection.execute(f"insert or ignore into {name} by name select * from rows")
connection.execute(views_sql(bro_registration_types))
```

`views_sql` adds the view `bro_location`, with the location of every CPT, borehole and monitoring well.

[Fill a database or GeoPackage](https://github.com/bedrock-engineer/bedrock-parsers/blob/main/docs/bro-xml/fill-a-database.md)
has examples for Postgres and a GeoPackage for QGIS too.

## One file into an object

A `Parser` reads the files of one BRO registration type into a nested `dict`, with the same structure as the XML:

```python
from pathlib import Path

from bro_xml_parser import Parser, object_schema

parser = Parser(object_schema("cpt"))
parsed = parser.parse(Path("bro-xml/CPT000000179849.xml").read_bytes())
parsed.object
parsed.warnings
```

## More

- [Documentation](https://github.com/bedrock-engineer/bedrock-parsers/blob/main/docs/index.md)
- [Questions and bugs](https://github.com/bedrock-engineer/bedrock-parsers/issues)

Made by [Bedrock.engineer](https://bedrock.engineer). Apache 2.0 license.
