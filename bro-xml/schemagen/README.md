# schemagen

Generates the object schema of each BRO type from the XSD BRO issues: JSON Schema 2020-12 plus `bro:` keywords that say where each value sits in the XML and how its text is decoded. The parsers interpret these schemas, so they need no knowledge of CPT, GMW or any other type.

```
just schemas          # every type in input/bro/
just schemas cpt      # one type
just refcodes         # the code lists the schemas name, from BRO's refcodes API
```

The XSDs and SWE records are downloaded once into `.cache/bro-xsd/` at the repo root.

## How it works

```
bro/cpt.json ──► xsd: dscpt-messages.xsd ──► walk ──► rules ──► emit ──► output/schemas/cpt.schema.json
     │              (+ 2 SWE records)                    ▲                     │
     └── supplement ─────────────────────────────────────┘                     ▼
                                                  bro-xml/testdata/cpt/*.xml ──► parser ──► nested JSON
```

- **walk** turns the XSD into a neutral element tree. It knows XSD, not BRO or GML; xmlschema resolves imports, groups, extensions and substitution groups.
- **rules** rewrite the idioms BRO and the OGC standards use, one module per idiom.
- **supplement** patches in what BRO publishes beside the XSD, by output field path, as the rules run.
- **emit** turns the tree into JSON Schema with `bro:` keywords, as a dict (no file I/O), and the XSD documentation as `description`. Plain JSON Schema says what each value may be: `null` only when the XSD lets the element be absent or nil, `minItems`/`maxItems` from its occurrence, a code's fixed codeSpace as a `const`. The `bro:` keywords only say where a value sits in the XML and how its text is decoded. `schemas/` then checks the result against `bro.meta.schema.json` and writes it to `output/schemas/`.

```
bro-xml/
├── schemagen/
│   ├── input/
│   │   ├── bro/<type>.json            per type: the XSD, the registration object, and what BRO publishes beside the XSD
│   │   └── crs.json                   every type: the CRSs a location can be in, and their axis order
│   ├── src/bro_xml_schemagen/
│   │   ├── generator/                 XSD → object schema; reads no files, opens no connections
│   │   │   ├── walk.py                  XSD → element tree
│   │   │   ├── supplement.py            the supplement, applied by output field path
│   │   │   ├── rules/
│   │   │   │   ├── reference.py           link-only element → @xlink:href
│   │   │   │   ├── substitution.py        abstract element → the elements that may stand in for it
│   │   │   │   ├── property.py            GML property element → the object it wraps
│   │   │   │   ├── point.py               gml:Point → {x, y, epsg}, x east whatever the CRS
│   │   │   │   ├── code.py                codeSpace → {code, codeSpace}, the code list as a const codeSpace
│   │   │   │   ├── measure.py             fixed uom → a number in that unit (bro:unit)
│   │   │   │   ├── yes_no.py              ja/nee → boolean
│   │   │   │   ├── partial_date.py        date | yearMonth | year | voidReason → one date
│   │   │   │   ├── columns.py             SWE DataArray → CSV rows, columns from the SWE record
│   │   │   │   └── open_content.py        xs:any, or a type nested in itself → text
│   │   │   └── emit.py                  element tree → JSON Schema + bro: keywords
│   │   ├── schemas/                   input/ → generator → checked → output/schemas/ (just schemas)
│   │   ├── refcodes/                  output/schemas/ → BRO's refcodes API → output/refcodes/ (just refcodes)
│   │   ├── download.py                downloads, cached in .cache/ at the repo root
│   │   └── paths.py                   where it reads and writes
│   ├── tests/
│   ├── keywords/
│   │   ├── bro.meta.schema.json       checks every bro: keyword; rejects unknown ones
│   │   └── READER.md                  what a reader does with each bro: keyword
│   └── output/                        generated, committed: the contract
│       ├── schemas/<type>.schema.json
│       └── refcodes/<domain>.json     BRO's code lists, in the version of each schema's release
├── python_parser/src/bro_xml_parser/
│   └── parser.py                      parses a document using only its object schema
└── testdata/<type>/
    ├── <document>.xml                 real BRO documents
    └── <document>.expected.json       what the parser makes of it (`just expected`)
```

## Hand-written input

All input files hold BRO's facts, not our choices: what BRO publishes in or beside its XSD.

`input/bro/<type>.json`, one file per BRO type, starts with the XSD URL (`xsd`) and the registration object element in it (`registrationObject`: `CPT_O`, the element inside `<dispatchDocument>`). A type is generated because its file is there. The registration object is named rather than found: a messages XSD has several elements that stand in for `brocom:RegistrationObject` (`CPT_O`, `CPT_O_DP`). The generator checks that the one named does.

`input/crs.json` lists the CRSs a BRO location can be in, and what each `gml:pos` value is, in order: RD (EPSG:28992) easting first, ETRS89 (EPSG:4258) and WGS84 (EPSG:4326) latitude first. The XSD types `srsName` as `anyURI`; BRO's catalogue (§5.2.8 Coördinatenpaar) names these three and their notation for every type. Every schema with a location carries it as the root's `bro:crs`, and `Location.epsg` is one of its codes. A parser reads only these, and orders each point so `x` is the easting or longitude; a point in any other CRS is null, with a warning.

