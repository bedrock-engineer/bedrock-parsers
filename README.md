# bedrock-parsers
Tools to parse ground investigation data from BRO-XML, GEF, AGS, to objects, arrow tables or DuckDB

## Pipeline

1. XSD → object schema (JSON Schema), generated, with minimal hand-written input.
2. Object schema → relational schema, by a fixed convention. AGS's data dictionary enters here.
3. Object schema → parsers (TS, Python, Rust, DuckDB extension), which interpret the schema.
4. Parsers → nested STRUCT, stored first and typed from the object schema.
5. Relational schema → everything else: unnest views, DDL, Pydantic, Frictionless/ODCS/LinkML, data dictionary.

## Layout

The layout we're working towards. The repo doesn't match it yet.

```
bedrock-parsers/
├── bro-xml/
│   ├── vocabulary/                    the bro: keywords: spec and meta-schema
│   ├── schemagen/                     XSD → object schema → relational schema
│   ├── schemas/                       both schemas per BRO type: generated, committed
│   ├── codegen/                       relational schema → DDL, Pydantic, Frictionless, ODCS, ...
│   ├── testdata/                      real XML documents, each with its expected output
│   └── python/  ts/  rust/  duckdb/   one parser per language
├── ags/                               same shape; schemagen/ reads the AGS dictionary
└── shared/                            placeholder for code the formats will share
```

- `schemas/` is committed, so a new BRO XSD shows up as a diff. Generated code isn't committed.
- `just schemas` regenerates `schemas/` and copies the files each parser needs into its package.
- `just test` checks that every parser turns `testdata/` into the expected output.
