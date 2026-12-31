# How it works

A ground investigation file is read in two steps: first into nested objects, then
into related tables, which refer to each other with keys. A schema describes what
the result of each step looks like.

The schemas come first, the parsers later. We first define the object schema and the relational
schema of a format. The parsers then follow straight from them: generated code where possible, and
documented rules where a schema can't say it.

```
schemagen   source format ──► object schema ───────► relational schema
                                    │                        │
                                 codegen                  codegen
                                    ▼                        ▼
parser      file ───────────────► parse ──► object ──► build tables ──► related tables
                                    ▲                        ▲
                            documented rules         documented rules
```

**schemagen** generates the schemas. We run it when the source format or one of our
rules changes.

- The **object schema** comes from what the source format publishes about itself, such as an
  XSD. It says what one parsed object looks like, and where in the file each value is.
- The **relational schema** comes from the object schema, by fixed rules. It says
  which tables, columns and keys the objects become. schemagen makes the SQL that creates those tables from it.

**The parser** reads files in two steps. Its package has a copy of the schemas and the SQL, so it does not need
schemagen.

- **Parse** reads a file into an object.
- **Build tables** makes related tables from one or more objects.
- **Build entries** puts the objects in one table per BRO registration type instead, a row per object, for one
  analysis. It follows the relational schema too, so it holds what the tables hold, without keys.

**Codegen** (planned) makes code from a schema, such as types. It is a decision per language: the Python parser has no generated code, and reads the
object schema while it runs.

**Documented rules** are what a schema can't say. They are written by hand, once per language.
To parse BRO-XML, for example, they say how to read a location, which is in
[BRO keywords](bro-xml/bro-keywords.md#locations). To build tables, they say how to make the
`object_hash`, which is in [Relational schema](relational-schema.md#the-object-hash).

Objects come before tables because they keep the structure of the file. Tables are easier to
query across many files.

The schemas are committed to the repo, so the diff shows what a change does to the
output.

Not every format needs all of this. An AGS file already holds related tables, so the parser
reads it into tables directly, without an object schema.

## Documentation table of contents

1. [BRO object schema](bro-xml/bro-object-schema.md): what is an object schema, and what does the parser
   return?
1. [schemagen](bro-xml/bro-schemagen.md): how is an object schema made from the XSD?
1. [BRO keywords and parsing rules](bro-xml/bro-keywords.md): how do you parse a file with an object
   schema, exactly?
1. [Relational schema](relational-schema.md): how do objects become tables, for every format?
1. [BRO relational schema](bro-xml/bro-relational-schema.md): which tables do BRO's objects become?
1. [BRO data quirks](bro-xml/bro-data-quirks.md): what is odd about BRO's API and data?
1. [Fill a database or GeoPackage](bro-xml/fill-a-database.md): how do you get BRO-XML files into QGIS, DuckDB, Postgres or
   SQLite?
1. [Read BRO-XML files for one analysis](bro-xml/entries.md): how do you get a row for each BRO entry, for polars or
   DuckDB?

## What works today

Only BRO-XML, for CPT, BHR-GT, BHR-G, GMW, GMN, GLD, GAR and FRD:

| Part | Status |
|---|---|
| Object schemas | Work |
| Relational schemas | Work |
| SQL | Works, for DuckDB, Postgres and GeoPackage (SQLite) |
| Parse | Works, in a first version in Python |
| Build tables | Works, in Python: `tables` gives Arrow tables |
| Build entries | Works, in Python: `entries` gives an Arrow table per BRO registration type, a row per BRO entry |
| Read a search | Works, in Python: `characteristics` reads BRO's response to a search, for CPT, BHR-GT, BHR-G and GMW |
| Codegen | Planned |

There are two marimo notebooks in `bro-xml/notebooks/`:

- `bro_xml_to_tables_mo.py` shows how to use the Python package: from one CPT, as an object and as tables, to a
  DuckDB database with the test files of every BRO registration type, on a map.
- `bro_xml_parser_vs_pdok_gpkg_mo.py` checks that our tables have every column of the GeoPackages that PDOK publishes. It
  needs those files.

An FRD can hold an electromagnetic measurement, but we have not found one that does, so no test
document covers that part of its object schema.
