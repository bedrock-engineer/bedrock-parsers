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
  which tables, columns and keys the objects become.

**The parser** reads files in two steps. It needs the schemas, but not schemagen.

- **Parse** reads a file into an object.
- **Build tables** makes related tables from one or more objects.

**Codegen** makes code from a schema, such as types, or the SQL that creates the tables. It is
a choice per language: the Python parser has no generated code, and reads the schemas while it
runs. The Postgres DDL is generated from the relational schema.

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
1. [Arrow tables and databases](bro-xml/arrow-and-databases.md): how do you get the tables of BRO-XML files, as
   dataframes or in a database?
1. [BRO data quirks](bro-xml/bro-data-quirks.md): what is odd about BRO's API and data?

## What works today

Only BRO-XML, for CPT, BHR-GT, BHR-G, GMW, GMN, GLD, GAR and FRD:

| Part | Status |
|---|---|
| Object schemas | Work |
| Relational schemas | Work, in schemagen: `bro-xml/schemagen/output/relational-schemas/` |
| Parse | Works, in Python |
| Build tables | In Python: `bro_xml_parser.to_arrow` gives Arrow tables, which any dataframe library reads, and `bro-xml/databases` loads them into Postgres, SQLite or a GeoPackage. See [Arrow tables and databases](bro-xml/arrow-and-databases.md) |
| Codegen | The Postgres and SQLite DDL, in `bro-xml/databases/output/`. Nothing else yet |

The notebook is `bro-xml/notebooks/bro_struct_to_tables_mo.py`. It shows every table and column, loads the
test documents into DuckDB, and checks that no value is lost.

An FRD can hold an electromagnetic measurement, but we have not found one that does, so no test
document covers that part of its object schema.