The rest of `input/bro/<type>.json`, the supplement, holds what BRO publishes beside its XSD. Each section is one kind of fact, with the `source` that states it (`description`, and `url` when there is one: a catalogue section, an interface description, BRO's own documents), and names the fields it applies to by their path of output field names from the registration object (`conePenetrometerSurvey.conePenetrationTest.phenomenonTime`):

| Section | What it says |
|---|---|
| `records` | The SWE record of each CSV block (`href`, `name`). The XSD types every block as a generic `swe:DataArrayType` (BRO's extension of it, or SWE's own in a `swe:DataArrayPropertyType`, as in FRD), the record files do not carry their record's name, and only the documents link a block to its record (`swe:elementType/@xlink:href`, still pointing at `cptcommon/1.0`, which BRO no longer serves) |
| `elements` | The concrete element BRO puts in a slot the XSD leaves open (an abstract head, `xs:any`, an untyped element), such as `gml:TimeInstant` |
| `decodes` | The `bro:decode` of an untyped leaf |
| `ids` | Elements whose `gml:id` BRO registers as an identifier, read into an `id` field |
| `notUsed` | Fields the XSD allows but BRO says the type does not use. They are left out |

A field that matches no field, or a section without a `source`, fails the generation, so the supplement cannot go stale silently when BRO issues a new XSD. So do two fields of one object with the same name, and two different `$defs` with the same name.

| Type | Supplement |
|---|---|
| CPT | 2 `records`, `gml:TimeInstant` for the two `phenomenonTime` slots, and the 16 O&M elements the CPT interface description says are not used |
| BHR-GT | 6 `records` |
| BHR-G, GMW, GMN, GAR | none |
| GLD | 4 `elements` (the WaterML metadata, process and time series, and the `swe:Category` qualifier), `gml:TimePeriod`, 3 `decodes` (code) for the untyped `NamedValue` values, and `ids` for the observation, its process and its time series (catalogue §5.3.5.1, §5.3.8.1, §5.3.9.1) |
| FRD | 3 `records`: the electromagnetic measurement series, and the apparent formation resistance series of both kinds of measurement. None of the 84 FRDs BRO's API serves (IDs up to FRD000000000284, checked 2026-12-15) has an electromagnetic measurement, so that branch is untested |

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

The schema follows the XSD, except where the supplement says otherwise:

- `cptResult` keeps all 25 columns, rows in document order (which is not always penetration order). Columns the test did not measure are null; `parameters` says which it measured.
- The sampling-feature fields `conePenetrometerSurvey` inherits (`type`, `parameter`, `relatedObservation`, `relatedSamplingFeature`, `sampledFeature`) are in the schema and read as null: no BRO source says CPT does not use them.
- `timePosition` is text, not a date: GML types it as a union that also allows a URI and a number. The same holds for every GML time position (GLD's `beginPosition`, `endPosition`, `timePosition`, WaterML's `point.time`) and ISO's `gco:Date`. A `date` decode would only check the text, not convert it, so a consumer that wants dates parses this text itself.

## Tests

- `tests/test_rule_*.py`, `test_leaves.py`, `test_structure.py`: each feeds an inline XSD with one idiom to the generator, `object_schema(xsd, root)`.
- `tests/test_schemas.py`: the registration object check.
- `tests/test_supplement.py`, `test_emit.py`: the same, for each section of the supplement and for what emit adds (the format version, the XSD documentation, the name collisions).
- `bro-xml/python_parser/tests/test_parser.py`: the parser against small hand-written schemas (the format version, missing fields, attributes).
- `bro-xml/python_parser/tests/test_expected.py`: the parser reproduces the `.expected.json` next to each document, line for line. `just expected` rewrites those files. They record what the parser does, right or wrong, so read the diff before committing it.
- `tests/test_acceptance.py`, for each type in `input/bro/` and each document in `bro-xml/testdata/<type>/`:
  - the document is valid against the XSD of the release it declares. BRO's API serves every registration in the current release, but files saved earlier keep theirs: `bhrg/BHR000000398575.xml` is BHR-G 3.1, which orders `NITGCode` differently from 3.2. The parser reads both, since it finds elements by name.
  - parsing it leaves no element text unread, and no attribute but the few the test lists with a reason (`gml:id` labels, `xlink:type`, `xsi:nil`, the SWE record link);
  - the parser's output is valid against the object schema, without warnings;
  - the object schema is valid against `bro.meta.schema.json`;
  - the committed `output/schemas/<type>.schema.json` is what the generator writes.

`CPT000000061388.xml` declares `https://www.broservices.nl/xsd/dscpt/1.1` for its root element, where the XSD has `http://`. The XSD check maps it first; the parser reads both.

## Gaps

- Open content (`xs:any`) is read as one string, so its structure is lost, unless the supplement names the element that fills it. In CPT that is the sampling feature's `parameter/value` and its `relatedObservation`'s `result`, which are always empty.
- `om:procedure` is read as its `xlink:href` only; inline content would be lost. In CPT that is the sampling feature's `relatedObservation`'s, which never occurs.
