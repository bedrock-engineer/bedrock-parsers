# BRO object schema

Each BRO registration type has one object schema, in
`bro-xml/schemagen/output/object-schemas/<bro registration type>-object.schema.json`. It is a JSON Schema (2020-12) of the object a parser returns, plus
[`bedrock:` and `bro:` keywords](bro-keywords.md) that say where each value sits in the XML and how to read it.
A parser that understands these keywords can read every BRO registration type, without knowing anything about
CPTs or monitoring wells. [schemagen](bro-schemagen.md) generates the schemas.

We use JSON Schema because it is a standard, so existing tools can check an object against it and
generate types from it. The `bedrock:` and `bro:` keywords are in the same file, so everything about an object property is in
one place.

## One object property, from the XML to the object

The final depth of a CPT in the XML:

```xml
<cptcommon:finalDepth uom="m">20.062</cptcommon:finalDepth>
```

The same object property in the object schema:

```json
"finalDepth": {
  "type": "number",
  "bedrock:at": "./cptcom:finalDepth",
  "bedrock:decode": "quantity",
  "bedrock:unit": "m"
}
```

And in the object:

```json
"finalDepth": 20.062
```

`type` is plain JSON Schema, and says that the value is a number. The `bedrock:` and `bro:` keywords say where it is in
the XML, how to read it, and that its unit is m.

## What a CPT becomes

Part of the parser's output for `CPT000000179849.xml`:

```
cpt object                             the object for one CPT
├── registrationObject: "CPT_O"
├── broId: "CPT000000179849"
├── deliveredLocation
│   └── location: {x, y, epsg}
├── conePenetrometerSurvey
│   ├── trajectory
│   │   └── finalDepth: 20.062         the unit, m, is in the schema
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

- **Every object property is always there.** An object property that the file does not have is `null`, or an empty list. So
  all objects of a BRO registration type have the same object properties, whatever is in the file.
- `registrationObject` is the name of the XML element that holds the BRO entry, which BRO's XSD calls a
  registration object. For a GMW or GMN it says whether you have the current data, see
  [BRO data quirks](bro-data-quirks.md#a-gmw-or-gmn-comes-as-it-is-now-or-as-it-was-first-delivered).
- `cptResult` always has all 25 columns. The ones the test did not measure are null;
  `parameters` says which it measured. The rows are in the order of the file, see
  [BRO data quirks](bro-data-quirks.md#the-measurements-are-not-in-order-of-penetration).
- `timePosition` is text, not a date. GML also allows a URI and a number there. The same holds
  for every other GML time, such as `beginPosition` and `endPosition` in GLD. Only the `time` of each measurement
  in GLD is a date with a time, because BRO's catalogue says so.
- What the parser could not read in the file is not in the object. The parser returns those
  [warnings](bro-keywords.md#warnings) next to it.

The full output of every test document is next to it, in
`bro-xml/testdata/<bro registration type>/<document>.expected.json`.

## What the object leaves out

This holds for every BRO registration type, unless a point names one.

- **What is around the BRO entry in the file**, such as the time of the download. It is about the request, see
  [BRO data quirks](bro-data-quirks.md#a-file-holds-more-than-the-bro-entry).
- **Object properties that BRO says a BRO registration type does not use**, such as `observedProperty` in a CPT. They
  come from O&M. So far only the [supplement](bro-schemagen.md#the-input) of CPT names any. If one has text anyway, the
  parser warns.
- **The structure of open content**, where the XSD allows any XML. It is read as one text, unless the supplement
  says which element it holds. In a CPT, open content only occurs inside lists that are empty in every test
  document.
- **In a GLD, the limit of a measurement** that is outside the range of the sensor. This is a mistake that we
  still have to fix ([issue 2](https://github.com/bedrock-engineer/bedrock-parsers/issues/2)).
