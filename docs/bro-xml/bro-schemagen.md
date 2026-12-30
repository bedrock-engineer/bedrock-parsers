# schemagen

schemagen generates the [object schema](bro-object-schema.md) of each BRO registration type from BRO's XSD, and
from what BRO publishes outside it. It is in `bro-xml/schemagen/`:

```
bro-xml/schemagen/
├── input/                              what the generator reads, see "The input"
│   ├── cpt-source.json                 and one for each other BRO registration type
│   ├── cpt-table-decisions.json        and one for each other BRO registration type that needs decisions
│   ├── bro-table-decisions.json        for the views that put BRO registration types together
│   ├── source-file-relational-schema.json   the table of the files themselves, by hand
│   ├── crs.json
│   └── keywords/                       the meta-schemas
├── relational-schema.schema.json       the format of a relational schema
├── src/bro_xml_schemagen/
│   ├── generator/                      from XSD to object schema: walk, supplement and emit
│   │   └── rules/                      one module per rule, such as yes_no.py
│   ├── object_schemas/                 runs the generator for each BRO registration type
│   ├── relational_schemas/             from object schema to relational schema
│   ├── sql/                            from relational schemas to SQL
│   ├── copy_to_parsers.py              copies the output to each parser
│   └── refcodes/                       downloads the code lists
├── output/                             generated, so don't edit it
│   ├── object-schemas/
│   │   └── cpt-object.schema.json      and one for each other BRO registration type
│   ├── relational-schemas/
│   │   └── cpt-relational-schema.json  and one for each other BRO registration type
│   ├── sql/
│   │   ├── cpt/cpt_result.sql          one for each table of each BRO registration type
│   │   ├── source-file/source_file.sql
│   │   ├── geopackage/                 the same tables, for a GeoPackage
│   │   └── views/                      the part of each BRO registration type in each view
│   └── refcodes/                       one file per code list
└── tests/
```

## The steps

The XSDs are downloaded once, into `.cache/bro-xsd/` at the root of the repo. The generator then
works in these steps:

```
cpt-source.json ──► XSD ──► walk ──► rules ──► emit ──► cpt-object.schema.json
       │                                ▲
       └── supplement ──────────────────┘
```

- **walk** turns the XSD into a tree of elements. It knows XSD, but not BRO or GML.
- **rules** rewrite the constructions that BRO and the OGC standards use, one module each. For
  example, a `gml:Point` becomes `{x, y, epsg}`, and `ja`/`nee` becomes a boolean.
- **supplement** adds what BRO publishes outside the XSD.
- **emit** writes the tree as JSON Schema with `bedrock:` and `bro:` keywords. Descriptions come from the XSD, in
  Dutch. The XSD of CPT has none, and those of GMW and GLD have few
  ([issue 1](https://github.com/bedrock-engineer/bedrock-parsers/issues/1)). The result is checked
  against the [meta-schema](bro-keywords.md#the-meta-schemas) `bro.meta.schema.json`, which rejects an unknown `bedrock:` or `bro:` keyword.

`just schemas` runs all of this, makes the relational schemas and the SQL from the object schemas, and copies
the result to each parser. A parser has a copy of its own so that its package works without schemagen. A test
fails when a copy is not the same.

## The input

The input is in `bro-xml/schemagen/input/`. The rules that hold for every BRO registration type, such as `ja`/`nee`
becoming a boolean, are in the Python code.

| File | What it holds | Whose |
|---|---|---|
| `<bro registration type>-source.json`, such as `cpt-source.json` | Where the XSD is, and what BRO publishes outside it | Facts from BRO |
| `<bro registration type>-table-decisions.json` | Our decisions for the tables of a BRO registration type, see [Relational schema](../relational-schema.md) | Our decisions |
| `bro-table-decisions.json` | Which object properties go into the views, and which of them mean the same, see [BRO relational schema](bro-relational-schema.md#the-views-that-put-bro-registration-types-together) | Our decisions |
| `source-file-relational-schema.json` | The table [`source_file`](../relational-schema.md#the-source-files) | Our decisions |
| `crs.json` | The CRSs of a location | Facts from BRO |
| `keywords/*.meta.schema.json` | Which `bedrock:` and `bro:` keywords exist, and what each may hold. It is general, but not in Python, so that JSON Schema tools and parsers in other languages can use it | Our decisions |

**`<bro registration type>-source.json`** starts with the URL of the XSD (`xsd`). To add a BRO registration type, add
its file.

The rest of the file is the supplement. Each section is one kind of fact, names the object properties it is
about, and gives the `source` that says so:

| Section | What it says |
|---|---|
| `records` | The SWE record of each CSV block: its columns, with their types and units. The XSD only says that there is a block |
| `elements` | Which element BRO puts in a place that the XSD leaves open, such as `gml:TimeInstant` |
| `decodes` | How to read a value that has no type in the XSD |
| `ids` | Which elements have a `gml:id` that BRO registers. It becomes an object property `id` |
| `required` | Object properties that the XSD lets be absent, but that BRO requires, such as the location of a GMW. A parser refuses a file without one |
| `notUsed` | Object properties that the XSD allows, but that BRO says the BRO registration type does not use. They are left out |

Generating fails when a section has no `source`, or names an object property that does not exist. So a
supplement that no longer fits a new XSD is noticed.

**`crs.json`** lists the three CRSs that a BRO location can have, with the order
of the coordinates in `gml:pos`: easting first in RD (EPSG:28992), latitude first in ETRS89 (EPSG:4258)
and WGS84 (EPSG:4326). BRO's catalogue lists them in
[§5.2.8](https://docs.geostandaarden.nl/bro/gmw/#x5-2-8-coordinatenpaar). It also says that the BRO calculates every
`standardizedLocation` in ETRS89.

## The elements that can hold a BRO entry

An XSD has more than one element that can hold a BRO entry. The generator finds them: they are the
elements in the XSD's own namespace that stand in for `brocom:RegistrationObject` (its substitution
group), directly or through another element. For CPT these are `CPT_O` and `CPT_O_DP`.
[BRO data quirks](bro-data-quirks.md#the-public-api-leaves-things-out) says what the second one is.

All elements of a BRO registration type have the same object properties, so a BRO registration type has one object
schema. Generating fails when their object properties differ, or when the XSD has no such element. The schema lists the
elements in `bro:registrationObjects`, and gets a first object property `registrationObject` that says which one was
read.
