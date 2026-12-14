# bro-xml

BRO/XML → one object schema per BRO type → parsers and tables.

`schemagen/` is self-contained: from BRO's XSDs and what BRO publishes beside them
(SWE records, catalogue facts), it generates `schemagen/output/`, the contract. Everything else here only
consumes that contract, as a TS or Python code generator elsewhere would.

```
bro-xml/
├── schemagen/                         XSD + SWE records → object schema
│   ├── input/
│   │   ├── bro/<type>.json              one per type: BRO's XSD, the registration object in it, and
│   │   │                                  BRO's facts beside the XSD, each cited (records, elements, ids, notUsed)
│   │   └── crs.json                     the CRSs a BRO location can be in, and their axis order (cited)
│   ├── src/  tests/
│   ├── keywords/                       by hand, part of the contract: the bro: keywords
│   │   ├── bro.meta.schema.json          a JSON Schema every object schema must pass
│   │   └── READER.md                     what a reader does with each keyword
│   └── output/                         generated and committed: the contract
│       ├── schemas/<type>.schema.json    just schemas
│       └── refcodes/<domain>.json        BRO's code lists the schemas name (just refcodes)
├── python_parser/                     reads BRO/XML with an object schema (bro_xml_parser)
├── tables/                            object schema → layout → Postgres
│   ├── input/
│   │   ├── apis.json                    per type: BRO's REST API, where the corpus is sampled from
│   │   └── choices/<type>.json          ours: table names, fields left out (each with its reason)
│   ├── src/  tests/
│   ├── views/<type>.sql                by hand: the views engineers open
│   └── output/                         generated and committed
│       ├── layouts/<type>.json           uv run bro-tables layout <type>
│       ├── ddl/<type>.sql                uv run bro-tables layout <type>
│       └── profile/<type>.profile.json   uv run bro-tables profile <type>
├── testdata/                          real BRO documents, for every component's tests
│   ├── <type>/*.xml                     picked by hand
│   └── corpus/                          sampled from BRO's API (uv run bro-tables corpus <type>):
│                                        the documents (<type>.tar.zst), the picks, BRO's characteristics
└── docs/                              PARSERS.md, LOADING.md, reference/ (PDOK GeoPackages)
```

Tests fail when a committed schema, layout or DDL differs from what the code
generates. The code lists and the profile are not checked that way: both come
from BRO's services, which change. The Postgres tests run only when
`BRO_TABLES_POSTGRES` holds a database URI (`postgresql://bro@localhost:54329/bro`). Downloads (XSDs, SWE records, code
lists, API responses) are cached in `.cache/` at the repo root.
