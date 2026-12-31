# Read BRO-XML files for one analysis

`entries(files)` reads BRO-XML files into one Arrow table per BRO registration type, with a row for each BRO entry.
What lies in a list in the entry, such as the results of a CPT or the layers of a borehole, is a list in its row. So
nothing needs a key: there is no `object_hash`, and no table to join back.

```python
from pathlib import Path

from bro_xml_parser import entries

found = entries(Path("bro-xml").glob("*.xml"))
found["cpt"]
found["bhrgt"]
```

## Entries or tables?

| You want | Use |
|---|---|
| A database that keeps BRO data, loaded again when it changes | [`tables`](fill-a-database.md) |
| A map in QGIS, or tables in Postgres | [`tables`](fill-a-database.md) |
| Data frames for one analysis, made again on each run | `entries` |

`tables` is made for a database: every row has the `object_hash`, which makes loading a file again add nothing, and
keeps a corrected entry beside the one it corrects. `entries` doesn't decide which version of an entry counts: the
same file twice gives two rows, and two versions of an entry give a row each. If that matters, choose the files before
you read them, for example by the times in the registration history of a
[search](bro-data-quirks.md#a-search-gives-a-summary-which-leaves-out-values-that-its-xsd-requires).

Both hold the same values, of the same types: `entries` is made from the relational schema too.

## What a row looks like

- **The names are those of the object schema**, such as `conePenetrometerSurvey` and `coneResistance`, as in
  [BRO object schema](bro-object-schema.md).
- **A list is a list**, such as `cptResult`, with a struct for each item. **What can be absent is a struct**, which is
  null when it is absent, such as `additionalInvestigation`.
- **A code is its code**, as in the tables: `ISO22476D1` for the `cptStandard`, not the code list with it.
- **A value inside another lies beside it**, under their names in one. The reason that a date is void is beside the date:
  `researchReportDate` and `researchReportDateVoidReason`. At most one of the two has a value.
- **The field `source`** has the name of the file, `fileName`, and the `warnings`, what could not be read in it.
- **The metadata of a field** has the `unit`, the `codeList` and the `description` of its value, where it has one: `MPa`
  for `coneResistance`. Polars and DuckDB don't show it, pyarrow and Parquet keep it.

A file that can't be read is left out, and one Python warning names the files that are left out, with their reasons.
Values that are in no table, because BRO doesn't use them, are in no entry either: a file that has one says so in its
`warnings`.

## Examples

The results of each CPT, with polars:

```python
import polars as pl

cpt = pl.from_arrow(found["cpt"])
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

The layers of each borehole, with their soil:

```python
layers = (
    pl.from_arrow(found["bhrgt"])
    .select(
        "broId",
        log=pl.col("boreholeSampleDescription").struct.field("descriptiveBoreholeLog"),
    )
    .explode("log")
    .select("broId", layer=pl.col("log").struct.field("layer"))
    .explode("layer")
    .unnest("layer")
    .drop_nulls("upperBoundary")
    .select(
        "broId",
        "upperBoundary",
        "lowerBoundary",
        soilName=pl.col("soil").struct.field("geotechnicalSoilName"),
    )
)
```

`explode` gives an entry without layers one row with nulls, which `drop_nulls` leaves out.

The same results with DuckDB, which reads the Arrow table as it is:

```python
import duckdb

cpt = found["cpt"]
duckdb.sql("""
    select broId, result.depth, result.coneResistance
    from (select broId, unnest(conePenetrometerSurvey.conePenetrationTest.cptResult) as result from cpt)
""")
```

## How the rows are made

The [relational schema](../relational-schema.md) says what the row holds:

1. **A column is a value**, at its object path below the object of its table.
2. **A table is where a list or an object lies**, at its object path below the object of the table it points to. A
   table with an index of its own after the key of that table, such as `result_index`, is a list. One without is an
   object that can be absent.
3. **A shared table lies in each of its places**, at the object path of each of its foreign keys. Its index counts its
   rows in all places, so the object schema says whether it is a list.
4. **A column whose object path goes through the value of another column** lies beside that value, with the rest of its
   path added to the name: `/researchReportDate/voidReason` becomes `researchReportDateVoidReason`.
