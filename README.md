# bedrock-parsers
Tools to parse ground investigation data from BRO-XML, GEF, AGS, to objects, arrow tables or DuckDB

## Pipeline

1. XSD → object schema (JSON Schema), generated, with minimal hand-written input.
2. Object schema → relational schema (the source-native tables), by a fixed convention. AGS's data dictionary enters here.
3. Object schema → parsers (TS, Python, Rust, DuckDB extension), which interpret the schema.
4. Parsers → nested STRUCT, stored first and typed from the object schema.
5. Relational schema → everything else: unnest views, DDL, Pydantic, Frictionless/ODCS/LinkML, data dictionary.

## Repository

`ags/` and `shared/` don't exist yet.

```
bedrock-parsers/
├── bro-xml/                           see bro-xml/README.md
│   ├── schemagen/                     XSD → object schema: the contract, in schemagen/output/
│   ├── python_parser/                 reads BRO/XML with an object schema
│   ├── tables/                        object schema → relational schema → Postgres
│   ├── testdata/                      real BRO documents
│   └── docs/
├── ags/                               same shape; schemagen reads the AGS dictionary
└── shared/                            placeholder for code the formats will share
```

- Generated output is committed, so a new BRO XSD or code list shows up as a diff. A test fails when a committed object schema, relational schema or DDL is stale.
- `just schemas` regenerates `bro-xml/schemagen/output/schemas/`; `just refcodes` fetches the code lists they name.
- `just test` runs every test suite. The Postgres tests are skipped unless `BRO_TABLES_POSTGRES` holds a database URI.
