# schemagen

Generates the object schema of each BRO type from the XSD BRO issues: JSON Schema 2020-12 plus `bro:` keywords that say where each value sits in the XML and how its text is decoded. The parsers interpret these schemas, so they need no knowledge of CPT, GMW or any other type.

```
just schemas          # every type in types.json
just schemas cpt      # one type
```

The XSDs and SWE records are downloaded once into `.cache/bro-xsd/` at the repo root.

## How it works

```
types.json ──► dscpt-messages.xsd ──► walk ──► rules ──► emit ──► bro-xml/schemas/cpt.schema.json
                (+ 2 SWE records)                                       │
                                                                        ▼
                                          bro-xml/testdata/cpt/*.xml ──► parser ──► nested JSON
```

- **walk** turns the XSD into a neutral element tree. It knows XSD, not BRO or GML; xmlschema resolves imports, groups, extensions and substitution groups.
- **rules** rewrite the idioms BRO and the OGC standards use, one module per idiom.
- **emit** writes the tree as JSON Schema with `bro:` keywords.

```
bro-xml/
├── schemagen/
│   ├── types.json                  the only hand-written input
│   ├── src/bro_xml_schemagen/
│   │   ├── walk.py                 XSD → element tree
│   │   ├── rules/
│   │   │   ├── reference.py          link-only element → @xlink:href
│   │   │   ├── substitution.py       abstract element → the elements that may stand in for it
│   │   │   ├── property.py           GML property element → the object it wraps
│   │   │   ├── point.py              gml:Point → {x, y, epsg}
│   │   │   ├── code.py               codeSpace → {code, codeSpace}, with the codelist as bro:domain
│   │   │   ├── measure.py            fixed uom → a number in that unit (bro:unit)
│   │   │   ├── yes_no.py             ja/nee → boolean
│   │   │   ├── partial_date.py       date | yearMonth | year | voidReason → one date
│   │   │   ├── columns.py            SWE DataArray → CSV rows, columns from the SWE record
│   │   │   └── open_content.py       xs:any, or a type nested in itself → text
│   │   ├── emit.py                 element tree → JSON Schema + bro: keywords
│   │   └── types.py                downloads (cached), writes bro-xml/schemas/
│   └── tests/
├── vocabulary/bro.meta.schema.json  checks every bro: keyword; rejects unknown ones
├── schemas/cpt.schema.json          generated, committed
├── testdata/cpt/*.xml               real BRO documents
└── python/src/bro_xml_parser/
    └── parser.py                    parses a document using only its object schema
```

## Hand-written input

`types.json` gives, per BRO type, the XSD URL, the registration object element in it (`CPT_O`: the element inside `<dispatchDocument>`), and the SWE record of each CSV block.

The records cannot be derived. The XSD types every CSV block as a generic `swe:DataArrayType`, the record files BRO publishes next to the XSD do not carry their record's name, and only the documents link a block to its record (`swe:elementType/@xlink:href`, still pointing at `cptcommon/1.0`, which BRO no longer serves).

## What a CPT becomes

An excerpt of the parser's output for `CPT000000179849.xml`:

```
CPT_O                                  the registration object
├── broId: "CPT000000179849"
├── deliveredLocation
│   └── location: {x, y, epsg}
├── conePenetrometerSurvey
│   ├── trajectory
│   │   └── finalDepth: 20.062         unit m, in the schema
│   ├── conePenetrationTest
│   │   ├── phenomenonTime
│   │   │   └── timeInstant
│   │   │       └── timePosition
│   │   └── cptResult: [945 rows × 25 columns]
│   └── dissipationTest: [ … ]
└── registrationHistory
    └── …
```

The schema follows the XSD rather than a curated shape:

- `phenomenonTime` holds both `timeInstant` and `timePeriod`: GML allows either.
- `cptResult` keeps all 25 columns in document order. Columns the test did not measure are null; `parameters` says which it measured.
- The O&M elements BRO's CPT does not use (`metadata`, `parameter`, `procedure`, ...) are in the schema and read as null.
- `timePosition` is text, not a date: GML types it as a union that also allows a URI and a number.

## Tests

- `tests/test_rule_*.py`, `test_leaves.py`, `test_structure.py`: each feeds an inline XSD with one idiom to `object_schema(xsd, root)`.
- `tests/test_acceptance.py`, for each type in `types.json` and each document in `bro-xml/testdata/<type>/`:
  - the document is valid against the XSD;
  - parsing it leaves no element text unread;
  - the parser's output is valid against the object schema, without warnings;
  - the object schema is valid against `bro.meta.schema.json`;
  - the committed `bro-xml/schemas/<type>.schema.json` is what the generator writes.

`CPT000000061388.xml` declares `https://www.broservices.nl/xsd/dscpt/1.1` for its root element, where the XSD has `http://`. The XSD check maps it first; the parser reads both.

## Gaps

- Open content (`xs:any`) is read as one string, so its structure is lost. In CPT that is `om:result` and `om:parameter/value`, which are always empty.
- `om:procedure` is read as its `xlink:href` only; inline content would be lost. In CPT it is always `xsi:nil`.
- The XSD documentation is collected by the walk but not written as `description` / `bro:explanation` yet. CPT's XSDs have none; GMW's and BHR-GT's do.
