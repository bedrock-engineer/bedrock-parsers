# How it works

A ground investigation file is read in two steps: first into nested objects, then
into related tables, which refer to each other with keys. A schema describes what
the result of each step looks like.

Two programs do the work:

```
source format ───► object schema ───► relational schema       schemagen
                         │                    │
                         ▼                    ▼
file ────────────────► objects ─────────► related tables      parser
           parse               build tables
```

**schemagen** generates the schemas. We run it when the source format or one of our
rules changes.

1. **Generate the object schema** from what the source format publishes about itself,
   such as an XSD. It says what one parsed object looks like, and where in the file
   each value is.
2. **Generate the relational schema** from the object schema, by fixed rules. It says
   which tables, columns and keys the objects become.

**The parser** reads files. It needs the schemas, but not schemagen.

3. **Parse** a file into an object, using the object schema.
4. **Build tables** from one or more objects, using the relational schema.

The schemas are committed to the repo, so the diff shows what a change does to the
output.

Not every format needs all four steps. An AGS file already holds related tables, so
the parser reads it into tables directly, without an object schema.

## What works today

Only BRO-XML, for CPT, BHR-GT, BHR-G, GMW, GMN, GLD, GAR and FRD:

| Step | Status |
|---|---|
| 1. Generate the object schema | Works |
| 2. Generate the relational schema | Works, in schemagen: `bro-xml/schemagen/output/relational_schemas/` |
| 3. Parse | Works, in Python |
| 4. Build tables | Rows in Python (`bro_xml_parser.project`), loaded into Postgres (`bro-xml/databases`). Both read the relational schema files. Joost's notebook puts them in DuckDB |

## The documents

- [Glossary](glossary.md): the words we use
- [Relational schema](relational-schema.md): the rules that turn objects into tables

About BRO-XML:

- [BRO object schema](bro-xml/bro-object-schema.md): how it is generated, and how to write
  a parser that uses it
- [BRO relational schema](bro-xml/bro-relational-schema.md): the shared tables, the names
  and the exceptions
- [BRO data quirks](bro-xml/bro-data-quirks.md): what real BRO files hold that the XSD does not
  tell you

A document outside `bro-xml/` only says things that hold for every format, and uses BRO
as an example at most.

## Working on the repo

The code needs [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/). `just`
lists the recipes:

| Recipe | What it does |
|---|---|
| `just test` | Runs every test |
| `just lint`, `just format` | Checks or fixes the code style |
| `just schemas [types]` | Generates the object schemas |
| `just refcodes` | Downloads the code lists that the object schemas name |
| `just expected [types]` | Rewrites the expected output of every test document |

When you change how something works, update its document in the same commit.
