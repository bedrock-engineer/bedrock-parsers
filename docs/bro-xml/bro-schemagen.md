# schemagen

schemagen generates the [object schema](bro-object-schema.md) of each BRO type from BRO's XSD, and
from what BRO publishes outside it. It is in `bro-xml/schemagen/`:

```
bro-xml/schemagen/
├── input/                              what the generator reads, see "The input"
│   ├── crs.json
│   ├── cpt-source.json                 and one for each other BRO type
│   ├── cpt-table-decisions.json        our decisions for the tables, see relational-schema.md
│   ├── source-file-relational-schema.json  the tables of the files themselves, written by hand
│   └── keywords/                       the meta-schemas, see bro-keywords.md
│       ├── bedrock-xml.meta.schema.json   the bedrock: keywords for XML in general
│       ├── bedrock-gml.meta.schema.json   the bedrock: keywords for GML and SWE Common
│       └── bro.meta.schema.json        BRO-XML's format: both, plus the bro: keywords
├── relational-schema.schema.json       the format of a relational schema
├── src/bro_xml_schemagen/
│   ├── generator/                      from XSD to object schema: walk, supplement and emit
│   │   └── rules/                      one module per rule, such as yes_no.py
│   ├── object_schemas/                 runs the generator for each BRO type
│   ├── relational_schemas/             from object schema to relational schema
│   ├── copy_to_parsers.py              copies the output into each parser
│   └── refcodes/                       downloads the code lists
├── output/                             generated, so don't edit it
│   ├── object-schemas/
│   │   └── cpt-object.schema.json      and one for each other BRO type
│   ├── relational-schemas/
│   │   └── cpt-relational-schema.json  and one for each type, and source-file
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
  against the [meta-schema](bro-keywords.md#the-meta-schema) `bro.meta.schema.json`, which rejects an
  unknown `bedrock:` or `bro:` keyword.

## The input

The input is in `bro-xml/schemagen/input/`. The rules that hold for every type, such as `ja`/`nee`
becoming a boolean, are in the Python code.

| File | What it holds | Whose |
|---|---|---|
| `<type>-source.json`, such as `cpt-source.json` | Where the XSD is, and what BRO publishes outside it | Facts from BRO |
| `keywords/*.meta.schema.json` | The format of an object schema: which `bedrock:` and `bro:` keywords exist, and what each may hold. See [the meta-schema](bro-keywords.md#the-meta-schema) | Ours |
| `crs.json` | The CRSs of a location, and the one of every standardized location | Facts from BRO |
| `<type>-table-decisions.json` | Where we step in when the rules make the tables. See [Relational schema](../relational-schema.md) | Ours |
| `source-file-relational-schema.json` | The tables of the files themselves, `source_file` and `source_file_warning`, which no object schema makes | Ours |

**`<type>-source.json`** is where the generator starts for a BRO type. It starts with the URL of the XSD (`xsd`). To add a BRO type, add its file.

The rest of the file is the supplement. Each section is one kind of fact, names the fields it is
about, and gives the `source` that says so:

| Section | What it says |
|---|---|
| `records` | The SWE record of each CSV block: its columns, with their types and units. The XSD only says that there is a block |
| `elements` | Which element BRO puts in a place that the XSD leaves open, such as `gml:TimeInstant` |
| `decodes` | How to read a value that has no type in the XSD |
| `ids` | Which elements have a `gml:id` that BRO registers. It becomes an `id` field |
| `notUsed` | Fields that the XSD allows, but that BRO says the type does not use. They are left out |
| `required` | Fields that the XSD makes optional, but that BRO says are always there. They are read as required |

Generating fails when a section has no `source`, or names a field that does not exist. So a
supplement that no longer fits a new XSD is noticed.

**`crs.json`** lists the three CRSs that a BRO location can have, with the order
of the coordinates in `gml:pos`: easting first in RD (EPSG:28992), latitude first in ETRS89 (EPSG:4258)
and WGS84 (EPSG:4326). BRO's catalogue lists them in
[§5.2.8](https://docs.geostandaarden.nl/bro/gmw/#x5-2-8-coordinatenpaar).
The BRO calculates every standardized location itself, always in ETRS89
([§6.3.7.2](https://docs.geostandaarden.nl/bro/gmw/#x6-3-7-2-referentiestelsel)), so its object schema
fixes the `epsg` of that location to `EPSG:4258`.

## The elements that can hold a BRO entry

An XSD has more than one element that can hold a BRO entry. The generator finds them: they are the
elements in the XSD's own namespace that stand in for `brocom:RegistrationObject` (its substitution
group), directly or through another element. For CPT these are `CPT_O` and `CPT_O_DP`.
[BRO data quirks](bro-data-quirks.md#the-public-api-leaves-things-out) says what the second one is.

All elements of a type have the same fields, so a type has one object schema. Generating fails when
their fields differ, or when the XSD has no such element. The schema lists the elements in
`bro:registrationObjects`, and gets a first field `registrationObject` that says which one was read.
