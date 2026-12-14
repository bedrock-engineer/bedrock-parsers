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
                (+ 2 SWE records)                 ▲                     │
                                                  │                     ▼
                              curation/cpt.json ──┘   bro-xml/testdata/cpt/*.xml ──► parser ──► nested JSON
```

- **walk** turns the XSD into a neutral element tree. It knows XSD, not BRO or GML; xmlschema resolves imports, groups, extensions and substitution groups.
- **rules** rewrite the idioms BRO and the OGC standards use, one module per idiom.
- **curation** patches what the XSD cannot say, by output field path, as the rules run.
- **emit** writes the tree as JSON Schema with `bro:` keywords, and the XSD documentation as `description` and `bro:explanation`. The result is checked against `bro.meta.schema.json` before it is written.

```
bro-xml/
├── schemagen/
│   ├── types.json                  per type: the XSD, the registration object, the SWE records
│   ├── curation/<type>.json        per type: what the XSD cannot say
│   ├── src/bro_xml_schemagen/
│   │   ├── walk.py                 XSD → element tree
│   │   ├── curation.py             patches and notUsed, applied by output field path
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
├── vocabulary/
│   ├── bro.meta.schema.json         checks every bro: keyword; rejects unknown ones
│   └── READER.md                    what a reader does with each bro: keyword
├── schemas/<type>.schema.json       generated, committed
├── testdata/<type>/
│   ├── <document>.xml               BRO documents
│   └── <document>.expected.json     what the parser makes of it (`just expected`)
└── python/src/bro_xml_parser/
    └── parser.py                    parses a document using only its object schema
```

## Hand-written input

`types.json` gives, per BRO type, the XSD URL, the registration object element in it (`CPT_O`: the element inside `<dispatchDocument>`), and the SWE record of each CSV block. The registration object is named rather than found: a messages XSD has several elements that stand in for `brocom:RegistrationObject` (`CPT_O`, `CPT_O_DP`). The generator checks that the one named does.

The records cannot be derived. The XSD types every CSV block as a generic `swe:DataArrayType`, the record files BRO publishes next to the XSD do not carry their record's name, and only the documents link a block to its record (`swe:elementType/@xlink:href`, still pointing at `cptcommon/1.0`, which BRO no longer serves).

`curation/<type>.json` holds what else the XSD cannot say. A patch is keyed by its path of output field names from the registration object (`conePenetrometerSurvey.conePenetrationTest.phenomenonTime`):

| Patch | What it does |
|---|---|
| `element` | Reads a slot the XSD leaves open (an abstract head, `xs:any`, an untyped element) as the concrete element BRO puts there (`gml:TimeInstant`) |
| `decode` | The `bro:decode` of an untyped leaf |
| `id` | Reads the element's `gml:id` into an `id` field, for the few `gml:id`s BRO stores as identifiers |

`notUsed` lists fields the XSD allows but BRO's documentation says the type does not use, with a `source` citing where. They are left out.

A patch or `notUsed` field that matches no field fails the generation, so the curation cannot go stale silently when BRO issues a new XSD. So do two fields of one object with the same name, and two different `$defs` with the same name.

| Type | Curation |
|---|---|
| CPT | `element: gml:TimeInstant` for the two `phenomenonTime` slots, 2 `columns`, and the 16 O&M elements the CPT interface description says are not used |
| BHR-GT | 6 `columns` |
| BHR-G, GMW | none |
| GLD | 4 `element` (the WaterML metadata, process and time series, and the `swe:Category` qualifier), `element: gml:TimePeriod`, 3 `decode: code` for the untyped `NamedValue` values, and `id` for the observation, its process and its time series, whose `gml:id`s BRO stores |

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
│   │   │   └── timePosition
│   │   ├── resultTime
│   │   │   └── timePosition
│   │   └── cptResult: [945 rows × 25 columns]
│   └── dissipationTest: [ … ]
└── registrationHistory
    └── …
```

The schema follows the XSD, except where the curation says otherwise:

- `cptResult` keeps all 25 columns, rows in document order (which is not always penetration order). Columns the test did not measure are null; `parameters` says which it measured.
- The sampling-feature fields `conePenetrometerSurvey` inherits (`type`, `parameter`, `relatedObservation`, `relatedSamplingFeature`, `sampledFeature`) are in the schema and read as null: no BRO source says CPT does not use them.
- `timePosition` is text, not a date: GML types it as a union that also allows a URI and a number. The same holds for every GML time position (GLD's `beginPosition`, `endPosition`, `timePosition`, WaterML's `point.time`) and ISO's `gco:Date`. A `date` decode would only check the text, not convert it, so a consumer that wants dates parses this text itself.

## Tests

- `tests/test_rule_*.py`, `test_leaves.py`, `test_structure.py`: each feeds an inline XSD with one idiom to `object_schema(xsd, root)`.
- `tests/test_types.py`: the registration object check.
- `tests/test_curation.py`, `test_emit.py`: the same, for each kind of patch and for what emit adds (the format version, the XSD documentation, the name collisions).
- `bro-xml/python/tests/test_parser.py`: the parser against small hand-written schemas (the format version, missing fields, attributes).
- `bro-xml/python/tests/test_expected.py`: the parser reproduces the `.expected.json` next to each document, line for line. `just expected` rewrites those files. They record what the parser does, right or wrong, so read the diff before committing it.
- `tests/test_acceptance.py`, for each type in `types.json` and each document in `bro-xml/testdata/<type>/`:
  - the document is valid against the XSD of the release it declares. BRO's API serves every registration in the current release, but files saved earlier keep theirs: `bhrg/BHR000000398575.xml` is BHR-G 3.1, which orders `NITGCode` differently from 3.2. The parser reads both, since it finds elements by name.
  - parsing it leaves no element text unread, and no attribute but the few the test lists with a reason (`gml:id` labels, `xlink:type`, `xsi:nil`, the SWE record link);
  - the parser's output is valid against the object schema, without warnings;
  - the object schema is valid against `bro.meta.schema.json`;
  - the committed `bro-xml/schemas/<type>.schema.json` is what the generator writes.

`CPT000000061388.xml` declares `https://www.broservices.nl/xsd/dscpt/1.1` for its root element, where the XSD has `http://`. The XSD check maps it first; the parser reads both.

## Gaps

- Open content (`xs:any`) is read as one string, so its structure is lost, unless the curation names the element that fills it. In CPT that is the sampling feature's `parameter/value` and its `relatedObservation`'s `result`, which are always empty.
- `om:procedure` is read as its `xlink:href` only; inline content would be lost. In CPT that is the sampling feature's `relatedObservation`'s, which never occurs.
